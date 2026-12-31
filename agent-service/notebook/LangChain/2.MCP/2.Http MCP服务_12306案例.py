"""在项目目录中运行 uv run mcp_agent.py，也可以用 PyCharm 的 Python 运行模式。"""

import argparse
import asyncio
import os

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain.chat_models import init_chat_model
from langchain.messages import HumanMessage
from langchain_mcp_adapters.client import MultiServerMCPClient


async def main():
    # 1. 读取 .env 和命令行参数。直接运行时保留原来的测试消息和服务器。
    load_dotenv()
    parser = argparse.ArgumentParser(description="使用 DeepSeek 和 2.MCP 工具")
    parser.add_argument("question", nargs="?", default="给我上海去郴州的车票", help="发送给模型的问题")
    parser.add_argument(
        "--server", choices=["12306-mcp", "time-mcp", "all"], default="12306-mcp",
        help="选择服务，all 表示同时加载两个服务",
    )
    parser.add_argument("--tools-only", action="store_true", help="只列出工具，不调用模型")
    args = parser.parse_args()

    # 2.MCP 配置本地和远程 2.MCP。地址失效时，在 .env 中设置 MCP_12306_URL。
    client = MultiServerMCPClient({
        "time-mcp": {
            "transport": "stdio",
            "command": "npx",
            "args": ["-y", "time-mcp"],
        },
        "12306-mcp": {
            "transport": "streamable_http",
            "url": os.getenv(
                "MCP_12306_URL",
                "https://mcp.api-inference.modelscope.net/1c9d1d866e5c47/mcp",
            ),
        },
    })

    # 3. 拉取工具。server_name=None 会加载所有已配置的服务。
    server_name = None if args.server == "all" else args.server
    tools = await client.get_tools(server_name=server_name)
    print("已加载工具", [tool.name for tool in tools])
    if args.tools_only:
        return

    # 4. 初始化模型，创建 Agent。
    if not os.getenv("DEEPSEEK_API_KEY"):
        raise SystemExit("请在项目 .env 中配置 DEEPSEEK_API_KEY。")
    model = init_chat_model(
        model="deepseek-v4-flash",
        model_provider="deepseek",
        extra_body={"thinking": {"type": "disabled"}},
    )
    agent = create_agent(model=model, tools=tools)

    # 5. 异步调用，保留完整消息记录。
    response = await agent.ainvoke({"messages": [HumanMessage(args.question)]})
    print(response)


if __name__ == "__main__":
    asyncio.run(main())
