# Ai修改+2026-12-30 14:46：手动投保、保单及理赔接口的请求校验和响应模型
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal, Self
from uuid import UUID

from fastapi import UploadFile
from pydantic import BaseModel, ConfigDict, Field, PlainSerializer, StringConstraints, model_validator

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
# 服务层保持 Decimal 精度，输出 JSON 时沿用前端原有的数字格式。
Money = Annotated[Decimal, PlainSerializer(lambda value: float(value), return_type=float, when_used="json")]


class OrderCreate(BaseModel):
    """创建投保订单。直接投保时可省略方案和方案项。"""

    model_config = ConfigDict(extra="forbid")

    product_id: int = Field(gt=0)
    holder_name: Name
    insured_name: Name
    phone: str = Field(pattern=r"^1[0-9]{10}$")
    request_id: UUID
    plan_id: UUID | None = None
    item_id: UUID | None = None

    @model_validator(mode="after")
    def check_plan_pair(self) -> Self:
        if (self.plan_id is None) != (self.item_id is None):
            raise ValueError("方案和方案项需要同时提供")
        return self


class ClaimCreate(BaseModel):
    """用户以 multipart/form-data 提交的理赔申请。"""

    policy_id: UUID
    incident_date: date
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    description: str = Field(min_length=1, max_length=1500, pattern=r"\S")
    files: list[UploadFile] = Field(min_length=1, max_length=3)


class ClaimReview(BaseModel):
    """人工审核决定。"""

    action: Literal["approved", "rejected"]
    note: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
    reviewer: Name


class IdResponse(BaseModel):
    """创建或更新操作返回的业务记录 ID。"""

    id: UUID


class PlanItemResponse(IdResponse):
    plan_id: UUID
    product_id: int
    status: Literal["uninsured", "insured"]


class PlanResponse(IdResponse):
    plan_name: str
    status: Literal["uninsured", "applying", "insured"]
    items: list[PlanItemResponse]


class OrderResponse(IdResponse):
    order_number: str
    product_name: str
    total_premium: Money
    status: Literal["pending_payment", "pending_policy", "paid", "completed", "cancelled"]
    created_at: datetime


class PolicyResponse(IdResponse):
    policy_number: str
    application_no: str | None
    holder_name: str | None
    insured_name: str | None
    premium_amount: Money | None
    effective_at: datetime
    expires_at: datetime | None
    status: Literal["pending", "active", "expired", "terminated"]
    product_name: str
    insurer: str
    category: Literal["medical", "critical_illness", "accident", "life"]


class MaterialResponse(IdResponse):
    """列表仅展示材料元数据，文件内容由下载接口返回。"""

    name: str


class ClaimResponse(IdResponse):
    """用户理赔记录和审核队列共用，允许旧案件缺少出险日期等信息。"""

    claim_number: str | None
    amount: Money | None
    description: str | None
    status: Literal["submitted", "reviewing", "approved", "rejected", "paid"]
    incident_date: date | None
    submitted_at: datetime
    review_note: str | None
    reviewed_at: datetime | None
    reviewer: str | None
    policy_number: str | None
    insured_name: str | None
    product_name: str | None
    materials: list[MaterialResponse]
