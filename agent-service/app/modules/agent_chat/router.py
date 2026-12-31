from typing import Annotated
from fastapi import Query
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi import Header
from starlette.responses import StreamingResponse

from app.infra.database import get_session
from app.modules.agent_chat.schemas import ChatRequest
from fastapi import Form  # Ai修改+2026-12-30 19:07+接收聊天理赔表单
from app.modules.business.schemas import ClaimCreate
from app.modules.chat_thread.schemas import ChatThreadResponse, ChatThreadCreate
from app.modules.chat_thread.service import ChatThreadService
from app.modules.product.schemas import ProductResponse
from app.modules.product.service import ProductService
from app.modules.agent_chat.schemas import ChatHistoryResponse
from app.modules.agent_chat.service import ChatAgentService
from app.modules.chat_thread.exceptions import ChatThreadNotFoundError  # Ai修改+2026-12-30 17:07+支付卡片归属校验
from fastapi import Response, status
from uuid import UUID
from fastapi import APIRouter, Depends, Request
from app.modules.agent_chat.service import ChatAgentService

router = APIRouter(prefix="/api/v1", tags=["agent-chat"])


# 依赖注入函数
def get_service(request: Request, session: AsyncSession = Depends(get_session)) -> ChatAgentService:
    return ChatAgentService(session, agent=request.app.state.agent)


@router.post("/chat", summary="ai会话")
async def chat_with_agent(
        chatrequest: ChatRequest,
        user_id: Annotated[int, Header(alias="x-user-id")],
        chat_agent_service: ChatAgentService = Depends(get_service)
) -> ChatThreadResponse:
    # Ai修改+2026-12-30 17:07+投保信息不再打印到终端

    return StreamingResponse(
        # Ai修改：把按钮选择传给工作流。
        chat_agent_service.chat_agent(user_id, chatrequest.message, chatrequest.thread_id, chatrequest.decision),
        media_type="text/event-stream"
    )


# Ai修改+2026-12-30 19:07+文件使用 multipart 传输，回复仍通过 SSE 返回
@router.post("/chat/{thread_id}/claims/{interrupt_id}", summary="确认聊天中的理赔申请")
async def confirm_claim(
    thread_id: UUID,
    interrupt_id: str,
    form: Annotated[ClaimCreate, Form(media_type="multipart/form-data")],
    user_id: Annotated[int, Header(alias="x-user-id")],
    service: ChatAgentService = Depends(get_service),
):
    decision = {"type": "claim_application", "interrupt_id": interrupt_id, "action": "approve"}
    return StreamingResponse(
        service.chat_agent(user_id, None, thread_id, decision, claim_form=form),
        media_type="text/event-stream",
    )


@router.get(
    "/chat-threads/{thread_id}/messages",
    summary="查询指定会话的历史消息",
    response_model=ChatHistoryResponse
)
async def get_chat_messages(
        thread_id: UUID,
        user_id: Annotated[int, Header(alias="x-user-id")],  # Ai修改+2026-12-30 17:07+读取会话中的支付卡片
        service: ChatAgentService = Depends(get_service)
) -> ChatHistoryResponse:
    # Ai修改+2026-12-30 17:07+仅返回当前用户的会话和订单信息
    if await service.repository.find_owned(thread_id, user_id) is None:
        raise ChatThreadNotFoundError
    return await service.get_messages(str(thread_id))





















