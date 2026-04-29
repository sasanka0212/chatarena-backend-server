from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
import uuid
import json

from app.core.database import get_db
from app.models.chat import ChatSession, Message
from app.core.security import get_current_user
from app.models.chat_request import ChatRequest
from app.langgraph.graph import chatbot
from app.langgraph.nodes import llm_with_tools

from app.services.chatbot_service import generate_reply_stream
from langchain_core.messages import HumanMessage, AIMessage

router = APIRouter()

# 🔹 Helper: DB → LangChain messages
def convert_messages(db_messages):
    result = []
    for m in db_messages:
        if m.role == "user":
            result.append(HumanMessage(content=m.content))
        else:
            result.append(AIMessage(content=m.content))
    return result

def extract_text(content):
    if isinstance(content, str):
        return content

    if isinstance(content, list):
        parts = []
        for c in content:
            if isinstance(c, dict) and c.get("type") == "text":
                parts.append(c.get("text", ""))
        return "".join(parts)

    return ""

@router.post("/chat")
async def chat(
    req: ChatRequest,
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user)
):
    message = req.message
    session_id = req.session_id

    # 🔹 1. SAFE session handling (FIXED)
    try:
        session_uuid = uuid.UUID(session_id) if session_id else None
    except (ValueError, TypeError):
        session_uuid = None

    if not session_uuid:
        # create new session
        new_session = ChatSession(
            user_id=user_id,
            first_message=message[:100]  # 🔥 store preview
        )
        db.add(new_session)
        await db.commit()
        await db.refresh(new_session)
        session_uuid = new_session.id
    else:
        # validate ownership
        result = await db.execute(
            select(ChatSession).where(
                ChatSession.id == session_uuid,
                ChatSession.user_id == user_id
            )
        )
        session = result.scalar_one_or_none()

        if not session:
            raise HTTPException(status_code=403, detail="Unauthorized session")

    # 🔹 2. Save user message
    db.add(Message(
        session_id=session_uuid,
        role="user",
        content=message
    ))
    await db.commit()

    # 🔹 3. Fetch chat history
    result = await db.execute(
        select(Message)
        .where(Message.session_id == session_uuid)
        .order_by(Message.created_at)
    )
    db_messages = result.scalars().all()

    # 🔹 4. Convert to LangChain format
    chat_history = convert_messages(db_messages[-10:])

    # 🔹 5. Generate AI response
    response_text = await generate_reply_stream(
        history=chat_history,
        user_input=message,
        session_id=str(session_uuid)
    )

    if isinstance(response_text, list):
        response_text = "".join(
            item.get("text", "") for item in response_text if isinstance(item, dict)
        )

    # 🔹 6. Save assistant response
    db.add(Message(
        session_id=session_uuid,
        role="assistant",
        content=response_text
    ))
    await db.commit()

    # 🔹 7. Return response
    return {
        "session_id": str(session_uuid),
        "response": response_text
    }

@router.get("/sessions")
async def get_sessions(
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user)
):
    result = await db.execute(
        select(ChatSession)
        .where(ChatSession.user_id == user_id) 
        .order_by(ChatSession.created_at.desc())
        .limit(20)
    )
    sessions = result.scalars().all()

    return [
        {
            "session_id": str(s.id), 
            "created_at": s.created_at.isoformat(),
            "title": s.first_message,
            "is_pinned": s.is_pinned
        }
        for s in sessions
    ]

@router.post("/sessions/{session_id}/pin")
async def toggle_pin(
    session_id: str,
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user)
):
    session_uuid = uuid.UUID(session_id)

    result = await db.execute(
        select(ChatSession).where(
            ChatSession.id == session_uuid,
            ChatSession.user_id == user_id
        )
    )
    session = result.scalar_one_or_none()

    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    session.is_pinned = not session.is_pinned
    await db.commit()

    return {"is_pinned": session.is_pinned}

@router.get("/sessions/{session_id}/messages")
async def get_messages(
    session_id: str,
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user)
):
    session_uuid = uuid.UUID(session_id)

    # 🔐 verify ownership
    result = await db.execute(
        select(ChatSession).where(
            ChatSession.id == session_uuid,
            ChatSession.user_id == user_id
        )
    )
    session = result.scalar_one_or_none()

    if not session:
        raise HTTPException(status_code=403, detail="Unauthorized")

    # fetch messages
    result = await db.execute(
        select(Message)
        .where(Message.session_id == session_uuid)
        .order_by(Message.created_at)
    )
    messages = result.scalars().all()

    return [
        {"role": m.role, "content": m.content, "time": m.created_at.isoformat()}
        for m in messages
    ]

""" @router.post("/chat-stream")
async def chat_stream(
    message: str,
    session_id: str,
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user)
):
    async def event_generator():
        # 🔹 get history from DB (same as before)
        history = ...

        async for chunk in generate_reply_stream(history, message, session_id):
            yield json.dumps({"chunk": chunk}) + "\n" # send chunk to client

    return StreamingResponse(event_generator(), media_type="text/plain") """
    

@router.post("/chat-stream")
async def chat_stream(
    req: ChatRequest,
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user)
):
    message = req.message
    session_id = req.session_id

    # 🔹 1. Create / validate session
    if not session_id:
        new_session = ChatSession(user_id=user_id, first_message=message[:100])
        db.add(new_session)
        await db.commit()
        await db.refresh(new_session)
        session_uuid = new_session.id
    else:
        try:
            session_uuid = uuid.UUID(session_id)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid session_id")

        result = await db.execute(
            select(ChatSession).where(
                ChatSession.id == session_uuid,
                ChatSession.user_id == user_id
            )
        )
        session = result.scalar_one_or_none()

        if not session:
            raise HTTPException(status_code=403, detail="Unauthorized")

    # 🔹 2. Save user message
    db.add(Message(
        session_id=session_uuid,
        role="user",
        content=message
    ))
    await db.commit()

    # 🔹 3. Fetch history
    result = await db.execute(
        select(Message)
        .where(Message.session_id == session_uuid)
        .order_by(Message.created_at)
    )
    db_messages = result.scalars().all()

    history = convert_messages(db_messages[-10:])

    # 🔹 4. Streaming generator
    async def event_generator():
        final_response = ""
        streamed_anything = False

        async for chunk in chatbot.astream(
            {
                "messages": history + [HumanMessage(content=message)]
            },
            config={"configurable": {"thread_id": str(session_uuid)}},
        ):
            print("RAW CHUNK >>>", chunk)

            node_output = list(chunk.values())[0] if chunk else {}
            messages = node_output.get("messages", [])

            if not messages:
                continue

            last = messages[-1]

            if hasattr(last, "content"):
                text = extract_text(last.content)

                if text.strip():
                    streamed_anything = True
                    final_response = text

                    yield json.dumps({
                        "chunk": text,
                        "session_id": str(session_uuid)
                    }) + "\n"

        # 🔥 FALLBACK (IMPORTANT)
        if not streamed_anything:
            print("⚠️ STREAM EMPTY → FALLBACK")

            result = await llm_with_tools.ainvoke(
                history + [HumanMessage(content=message)]
            )

            text = extract_text(result.content)
            final_response = text

            yield json.dumps({
                "chunk": text,
                "session_id": str(session_uuid)
            }) + "\n"

        # 🔥 SAVE
        if final_response.strip():
            db.add(Message(
                session_id=session_uuid,
                role="assistant",
                content=final_response
            ))
            await db.commit()

    return StreamingResponse(
        event_generator(),
        media_type="text/plain"
    )