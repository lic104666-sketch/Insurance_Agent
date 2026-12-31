# Ai修改+2026-12-30 20:16+理赔业务工具
from uuid import UUID, uuid5

from fastapi import HTTPException
from fastapi.encoders import jsonable_encoder
from langchain.tools import ToolRuntime, tool
from langgraph.types import interrupt

from app.agents.context import AgentContext
from app.infra.database import AsyncSessionFactory
from app.modules.business.service import BusinessService


@tool
async def query_user_policies(runtime: ToolRuntime[AgentContext]) -> list:
    """列出当前用户可申请理赔的保单。id 是保单 ID，product_id 用于检索条款。"""
    async with AsyncSessionFactory() as session:
        policies = await BusinessService(session).policies(runtime.context.user_id)

    fields = ("id", "policy_number", "product_id", "product_name", "category", "effective_at", "expires_at", "status")
    return [
        jsonable_encoder(policy, include=set(fields))
        for policy in policies if policy["status"] in ("active", "expired")
    ]


@tool
async def query_claim_records(runtime: ToolRuntime[AgentContext]) -> list:
    """查询当前用户的理赔记录，不返回附件或事故原文。"""
    async with AsyncSessionFactory() as session:
        records = await BusinessService(session).claims(runtime.context.user_id)

    fields = {"claim_number", "policy_number", "product_name", "submitted_at", "status", "review_note", "amount"}
    return [jsonable_encoder(record, include=fields) for record in records]


@tool
async def submit_claim(
    policy_id: str,
    required_materials: list[str],
    runtime: ToolRuntime[AgentContext],
) -> dict:
    """用户选好保单后打开理赔表单，等待用户亲自提交或取消。"""
    # 1. 从本人保单中取真实数据，不能只信模型传入的编号。
    uid = runtime.context.user_id
    async with AsyncSessionFactory() as session:
        policies = await BusinessService(session).policies(uid)
    policy = next((row for row in policies if str(row["id"]) == policy_id), None)
    if not policy or policy["status"] not in ("active", "expired"):
        return {"error": "请重新选择本人可申请理赔的保单。"}

    # 2. 首次运行时暂停，前端根据 type 展示申请表。
    decision = interrupt({
        "type": "claim_application",
        "confirm_info": "请核对保单并填写理赔申请",
        "policy": jsonable_encoder(policy, include={
            "id", "policy_number", "product_name", "effective_at", "expires_at",
        }),
        "required_materials": required_materials,
        "action": ["approve", "reject"],
    })

    # 3. 恢复后只处理本人确认的表单，文件通过运行时上下文传入。
    if decision.get("action") != "approve":
        return {"message": "用户取消了理赔申请，请停止办理。"}
    form = runtime.context.claim_form
    if form is None or str(form.policy_id) != policy_id:
        return {"error": "表单与保单不匹配，未提交。"}

    # 4. 同一次确认使用相同的案件 ID，复用手动申请的业务逻辑。
    claim_id = uuid5(UUID(policy_id), decision["interrupt_id"])
    try:
        async with AsyncSessionFactory() as session:
            await BusinessService(session).submit(uid, form, claim_id=claim_id)
    except HTTPException as exc:
        return {"error": exc.detail}
    return {"message": "已提交，等待人工审核", "claim_number": "CLM-" + claim_id.hex}
