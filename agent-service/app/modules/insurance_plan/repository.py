from dataclasses import dataclass
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.insurance_plan.models import InsurancePlan, InsurancePlanItem


@dataclass
class InsurancePlanRepository:

    session: AsyncSession

    # ==================== 保险方案 ====================

    # 1. 添加保险方案
    async def add_plan(
            self,
            plan: InsurancePlan,
            items: list[InsurancePlanItem]
    ) -> InsurancePlan:
        # 1. 添加保险方案主表
        self.session.add(plan)
        await self.session.flush()

        # 2. 将主表ID绑定到所有明细项
        for item in items:
            item.plan_id = plan.id

        # 3. 批量添加明细项
        self.session.add_all(items)
        await self.session.flush()

        return plan

