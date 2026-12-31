from dataclasses import dataclass, field
from decimal import Decimal
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.insurance_plan.models import (
    InsurancePlan, InsurancePlanItem
)
from app.modules.insurance_plan.repository import InsurancePlanRepository


@dataclass
class InsurancePlanService:

    session: AsyncSession
    repository: InsurancePlanRepository = field(init=False)

    def __post_init__(self):
        self.repository = InsurancePlanRepository(self.session)

    # ==================== 保险方案 ====================

    # 1. 添加保险方案
    async def add_plan(
            self,
            user_id: int,
            plan_name: str,
            items: list[dict[str, Any]],
            summary: str | None = None,
            insured_profile: dict[str, Any] | None = None,
            annual_premium_budget: Decimal | None = None
    ) -> InsurancePlan:
        # 1. 封装保险方案主表
        plan = InsurancePlan(
            user_id=user_id,
            plan_name=plan_name,
            summary=summary,
            insured_profile=insured_profile or {},
            annual_premium_budget=annual_premium_budget
        )

        # 2. 封装保险方案明细表
        plan_items = [
            InsurancePlanItem(
                product_id=item["product_id"],
                priority=item.get("priority", index),
                recommendation_reason=item.get("recommendation_reason"),
                annual_premium_budget=item.get("annual_premium_budget")
            )
            for index, item in enumerate(items, start=1)
        ]
        # 3. 保存完整方案并自动提交事务
        async with self.session.begin():
            result = await self.repository.add_plan(plan, plan_items)
        return result

