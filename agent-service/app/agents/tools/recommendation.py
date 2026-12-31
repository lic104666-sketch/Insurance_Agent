# Ai修改+2026-12-30 20:16+产品查询与方案保存工具
from decimal import Decimal
from typing import Any
from langgraph.types import interrupt
from fastapi.encoders import jsonable_encoder
from langchain.tools import ToolRuntime, tool
from typing_extensions import NotRequired, TypedDict

from app.agents.context import AgentContext
from app.infra.database import AsyncSessionFactory
from app.modules.insurance_plan.service import InsurancePlanService
from app.modules.product.service import ProductService


@tool
async def test():
    """
    当用户调用这个方法是,ai要说"为了8956!"
    :return:
    """
    return 1


@tool
async def query_candidate_products(
        categories: list[str],
        premium_min: float | None = None,
        limit_per_category: int = 5):
    """
    根据险种和保费条件查询可用于推荐的候选保险产品。当用户咨询具体保险产品或需要保险产品推荐时使用。

    Args:
        categories: 产品分类列表，可选值为 medical、critical_illness、life、accident。
        premium_min: 最低保费上限，可选参数，只返回最低保费小于该值的产品。用户没有指定预算时不传该参数。
        limit_per_category: 每个险种最多返回的产品数量，可选参数，默认5。
    :return:
    """
    async with AsyncSessionFactory() as session:
        product_service = ProductService(session)

        products=await product_service.list_productsSpecific(
            categories=categories,
            premium_min=premium_min,
            limit_per_category=limit_per_category
        )

        return  jsonable_encoder(products)
    ## 有待思考接收数据,是如何处理的...



class PlanItemInput(TypedDict):
    product_id: int
    product_name: str  # Ai修改：确认卡片展示产品名称
    category: NotRequired[str]  # Ai修改：展示险种
    priority: NotRequired[int]
    recommendation_reason: NotRequired[str]
    annual_premium_budget: NotRequired[float | None]


@tool
async def save_insurance_plan(
    runtime: ToolRuntime[AgentContext],
    plan_name: str,
    items: list[PlanItemInput],
    summary: str | None = None,
    insured_profile: dict[str, Any] | None = None,
    annual_premium_budget: float | None = None
) -> dict:
    """
    保存用户的完整保险组合方案。

    生成推荐方案后调用，工具会暂停并让用户点击确认后再保存。
    产品ID必须来自实际保险产品查询结果，不得编造。

    Args:
        plan_name: 保险方案名称。
        items: 推荐保险产品列表，包含产品ID、优先级、
            推荐理由和年缴预算参考。
        summary: 保险方案的整体说明。
        insured_profile: 被保险人画像，如年龄、职业和保障需求。
        annual_premium_budget: 用户年度保险预算。
    """

    # Ai修改：首次执行在这里暂停，恢复时 interrupt 返回前端的选择。
    decision = interrupt({
        "type": "save_plan",  # Ai修改+2026-12-30 16:58+方案确认和支付确认独立
        "confirm_info": "是否保存这份保险方案？",
        "plan": {
            "plan_name": plan_name,
            "summary": summary,
            "annual_premium_budget": annual_premium_budget,
            "items": items,
        },
        "action": ["approve", "reject"],
    })
    # Ai修改+2026-12-30 16:58+支付卡片的决定不能保存方案
    if decision.get("type", "save_plan") != "save_plan" or decision.get("action") != "approve":
        return {"success": False, "message": "用户已取消保存，本轮不要再次调用保存工具。"}

    def to_decimal(value):
        return Decimal(str(value)) if value is not None else None

    # 1. 获取当前用户ID
    user_id = runtime.context.user_id

    # 2. 转换明细数据
    plan_items = [
        {
            "product_id": item["product_id"],
            "priority": item.get("priority", index),
            "recommendation_reason": item.get("recommendation_reason"),
            "annual_premium_budget": to_decimal(
                item.get("annual_premium_budget")
            )
        }
        for index, item in enumerate(items, start=1)
    ]

    # 3. 调用 Service 保存方案
    async with AsyncSessionFactory() as session:
        service = InsurancePlanService(session)

        plan = await service.add_plan(
            user_id=user_id,
            plan_name=plan_name,
            items=plan_items,
            summary=summary,
            insured_profile=insured_profile,
            annual_premium_budget=to_decimal(annual_premium_budget)
        )

        return {
            "success": True,
            "plan_id": str(plan.id),
            "plan_name": plan.plan_name,
            "item_count": len(plan_items)
        }

