from typing import Annotated
from fastapi import Query
from fastapi import APIRouter, Depends,Request
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi import Header
from app.infra.database import get_session
from app.modules.chat_thread.schemas import ChatThreadResponse, ChatThreadCreate
from app.modules.chat_thread.service import ChatThreadService
from app.modules.product.schemas import ProductResponse
from app.modules.product.service import ProductService

from fastapi import Response, status
from uuid import UUID

router = APIRouter(prefix="/api/v1/chat-threads", tags=["chat-threads"])


async def get_service(
        request:Request,
        session: AsyncSession = Depends(get_session)
) -> ChatThreadService:
    return ChatThreadService(session,agent=request.app.state.agent)


@router.post("", response_model=ChatThreadResponse, summary="创建会话")
async def create_chat_thread(
        title: ChatThreadCreate,
        user_id: int = Header(alias="x-user-id"),
        service: ChatThreadService = Depends(get_service)
) -> ChatThreadResponse:
    print(title)

    return await service.add_chat(user_id, title)


@router.get("", response_model=list[ChatThreadResponse], summary="查询会话列表")
async def list_chat_threads(
        user_id: Annotated[int, Header(alias="x-user-id")],
        service: ChatThreadService = Depends(get_service),
):
    """查询当前用户的会话列表"""
    return await service.list_by_user(user_id)


@router.patch("/{thread_id}", response_model=ChatThreadResponse, summary="重命名会话")
async def rename(
        thread_id: UUID,
        request: ChatThreadCreate,
        user_id: Annotated[int, Header(alias="x-user-id")],
        service: ChatThreadService = Depends(get_service),
):
    """重命名会话"""
    return await service.rename(thread_id, user_id, request.title)


@router.delete(
    "/{thread_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="删除指定会话"
)
async def delete_chat_thread(
        thread_id: UUID,
        user_id: Annotated[int, Header(alias="x-user-id")],
        service: ChatThreadService = Depends(get_service),
) -> Response:
    """删除指定会话"""

    await service.delete(thread_id, user_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
