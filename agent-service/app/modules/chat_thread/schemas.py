from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field, field_validator
from pydantic import BaseModel, Field, field_validator, ConfigDict

class ChatThreadCreate(BaseModel):
    """创建会话请求"""

    title: str = Field(default="新会话", min_length=1, max_length=200)

    @field_validator("title", mode="before")
    @classmethod
    def normalize_title(cls, value: str) -> str:
        return value.strip()


class ChatThreadResponse(BaseModel):
    """会话响应"""
    model_config = ConfigDict(from_attributes=True) #from_attributes=True 表示允许 Pydantic 从其他类的实例对象中读取对应的属性。

    id: UUID
    title: str
    created_at: datetime
    updated_at: datetime