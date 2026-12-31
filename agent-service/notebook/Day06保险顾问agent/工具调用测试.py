import asyncio
from pprint import pprint
from uuid import uuid4
from app.main import app, lifespan


async def main():
    async with lifespan(app):
        agent = app.state.agent

        stream = await agent.astream_events(
            {"messages": [{"role": "user", "content": "请调用test工具"}]},
            config={"configurable": {"thread_id": str(uuid4())}},
            version="v3"
        )

        async for msg in stream.messages:
            async for tool_call in msg.tool_calls:
                pprint(tool_call)


if __name__ == "__main__":
    asyncio.run(main(), loop_factory=asyncio.SelectorEventLoop)