# Ai修改+2026-12-30 15:01：手动投保和理赔的数据访问，所有方法共用 Service 传入的会话。
import json
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

Row = dict[str, Any]


@dataclass
class BusinessRepository:
    session: AsyncSession

    async def _one(self, sql: str, **params) -> Row | None:
        result = await self.session.execute(text(sql), params)
        row = result.mappings().one_or_none()
        return dict(row) if row is not None else None

    async def _all(self, sql: str, **params) -> list[Row]:
        result = await self.session.execute(text(sql), params)
        return [dict(row) for row in result.mappings()]

    # 保险方案
    async def find_plan(self, uid: int, plan_id: UUID) -> Row | None:
        return await self._one("""
            SELECT id, plan_name, status FROM insurance_plans
            WHERE user_id=:uid AND id=:plan_id
        """, uid=uid, plan_id=plan_id)

    async def list_plan_items(self, plan_id: UUID) -> list[Row]:
        return await self._all("""
            SELECT id, plan_id, product_id, status FROM insurance_plan_items
            WHERE plan_id=:plan_id
        """, plan_id=plan_id)

    async def lock_uninsured_item(self, uid: int, plan_id: UUID, item_id: UUID, product_id: int):
        return await self._one("""
            SELECT i.id FROM insurance_plan_items i
            JOIN insurance_plans p ON p.id=i.plan_id
            WHERE p.user_id=:uid AND i.id=:item_id AND i.plan_id=:plan_id
              AND i.product_id=:product_id AND i.status='uninsured'
            FOR UPDATE
        """, uid=uid, item_id=item_id, plan_id=plan_id, product_id=product_id)

    async def set_plan_status(self, plan_id: UUID, status: str):
        await self.session.execute(text("""
            UPDATE insurance_plans SET status=:status, updated_at=now() WHERE id=:id
        """), {"id": plan_id, "status": status})

    async def lock_plan(self, uid: int, plan_id: UUID):
        return await self._one("""
            SELECT id FROM insurance_plans WHERE id=:id AND user_id=:uid FOR UPDATE
        """, id=plan_id, uid=uid)

    async def mark_item_insured(self, plan_id: UUID, item_id: UUID, product_id: int):
        return await self._one("""
            UPDATE insurance_plan_items SET status='insured', updated_at=now()
            WHERE id=:item_id AND plan_id=:plan_id AND product_id=:product_id
              AND status='uninsured' RETURNING id
        """, item_id=item_id, plan_id=plan_id, product_id=product_id)

    async def has_uninsured_items(self, plan_id: UUID) -> bool:
        return await self.session.scalar(text("""
            SELECT EXISTS (SELECT 1 FROM insurance_plan_items
                           WHERE plan_id=:id AND status='uninsured')
        """), {"id": plan_id})

    # 订单
    # Ai修改+2026-12-30 16:58+仅返回本人可投保的方案项，并保留可直接购买的产品
    async def purchase_options(self, uid: int) -> list[Row]:
        return await self._all("""
            SELECT t.id AS product_id, t.name, t.category, t.min_premium,
                   s.plan_id, s.item_id, s.plan_name
            FROM products t LEFT JOIN (
                SELECT i.product_id, i.id AS item_id, i.plan_id, p.plan_name, p.created_at
                FROM insurance_plan_items i JOIN insurance_plans p ON p.id=i.plan_id
                WHERE p.user_id=:uid AND i.status='uninsured'
            ) s ON s.product_id=t.id
            WHERE t.status='active' AND t.min_premium>0
            ORDER BY s.created_at DESC NULLS LAST, t.id
        """, uid=uid)

    async def find_checkout(self, uid: int, oid: UUID) -> Row | None:
        return await self._one("""
            SELECT id, order_number, status, total_premium, items->0->>'name' AS product_name,
                   items->0->>'holder_name' AS holder_name, items->0->>'insured_name' AS insured_name,
                   right(items->0->>'phone',4) AS phone_tail
            FROM orders WHERE user_id=:uid AND id=:oid AND order_number LIKE 'SIM-%'
        """, uid=uid, oid=oid)

    async def list_orders(self, uid: int) -> list[Row]:
        return await self._all("""
            SELECT id, order_number, status, total_premium, created_at, items->0->>'name' AS product_name
            FROM orders WHERE user_id=:uid AND order_number LIKE 'SIM-%' ORDER BY created_at DESC
        """, uid=uid)

    async def lock_active_user(self, uid: int):
        return await self._one("SELECT id FROM users WHERE id=:uid AND status='active' FOR UPDATE", uid=uid)

    async def find_order_by_key(self, uid: int, key: str) -> Row | None:
        return await self._one("""
            SELECT id, items FROM orders WHERE idempotency_key=:key AND user_id=:uid
        """, key=key, uid=uid)

    async def find_active_product(self, product_id: int) -> Row | None:
        return await self._one("""
            SELECT name, min_premium FROM products WHERE id=:id AND status='active'
        """, id=product_id)

    async def add_order(self, uid: int, oid: UUID, number: str, key: str, item: Row, price: Decimal):
        await self.session.execute(text("""
            INSERT INTO orders(id, user_id, order_number, idempotency_key, items, total_premium)
            VALUES (:id, :uid, :number, :key, CAST(:items AS jsonb), :price)
        """), dict(id=oid, uid=uid, number=number, key=key, items=json.dumps([item]), price=price))

    async def lock_order(self, uid: int, oid: UUID) -> Row | None:
        return await self._one("""
            SELECT order_number, status, items, total_premium FROM orders
            WHERE id=:id AND user_id=:uid AND order_number LIKE 'SIM-%' FOR UPDATE
        """, id=oid, uid=uid)

    async def complete_order(self, oid: UUID):
        await self.session.execute(text("""
            UPDATE orders SET status='completed', updated_at=now() WHERE id=:id
        """), {"id": oid})

    # 保单
    async def find_policy_by_order(self, uid: int, number: str) -> Row | None:
        return await self._one("""
            SELECT id FROM policies WHERE application_no=:number AND user_id=:uid
        """, number=number, uid=uid)

    async def add_policy(self, uid: int, pid: UUID, number: str, order_number: str, item: Row, premium: Decimal):
        await self.session.execute(text("""
            INSERT INTO policies(id, user_id, product_id, policy_number, application_no, holder_name,
                                 insured_name, insured_phone, premium_amount, effective_at, expires_at,
                                 paid_at, issued_at)
            VALUES (:id, :uid, :product, :number, :order_number, :holder, :insured, :phone, :premium,
                    now(), now()+interval '1 year', now(), now())
        """), dict(id=pid, uid=uid, product=item["product_id"], number=number, order_number=order_number,
                   holder=item["holder_name"], insured=item["insured_name"], phone=item["phone"], premium=premium))

    # Ai修改+2026-12-30 19:07+提供理赔条款检索所需的产品 ID
    async def list_policies(self, uid: int) -> list[Row]:
        return await self._all("""
            SELECT p.id, p.product_id, p.policy_number, p.application_no, p.holder_name, p.insured_name, p.premium_amount,
                   p.effective_at, p.expires_at, p.status, t.name AS product_name, t.insurer, t.category
            FROM policies p JOIN products t ON t.id=p.product_id
            WHERE p.user_id=:uid ORDER BY p.created_at DESC
        """, uid=uid)

    async def lock_policy(self, uid: int, policy_id: UUID) -> Row | None:
        return await self._one("""
            SELECT p.product_id, p.status, p.effective_at, p.expires_at, t.category
            FROM policies p JOIN products t ON t.id=p.product_id
            WHERE p.id=:id AND p.user_id=:uid FOR UPDATE OF p
        """, id=policy_id, uid=uid)

    # 理赔和材料
    # Ai修改+2026-12-30 19:06+校验理赔中断是否已经提交
    async def find_claim(self, uid: int, cid: UUID):
        return await self._one("SELECT id FROM claims WHERE user_id=:uid AND id=:cid", uid=uid, cid=cid)

    async def add_claim(self, uid: int, cid: UUID, number: str, policy_id: UUID, product_id: int,
                        category: str, incident: date, amount: Decimal, description: str):
        await self.session.execute(text("""
            INSERT INTO claims(id, claim_number, user_id, policy_id, product_id, claim_type,
                               incident_date, amount, description)
            VALUES (:id, :number, :uid, :policy_id, :product_id, :category, :incident, :amount, :description)
        """), dict(id=cid, number=number, uid=uid, policy_id=policy_id, product_id=product_id,
                   category=category, incident=incident, amount=amount, description=description))

    async def add_materials(self, cid: UUID, materials: list[tuple[str, str, bytes]]):
        await self.session.execute(text("""
            INSERT INTO claim_materials(id, claim_id, file_name, media_type, content)
            VALUES (:id, :cid, :name, :mime, :data)
        """), [dict(id=uuid4(), cid=cid, name=name, mime=mime, data=data) for name, mime, data in materials])

    async def list_claims(self, uid: int | None) -> list[Row]:
        # 审核队列和个人理赔记录使用相同字段，仅筛选条件不同。
        where = "c.user_id=:uid" if uid is not None else "c.status IN ('submitted','reviewing')"
        return await self._all("""
            SELECT c.id, c.claim_number, c.amount, c.description, c.status, c.incident_date,
                   c.submitted_at, c.review_note, c.reviewed_at, c.reviewer, p.policy_number,
                   p.insured_name, t.name AS product_name,
                   (SELECT coalesce(json_agg(json_build_object('id',m.id,'name',m.file_name)), '[]'::json)
                    FROM claim_materials m WHERE m.claim_id=c.id) AS materials
            FROM claims c LEFT JOIN policies p ON p.id=c.policy_id LEFT JOIN products t ON t.id=c.product_id
            WHERE """ + where + " ORDER BY c.submitted_at DESC", **({"uid": uid} if uid is not None else {}))

    async def find_material(self, uid: int, mid: UUID, *, is_reviewer: bool) -> Row | None:
        return await self._one("""
            SELECT m.file_name, m.media_type, m.content
            FROM claim_materials m JOIN claims c ON c.id=m.claim_id
            WHERE m.id=:id AND (c.user_id=:uid OR :admin)
        """, id=mid, uid=uid, admin=is_reviewer)

    async def update_review(self, cid: UUID, action: str, note: str, reviewer: str) -> Row | None:
        return await self._one("""
            UPDATE claims SET status=:action, review_note=:note, reviewer=:reviewer,
                              reviewed_at=now(), updated_at=now()
            WHERE id=:id AND status IN ('submitted','reviewing') RETURNING id
        """, id=cid, action=action, note=note, reviewer=reviewer)
