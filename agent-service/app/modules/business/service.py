# Ai修改+2026-12-30 15:01：Service 负责业务判断和事务边界，数据库读写委托给 BusinessRepository。
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from .repository import BusinessRepository, Row
from .schemas import ClaimCreate, ClaimReview, OrderCreate


def require_record(record: Row | None) -> Row:
    if record is None:
        raise HTTPException(404, "记录不存在或无权访问")
    return record


@dataclass
class BusinessService:
    session: AsyncSession
    repository: BusinessRepository = field(init=False)

    def __post_init__(self):
        self.repository = BusinessRepository(self.session)

    async def plan(self, uid: int, plan_id: UUID):
        plan = require_record(await self.repository.find_plan(uid, plan_id))
        plan["items"] = await self.repository.list_plan_items(plan_id)
        return plan

    async def orders(self, uid: int):
        return await self.repository.list_orders(uid)

    # Ai修改+2026-12-30 16:58+Agent 只读查询，确认金额取自已保存的订单
    async def purchase_options(self, uid: int):
        return {
            "products": await self.repository.purchase_options(uid),
            "pending_orders": [row for row in await self.orders(uid) if row["status"] == "pending_payment"],
        }

    async def checkout(self, uid: int, oid: UUID):
        return require_record(await self.repository.find_checkout(uid, oid))

    async def create_order(self, uid: int, form: OrderCreate):
        async with self.session.begin():
            # 同一用户重复下单时，先查幂等键，再核对投保信息。
            require_record(await self.repository.lock_active_user(uid))
            key = f"manual:{uid}:{form.item_id or form.request_id}"
            old = await self.repository.find_order_by_key(uid, key)
            if old:
                original = old["items"][0]
                fields = form.model_dump(mode="json", exclude={"request_id"})
                if any(original.get(k) != v for k, v in fields.items()):
                    raise HTTPException(409, "已存在不同信息的订单，请到我的订单查看")
                return {"id": old["id"]}

            product = require_record(await self.repository.find_active_product(form.product_id))
            price = product["min_premium"]
            if price is None or price <= 0:
                raise HTTPException(409, "该产品暂无演示报价")

            if form.item_id and form.plan_id:
                require_record(await self.repository.lock_uninsured_item(
                    uid, form.plan_id, form.item_id, form.product_id
                ))
                await self.repository.set_plan_status(form.plan_id, "applying")

            oid = uuid4()
            item = dict(form.model_dump(mode="json"), name=product["name"])
            await self.repository.add_order(uid, oid, "SIM-" + oid.hex, key, item, price)
            return {"id": oid}

    async def pay(self, uid: int, oid: UUID):
        # 出单、更新方案和完成订单必须同时成功。
        async with self.session.begin():
            order = require_record(await self.repository.lock_order(uid, oid))
            number = order["order_number"]
            if order["status"] == "completed":
                return require_record(await self.repository.find_policy_by_order(uid, number))
            if order["status"] != "pending_payment":
                raise HTTPException(409, "当前订单不可支付")

            item = order["items"][0]
            pid = uuid4()
            await self.repository.add_policy(uid, pid, "POL-" + pid.hex, number, item, order["total_premium"])
            if item["item_id"]:
                plan_id = UUID(item["plan_id"])
                require_record(await self.repository.lock_plan(uid, plan_id))
                require_record(await self.repository.mark_item_insured(
                    plan_id, UUID(item["item_id"]), item["product_id"]
                ))
                remaining = await self.repository.has_uninsured_items(plan_id)
                await self.repository.set_plan_status(plan_id, "applying" if remaining else "insured")

            await self.repository.complete_order(oid)
            return {"id": pid}

    async def policies(self, uid: int):
        return await self.repository.list_policies(uid)

    # Ai修改+2026-12-30 19:06+手动申请与聊天申请共用入口，同一个中断只生成一条案件
    async def submit(self, uid: int, form: ClaimCreate, *, claim_id: UUID | None = None):
        # 文件检查在事务外完成，避免读取文件时长时间占用保单行锁。
        materials = []
        signatures = {
            ".pdf": (b"%PDF-", "application/pdf"),
            ".png": (b"\x89PNG\r\n\x1a\n", "image/png"),
            ".jpg": (b"\xff\xd8\xff", "image/jpeg"),
            ".jpeg": (b"\xff\xd8\xff", "image/jpeg"),
        }
        limit = 5 * 1024 * 1024
        for file in form.files:
            data = await file.read(limit + 1)
            if len(data) > limit:
                raise HTTPException(413, "单份材料不能超过 5 MB")
            name = (file.filename or "").replace("\\", "/").split("/")[-1]
            mime = next((kind for ext, (sig, kind) in signatures.items()
                         if name.lower().endswith(ext) and data.startswith(sig)), None)
            if not mime or len(name) > 150 or not name.isprintable():
                raise HTTPException(422, "请上传有效的 PDF、PNG 或 JPG，文件名不超过 150 字")
            materials.append((name, mime, data))

        async with self.session.begin():
            policy = require_record(await self.repository.lock_policy(uid, form.policy_id))
            if claim_id and await self.repository.find_claim(uid, claim_id):
                return {"id": claim_id}
            zone = timezone(timedelta(hours=8))
            incident = form.incident_date
            end = policy["expires_at"]
            if (policy["status"] not in ("active", "expired")
                    or incident > datetime.now(zone).date()
                    or incident < policy["effective_at"].astimezone(zone).date()
                    or (end and incident > end.astimezone(zone).date())):
                raise HTTPException(422, "请检查保单状态和出险日期，出险日须在保障期间内且不晚于今天")

            cid = claim_id or uuid4()
            await self.repository.add_claim(
                uid=uid, cid=cid, number="CLM-" + cid.hex, policy_id=form.policy_id,
                product_id=policy["product_id"], category=policy["category"],
                incident=incident, amount=form.amount, description=form.description.strip(),
            )
            await self.repository.add_materials(cid, materials)
            return {"id": cid}

    async def claims(self, uid: int | None):
        # 仅审核路由校验口令后传入 None，查询跨用户的待审核队列。
        return await self.repository.list_claims(uid)

    async def material(self, uid: int, mid: UUID, *, is_reviewer: bool):
        return require_record(await self.repository.find_material(uid, mid, is_reviewer=is_reviewer))

    async def review(self, cid: UUID, form: ClaimReview):
        async with self.session.begin():
            result = await self.repository.update_review(cid, form.action, form.note, form.reviewer)
            if result is None:
                raise HTTPException(409, "案件已处理或不在审核队列")
            return result
