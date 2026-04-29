""" from langgraph.graph import StateGraph, START, END
from app.langgraph.nodes import chat_node, tool_node
from app.langgraph.state import ChatState
from langgraph.prebuilt import tools_condition
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from app.core.config import settings
import asyncio

import psycopg
import os

_ASYNC_LOOP = asyncio.new_event_loop()

def _submit_async(coro):
    return asyncio.run_coroutine_threadsafe(coro, _ASYNC_LOOP)

def run_async(coro):
    return _submit_async(coro).result()

DB_URI = settings.DB_URL

async def _init_checkpointer():
    conn = await psycopg.AsyncConnection.connect(DB_URI)
    await conn.set_autocommit(True)
    checkpoint = AsyncPostgresSaver(conn)
    await checkpoint.setup()
    return checkpoint

graph = StateGraph(ChatState)

graph.add_node("chat_node", chat_node)
graph.add_edge(START, 'chat_node')

if tool_node:
    graph.add_node("tools", tool_node)
    graph.add_conditional_edges('chat_node', tools_condition)
    graph.add_edge("tools", "chat_node")
else:
    graph.add_edge("chat_node", END)

#checkpointer = run_async(_init_checkpointer())

#chatbot = graph.compile(checkpointer=checkpointer)

chatbot = graph.compile() """

from langgraph.graph import StateGraph, START, END
from app.langgraph.nodes import chat_node, tool_node
from app.langgraph.state import ChatState
from langgraph.prebuilt import tools_condition

graph = StateGraph(ChatState)

graph.add_node("chat_node", chat_node)
graph.add_node("tools", tool_node)

# Start
graph.add_edge(START, "chat_node")

# 🔥 Conditional routing (tool or not)
graph.add_conditional_edges(
    "chat_node",
    tools_condition
)

# 🔥 Tool → back to chat
graph.add_edge("tools", "chat_node")

# 🔥 IMPORTANT: allow normal responses to exit
graph.add_edge("chat_node", END)

chatbot = graph.compile()