from attr import dataclass
from sqlalchemy.ext.asyncio.session import AsyncSession

from app.infra.database import AsyncSessionFactory
from app.modules.chat_thread.models import ChatThread
from app.modules.chat_thread.schemas import ChatThreadResponse
from sqlalchemy import select
from uuid import UUID

@dataclass
class ChatThreadRepository:

    session:AsyncSession

    #1.进行添加聊天会话操作,具体业务在service层进行
    async def add_chat(self,chatThread:ChatThread) -> ChatThreadResponse:
        self.session.add(chatThread)

    #2.查询会话
    async def list_by_user(self, user_id: int) -> list[ChatThread]:
        result = await self.session.scalars(
            select(ChatThread)
            .where(ChatThread.user_id == user_id)
            .order_by(
                ChatThread.updated_at.desc(),
                ChatThread.created_at.desc(),
            )
        )
        return list(result.all())




    #3. 重命名会话
    async def find_owned(
        self,
        thread_id: UUID,
        user_id: int,
    ) -> ChatThread | None:
        return await self.session.scalar(
            select(ChatThread).where(
                ChatThread.id == thread_id,
                ChatThread.user_id == user_id,
            )
        )
    #4.删除会话
    async def delete(self, thread: ChatThread) -> None:
        await self.session.delete(thread)