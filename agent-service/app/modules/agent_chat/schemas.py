from uuid import UUID
from typing import Literal
from typing import Any

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    """基础对话请求"""

    thread_id: UUID
    # Ai修改：普通聊天传 message，点击确认或取消传 decision。
    message: str | None = Field(default=None, min_length=1)
    decision: dict[str, Any] | None = None




class ChatMessageResponse(BaseModel):
    """历史消息"""

    role: Literal["user", "assistant"]
    content: str
    additional_info: dict[str, dict] | None = None

class ChatHistoryResponse(BaseModel):
    """会话历史响应"""

    thread_id: UUID
    messages: list[ChatMessageResponse]
    interrupt: dict | None = None  # Ai修改：重新打开会话时展示待确认方案
