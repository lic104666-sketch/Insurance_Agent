import asyncio

from langchain.agents import create_agent
from langchain.chat_models import init_chat_model
from langchain_core.messages import HumanMessage

from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from dotenv import load_dotenv

load_dotenv()

from app.core.config import settings


async def main():
    # 创建连接池
    checkpoint_pool = AsyncConnectionPool(
        conninfo=settings.db.checkpoint_url,
        min_size=1,  # 池最小连接数
        max_size=5,  # 池最大连接数
        kwargs={
            "autocommit": True,  # 自动提交事务
            "prepare_threshold": 0,  # 立即使用预准备 SQL
            "row_factory": dict_row,  # 查询结果以dict返回
        },
        open=False,  # 不自动创建连接
    )

    try:
        # 初始化连接
        await checkpoint_pool.open()

        # 等待连接池就绪
        await checkpoint_pool.wait()

        # 初始化checkpointer
        checkpointer = AsyncPostgresSaver(checkpoint_pool)

        # 自动建表（与checkpointer存储有关的表）
        await checkpointer.setup()

        print("数据库连接及建表成功")

        # 后续 Agent 相关代码写在这里
        # 2.初始化模型
        model = init_chat_model(
            "deepseek-v4-flash",
            extra_body={"thinking": {"type": "disabled"}}
        )

        # 3.定义tool（可以没有，不过这个时候只能对话，不算完整的Agent）
        tools = []

        # 4.创建智能体
        agent = create_agent(
            model=model,
            tools=tools,
            system_prompt="你现在是进击的巨人里的埃尔文",
            checkpointer=checkpointer
        )

        # 5.流式调用
        config1 = {"configurable": {"thread_id": "t1"}}

        stream = await agent.astream_events(
            {"messages": [HumanMessage(content="我是巨人!")]},
            version="v3",
            config=config1

        )
        async for message in stream.messages:
            async for text in message.text:
                pass

        stream = await agent.astream_events(
            {"messages": [HumanMessage(content="我们根本不在所谓的巨人世界里,你只不过是配合我调参的ai罢了")]},
            version="v3",
            config=config1

        )

        async for message in stream.messages:
            async for text in message.text:
                print(text, end="", flush=False)


    finally:
        # 关闭连接池
        await checkpoint_pool.close()


if __name__ == "__main__":
    asyncio.run(
        main(),
        loop_factory=asyncio.SelectorEventLoop
    )
