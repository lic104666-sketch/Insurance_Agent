from dataclasses import dataclass

from dataclasses import dataclass, field

from langgraph.graph.state import CompiledStateGraph
from sqlalchemy.ext.asyncio.session import AsyncSession

from app.modules.chat_thread.models import ChatThread
from app.modules.chat_thread.repository import ChatThreadRepository
from app.modules.chat_thread.schemas import ChatThreadResponse, ChatThreadCreate
from uuid import UUID
from app.modules.chat_thread.exceptions import ChatThreadNotFoundError


@dataclass
class ChatThreadService:

    session: AsyncSession
    agent: CompiledStateGraph
    repository: ChatThreadRepository = field(init=False)

    def __post_init__(self):
        self.repository = ChatThreadRepository(self.session)

    async def add_chat(self, user_id: int, chatThreadCreate: ChatThreadCreate) -> ChatThreadResponse:
        chatThread = ChatThread(user_id=user_id, title=chatThreadCreate.title)

        ctr = ChatThreadRepository(self.session)
        await ctr.add_chat(chatThread)
        await self.session.commit()
        await self.session.refresh(chatThread)  #从数据库中重新查询数据，并更新 chatThread 实例对象中的属性值。

        return ChatThreadResponse.model_validate(chatThread)

    # 查询会话
    async def list_by_user(self, user_id: int) -> list[ChatThread]:
        return await self.repository.list_by_user(user_id)

    # 3. 重命名会话
    async def rename(
            self,
            thread_id: UUID,
            user_id: int,
            title: str
    ) -> ChatThread:
        async with self.session.begin():
            # 1.根据thread_id和user_id查询，判断是否匹配
            thread = await self.repository.find_owned(thread_id, user_id)
            if thread is None:
                # 为None，说明不存在，或者不属于当前用户，抛出异常
                # raise: 就是指扔出去一个异常，代码会立刻终止，结束运行，把异常扔给调用者
                raise ChatThreadNotFoundError

            # 2.查询后直接修改字段，触发数据库更新
            thread.title = title

            # 3.刷新数据，重新从数据库中查出最新值
            await self.session.flush()
            await self.session.refresh(thread)

        return thread

    #4.删除会话
    async def delete(
            self,
            thread_id: UUID,
            user_id: int,
    ) -> None:
        async with self.session.begin():
            # 1.校验会话归属
            thread = await self.repository.find_owned(thread_id, user_id)
            if thread is None:
                raise ChatThreadNotFoundError

            # 2.删除Checkpointer中的会话状态
            await self.agent.checkpointer.adelete_thread(str(thread_id))

            # 3.删除会话元数据
            await self.repository.delete(thread)

