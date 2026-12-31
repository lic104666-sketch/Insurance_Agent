from uuid import uuid4
from fastapi import FastAPI
from mcp.server.fastmcp import FastMCP
from langchain_core.messages import HumanMessage
from app.agents.context import AgentContext


def create_mcp_server(app: FastAPI) -> FastMCP:

    mcp = FastMCP(
        name="insurance",
        stateless_http=True,
        json_response=True,
        streamable_http_path="/"
    )

    @mcp.tool()
    async def insurance_agent(query: str) -> str:
        """保险智能体，负责保险咨询、产品查询及保险方案推荐。"""

        result = await app.state.agent.ainvoke(
            {"messages": [HumanMessage(content=query)]},
            config={"configurable": {"thread_id": str(uuid4())}},
            context=AgentContext(user_id=1)
        )

        return result["messages"][-1].text

    return mcp



