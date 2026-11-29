from langchain_openai import ChatOpenAI, OpenAIEmbeddings
from app.langgraph.state import ChatState
from langchain_community.tools import DuckDuckGoSearchRun
from langchain_core.tools import tool
from langchain_core.runnables.config import RunnableConfig
from langchain_core.messages import SystemMessage
from langgraph.prebuilt import ToolNode
from app.core.config import settings
import requests

from dotenv import load_dotenv
import os

""" llm = ChatGoogleGenerativeAI(model="gemini-2.5-flash") """
"""hf_llm = HuggingFaceEndpoint(
    repo_id="Qwen/Qwen2.5-7B-Instruct",  # ⚠️ use 9B, not 31B
    huggingfacehub_api_token=settings.HUGGINGFACE_ACCESS_TOKEN,
    temperature=0.7,
    max_new_tokens=512
)"""

load_dotenv()
api_key = os.getenv("OPENAI_API_KEY")
base_url = os.getenv("LLM_BASE_URL")

llm = ChatOpenAI(
    model="gpt-5.4-mini",
    openai_api_key=api_key,
    base_url=base_url
)

embeddigs = OpenAIEmbeddings(model="text-embedding-3-small")

search_tool = DuckDuckGoSearchRun(response_format='content')

@tool
def calculator(num1: int, num2: int, operation: str) -> dict:
    """
    Do the mentioned arithmatic operation between two numbers.
    For example: add 19 with 6, the num1 contains 19, num2 contains 6 and operation is add.
    supported operations: add, sub, mult, div
    """
    try:
        if operation == 'add':
            result = num1 + num2
        elif operation == 'sub':
            result = num1 - num2
        elif operation == 'mult':
            result = num1 * num2
        elif operation == 'div':
            if num2 == 0:
                return {'error': 'division by zero is not allowed'}
            result = num1 / num2
        else:
            return {'errror': f'unsupported operation {operation}'}
        return {
            'num1': num1,
            'num2': num2,
            'operation': operation,
            'result': result
        }
    except Exception as e:
        return {'error': str(e)}
    
@tool
def stock_price(symbol: str):
    """
    Fetch stock price by the given symbol(e.g. AAPL, TSLA)
    Use given API key for fetch the stock price details.
    """
    url =  f"https://www.alphavantage.co/query?function=GLOBAL_QUOTE&symbol={symbol}&apikey={settings.STOCK_API_KEY}"
    response = requests.get(url=url)
    return response.json()

tools = [calculator, stock_price, search_tool]

llm_with_tools = llm.bind_tools(tools)

async def chat_node(state: ChatState, **kwargs):
    config: RunnableConfig = kwargs.get("config", {})

    messages = [
        SystemMessage(content="""
            You are a helpful assistant.

            You MUST use tools when needed.

            Available tools:
            - calculator(num1, num2, operation)
            - stock_price(symbol)
            - search_tool(query)

            IMPORTANT:
            - If a tool is needed, respond ONLY with a tool call.
            - Do NOT explain before calling a tool.
            - Always return structured tool arguments.

            If no tool is needed, answer normally.
            """),
        *state["messages"]
    ]
    # llm_with_tools removed
    """ async for chunk in llm_with_tools.astream(messages, config=config):
        yield {
            "messages": [chunk]
        } """
    response = llm_with_tools.invoke(
        messages,
        config=config
    )
    return {'messages': [response]}

tool_node = ToolNode(tools)