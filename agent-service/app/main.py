import asyncio

import checkpointer
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.core.config import settings
from app.core.logging import configure_logging, get_logger
import uvicorn
from contextlib import asynccontextmanager

from app.infra.checkpointer import close_checkpointer, init_checkpointer
from app.modules.product.router import router as product_router
from app.modules.chat_thread.router import router as chat_thread_router
from app.core.exceptions import ApplicationError
from fastapi.responses import JSONResponse
from fastapi import  Request
from app.modules.agent_chat.router import router as chat_agent_router
# Ai修改+2026-12-30 09:20：接入手动业务
from app.modules.business.router import router as business_router, review_key
from app.agents.graph.orchestrator import init_insurance_orchestrator  # Ai修改+2026-12-30 20:21+主图启动入口
from app.mcp_server.server import create_mcp_server
from mcp.server.fastmcp import FastMCP

# 初始化日志系统
configure_logging(settings.logging.level)
logger = get_logger(__name__)



# 生命周期管理（预留）
@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info(f"【{settings.app.name}】应用启动中...")

    from app.infra.database import check_database, close_database
    from app.rag import close_rag  # 导入模块就会初始化
    try:
        # 1.检查业务数据库连接
        await check_database()
        # Ai修改+2026-12-30 09:20：未配置固定审核口令时，在本机启动终端提示本次演示口令
        if not settings.app.claim_review_key:  # Ai修改+2026-12-30 15:09：固定口令不打印
            print("本次演示的理赔审核口令", review_key)

        # 2.初始化Checkpointer
        checkpointer = await init_checkpointer()

        # 3.初始化保险顾问Agent
        # Ai修改+2026-12-30 20:17+由主图统一初始化各业务 Agent
        app.state.agent = init_insurance_orchestrator(checkpointer)

        # .启动MCP会话管理器
        async with mcp.session_manager.run():
            logger.info("MCP服务启动成功")
            yield
    finally:
        logger.info("应用关闭中... ")

        # 4.关闭Checkpointer连接池
        await close_checkpointer()

        # 5.关闭SQLAlchemy连接池
        await close_database()
        
        # 6.关闭RAG资源
        close_rag()

app = FastAPI(
    title=settings.app.name,
    debug=settings.app.debug,
    lifespan=lifespan,
)

# 1.创建MCP服务
mcp = create_mcp_server(app)
# 2.挂载MCP服务
app.mount("/mcp", mcp.streamable_http_app())

app.include_router(product_router)
app.include_router(chat_thread_router)
app.include_router(chat_agent_router)
app.include_router(business_router)  # Ai修改+2026-12-30 09:20


@app.exception_handler(ApplicationError)  #处理相关异常的统一写法,不同的异常都继承ApplicationError,在根据具体异常报出,这时函数体中的异常信息就是对应继承类的异常消息,,就是java的对象思维
async def handle_application_error(
    request: Request,
    exc: ApplicationError, # 捕获到的异常（这里用自定义异常基类捕获，所有业务异常都会匹配到）
) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code, # 异常中自带status
        content={
            "code": exc.code,        # 异常中自带code
            "message": exc.message,  # 异常中自带message
        },
    )

@app.get("/health", summary="健康检测接口")
async def health_check() -> dict[str, str]:
    logger.info("执行健康检查")
    return {"status": "ok"}


import warnings
from langchain_core._api import LangChainBetaWarning

warnings.filterwarnings(
    "ignore",
    category=LangChainBetaWarning
)


if __name__ == "__main__":
    import sys
    uvicorn.run(
        "app.main:app",
        host=settings.app.host,
        port=settings.app.port,
        reload=False,
        loop = "asyncio:SelectorEventLoop" if sys.platform == "win32" else "auto"
    )


