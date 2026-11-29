from app.langgraph.graph import chatbot
from langchain_core.messages import HumanMessage, AIMessage, AIMessageChunk

async def generate_reply_stream(history, user_input, session_id):
    final_response = ""

    async for chunk in chatbot.astream(
        {
            "messages": history + [HumanMessage(content=user_input)]
        },
        config={
            "configurable": {
                "thread_id": session_id
            }
        }
    ):
        # 🔥 FIX: get node output
        node_output = chunk.get("chat_node", {})

        messages = node_output.get("messages", [])

        if not messages:
            continue

        last_msg = messages[-1]

        if isinstance(last_msg, AIMessageChunk) and last_msg.content:
            content = last_msg.content
            print(last_msg)
            if content:
                final_response = content

    return final_response