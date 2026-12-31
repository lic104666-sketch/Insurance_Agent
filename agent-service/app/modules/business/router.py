# Ai修改+2026-12-30 14:47：路由声明请求和响应模型，业务处理交给 BusinessService
from app.core.config import settings  # Ai修改+2026-12-30 15:09
import secrets
from typing import Annotated
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, Depends, Form, Header, HTTPException, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.infra.database import get_session
from .schemas import (
    ClaimCreate,
    ClaimResponse,
    ClaimReview,
    IdResponse,
    OrderCreate,
    OrderResponse,
    PlanResponse,
    PolicyResponse,
)
from .service import BusinessService

router = APIRouter(prefix="/api/v1", tags=["手动投保与理赔"])
# Ai修改+2026-12-30 15:09：优先使用固定审核口令
review_key = settings.app.claim_review_key or secrets.token_urlsafe(18)


def service(db: AsyncSession = Depends(get_session)) -> BusinessService:
    return BusinessService(db)


def reviewer(x_review_key: str = Header("")):
    if not secrets.compare_digest(x_review_key.encode(), review_key.encode()):
        raise HTTPException(403, "审核口令不正确")


Service = Annotated[BusinessService, Depends(service)]
UserId = Annotated[int, Header(alias="x-user-id")]


@router.get("/insurance-plans/{plan_id}", response_model=PlanResponse, summary="查询方案投保状态")
async def plan(plan_id: UUID, user_id: UserId, svc: Service):
    return await svc.plan(user_id, plan_id)


@router.get("/orders", response_model=list[OrderResponse], summary="查询我的订单")
async def orders(user_id: UserId, svc: Service):
    return await svc.orders(user_id)


@router.post("/orders", response_model=IdResponse, summary="创建投保订单")
async def order(body: OrderCreate, user_id: UserId, svc: Service):
    return await svc.create_order(user_id, body)


@router.post("/orders/{oid}/pay", response_model=IdResponse, summary="模拟支付并返回保单 ID")
async def pay(oid: UUID, user_id: UserId, svc: Service):
    return await svc.pay(user_id, oid)


@router.get("/policies", response_model=list[PolicyResponse], summary="查询我的保单")
async def policies(user_id: UserId, svc: Service):
    return await svc.policies(user_id)


@router.post("/claims", response_model=IdResponse, summary="提交理赔申请及材料")
async def submit(
    form: Annotated[ClaimCreate, Form(media_type="multipart/form-data")],
    user_id: UserId,
    svc: Service,
):
    return await svc.submit(user_id, form)


@router.get("/claims", response_model=list[ClaimResponse], summary="查询我的理赔记录")
async def claims(user_id: UserId, svc: Service):
    return await svc.claims(user_id)


@router.get("/review/claims", dependencies=[Depends(reviewer)],
            response_model=list[ClaimResponse], summary="查询待审核案件")
async def queue(svc: Service):
    return await svc.claims(None)


@router.post("/review/claims/{cid}", dependencies=[Depends(reviewer)],
             response_model=IdResponse, summary="提交人工审核结果")
async def review(cid: UUID, body: ClaimReview, svc: Service):
    return await svc.review(cid, body)


@router.get("/materials/{mid}", response_class=Response, summary="下载理赔材料")
async def material(mid: UUID, user_id: UserId, svc: Service, x_review_key: str = Header("")) -> Response:
    if x_review_key:
        reviewer(x_review_key)
    row = await svc.material(user_id, mid, is_reviewer=bool(x_review_key))
    return Response(
        bytes(row["content"]),
        media_type=row["media_type"],
        headers={
            "Content-Disposition": "attachment; filename*=UTF-8''" + quote(row["file_name"]),
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )
