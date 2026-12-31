# Ai修改+2026-12-30 20:16+投保支付业务工具
from uuid import UUID, uuid5

from fastapi import HTTPException
from fastapi.encoders import jsonable_encoder
from langchain.tools import ToolRuntime, tool
from langchain_core.messages import HumanMessage
from langgraph.types import interrupt
from pydantic import ValidationError

from app.agents.context import AgentContext
from app.infra.database import AsyncSessionFactory
from app.modules.business.schemas import OrderCreate
from app.modules.business.service import BusinessService


@tool
async def query_purchase_options(runtime: ToolRuntime[AgentContext]) -> dict:
    """查询可投保产品、当前用户已保存方案中未投保的产品和待支付订单。"""
    async with AsyncSessionFactory() as session:
        options = await BusinessService(session).purchase_options(runtime.context.user_id)
        return jsonable_encoder(options)


@tool
async def purchase_insurance(
    runtime: ToolRuntime[AgentContext],
    product_id: int | None = None,
    holder_name: str | None = None,
    insured_name: str | None = None,
    phone: str | None = None,
    plan_id: str | None = None,
    item_id: str | None = None,
    order_id: str | None = None,
) -> dict:
    """新投保传产品ID、投保人、被保险人、电话，方案投保另传方案和方案项ID。续付只传待支付订单的 order_id。"""
    uid = runtime.context.user_id
    messages = runtime.state["messages"]
    if sum(c["name"] == "purchase_insurance" for c in messages[-1].tool_calls) > 1:
        return {"error": "一次只能确认一笔订单，请让用户选定一款产品。"}

    try:
        async with AsyncSessionFactory() as session:
            service = BusinessService(session)
            if order_id:
                oid = UUID(order_id)
            else:
                # Ai修改+2026-12-30 16:58+中断恢复时重放同一工具调用，复用原订单的幂等键
                turn = next(m for m in reversed(messages) if isinstance(m, HumanMessage))
                thread = UUID(str(runtime.config["configurable"]["thread_id"]))
                request_id = uuid5(thread, f"{turn.id}:{runtime.tool_call_id}")
                form = OrderCreate(
                    product_id=product_id, holder_name=holder_name, insured_name=insured_name,
                    phone=phone, request_id=request_id, plan_id=plan_id, item_id=item_id,
                )
                oid = (await service.create_order(uid, form))["id"]
            order = await service.checkout(uid, oid)

        if order["status"] == "completed":
            return {"status": "completed", "message": "订单已出单，无需重复支付。"}
        if order["status"] != "pending_payment":
            return {"error": "当前订单不可支付。"}

        # Ai修改+2026-12-30 16:58+仅展示数据库订单快照，等待期间不占用订单事务
        decision = interrupt({
            "type": "purchase",
            "confirm_info": "确认投保并模拟支付？",
            "order": jsonable_encoder(order),
            "action": ["approve", "reject"],
        })
        if (decision.get("type") != "purchase" or decision.get("order_id") != str(oid)
                or decision.get("action") != "approve"):
            return {"status": "pending_payment", "message": "已取消本次支付，订单保留在我的订单中。"}

        async with AsyncSessionFactory() as session:
            policy = await BusinessService(session).pay(uid, oid)
        return {"status": "completed", "policy_id": str(policy["id"]), "message": "模拟支付成功，保单已生成。"}
    except ValidationError as exc:
        return {"error": "请核对以下投保字段", "fields": [e["loc"] for e in exc.errors()]}
    except ValueError:
        return {"error": "订单编号不正确，请重新查询。"}
    except HTTPException as exc:
        return {"error": exc.detail}
