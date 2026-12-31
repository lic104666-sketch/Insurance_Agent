from datetime import datetime
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class InsurancePlanSchema(BaseModel):
    """保险方案"""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: int
    plan_name: str = Field(max_length=120)
    summary: str | None = None
    insured_profile: dict[str, Any] = Field(default_factory=dict)
    annual_premium_budget: Decimal | None = Field(
        default=None, ge=0, max_digits=14, decimal_places=2
    )
    status: Literal["uninsured", "applying", "insured"] = "uninsured"
    created_at: datetime
    updated_at: datetime


class InsurancePlanItemSchema(BaseModel):
    """保险方案产品项"""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    plan_id: UUID
    product_id: int
    priority: int = Field(default=1, ge=1)
    recommendation_reason: str | None = None
    annual_premium_budget: Decimal | None = Field(
        default=None, ge=0, max_digits=14, decimal_places=2
    )
    status: Literal["uninsured", "insured"] = "uninsured"
    created_at: datetime
    updated_at: datetime