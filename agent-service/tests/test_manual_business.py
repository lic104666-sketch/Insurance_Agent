# Ai修改+2026-12-30 09:24：HTTP 集成测试。每个用例的外层事务只回滚，不提交。
"""在已执行 02-manual-claims.sql 的测试库上运行 python -m unittest discover -s tests -p test_manual_business.py。"""

import unittest
from base64 import b64decode
from datetime import timedelta
from uuid import uuid4

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.infra.database import engine, get_session
from app.modules.business.router import review_key, router


class ManualBusinessTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        # 服务里的 commit 只释放保存点。即使测试提前失败，清理栈仍会回滚、关闭连接。
        self.addAsyncCleanup(engine.dispose)
        self.conn = await engine.connect()
        self.addAsyncCleanup(self.conn.close)
        transaction = await self.conn.begin()
        self.addAsyncCleanup(transaction.rollback)

        async def test_session():
            async with AsyncSession(bind=self.conn, join_transaction_mode="create_savepoint") as session:
                yield session

        app = FastAPI()
        app.include_router(router)
        app.dependency_overrides[get_session] = test_session
        # 显式提供临时 ID，避免自增序列产生空洞，不依赖原有用户或产品。
        self.uid = uuid4().int % (10**14) + 1000000
        self.foreign = {"x-user-id": str(self.uid + 1)}
        self.admin = {**self.foreign, "x-review-key": review_key}
        for uid in (self.uid, self.uid + 1):
            await self.conn.execute(text("""
                INSERT INTO users(id, username, email, password_hash)
                VALUES (:id, :name, :email, 'unused')
            """), {"id": uid, "name": f"fixture-{uid}", "email": f"{uid}@example.invalid"})
        await self.conn.execute(text("""
            INSERT INTO products(id, name, clause_name, category, insurer, min_premium)
            VALUES (:id, '测试险', '测试条款', 'medical', '测试公司', 199.50)
        """), {"id": self.uid})
        self.application = {
            "product_id": self.uid, "holder_name": "测试甲", "insured_name": "测试乙",
            "phone": "13000000000", "request_id": str(uuid4()),
        }
        self.http = AsyncClient(transport=ASGITransport(app=app), base_url="http://test/api/v1/",
                                headers={"x-user-id": str(self.uid)})
        self.addAsyncCleanup(self.http.aclose)

    async def request(self, method, path, expected=200, **kwargs):
        response = await self.http.request(method, path, **kwargs)
        if response.status_code != expected:
            self.fail(f"{method} {path}: expected {expected}, got {response.status_code}: {response.text[:220]}")
        return response.json()

    # Ai修改+2026-12-30 09:47：缺少出险日期的历史案件可以审核，已赔付案件不能重复审核
    async def test_legacy_claims(self):
        pending, paid = uuid4(), uuid4()
        await self.conn.execute(text("""
            INSERT INTO claims(id,user_id,claim_type,status)
            VALUES (:pending,:uid,'medical','reviewing'),(:paid,:uid,'medical','paid')
        """), dict(pending=pending, paid=paid, uid=self.uid))
        queue = await self.request("GET", "review/claims", headers=self.admin)
        ids = {row["id"] for row in queue}
        self.assertIn(str(pending), ids)
        self.assertNotIn(str(paid), ids)
        body = dict(action="approved", note="测试审核", reviewer="测试员")
        await self.request("POST", f"review/claims/{pending}", headers=self.admin, json=body)
        await self.request("POST", f"review/claims/{paid}", 409, headers=self.admin, json=body)

    async def test_plan_purchase(self):
        plan, item = uuid4(), uuid4()
        await self.conn.execute(text("""
            INSERT INTO insurance_plans(id,user_id,plan_name) VALUES (:p,:u,'集成测试')
        """), {"p": plan, "u": self.uid})
        await self.conn.execute(text("""
            INSERT INTO insurance_plan_items(id,plan_id,product_id) VALUES (:i,:p,:product)
        """), {"i": item, "p": plan, "product": self.uid})
        path = f"insurance-plans/{plan}"
        await self.request("GET", path, 404, headers=self.foreign)
        body = dict(self.application, plan_id=str(plan), item_id=str(item))
        await self.request("POST", "orders", 404, headers=self.foreign, json=body)
        order = await self.request("POST", "orders", json=body)
        self.assertEqual((await self.request("GET", path))["status"], "applying")
        await self.request("POST", f"orders/{order['id']}/pay")
        result = await self.request("GET", path)
        self.assertEqual(result["status"], "insured")
        self.assertEqual(result["items"][0]["status"], "insured")

    async def test_direct_purchase_and_claims(self):
        order = await self.request("POST", "orders", json=self.application)
        self.assertEqual(await self.request("POST", "orders", json=self.application), order)
        await self.request("POST", "orders", 409, json=dict(self.application, holder_name="另一位"))
        self.assertEqual((await self.request("GET", "orders"))[0]["status"], "pending_payment")
        pay = f"orders/{order['id']}/pay"
        await self.request("POST", pay, 404, headers=self.foreign)
        policy = await self.request("POST", pay)
        self.assertEqual(await self.request("POST", pay), policy)
        self.assertEqual((await self.request("GET", "orders"))[0]["status"], "completed")
        policies = await self.request("GET", "policies")
        self.assertEqual([p["id"] for p in policies], [policy["id"]])
        self.assertEqual(float(policies[0]["premium_amount"]), 199.5)
        self.assertEqual(await self.request("GET", "policies", headers=self.foreign), [])

        today = await self.conn.scalar(text("SELECT (now() AT TIME ZONE 'Asia/Shanghai')::date"))
        form = {"policy_id": policy["id"], "incident_date": today.isoformat(),
                "amount": "88.50", "description": "测试材料"}
        image = b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=")
        files = {"files": ("材料.png", image, "image/png")}
        await self.request("POST", "claims", 404, headers=self.foreign, data=form, files=files)
        await self.request("POST", "claims", 422, data=form, files={"files": ("bad.png", b"bad")})
        await self.request("POST", "claims", 422, files=files,
                           data=dict(form, incident_date=(today + timedelta(days=1)).isoformat()))
        self.assertEqual(await self.request("GET", "claims"), [])
        await self.request("GET", "review/claims", 403)
        for decision in ("approved", "rejected"):
            cid = (await self.request("POST", "claims", data=form, files=files))["id"]
            queue = await self.request("GET", "review/claims", headers=self.admin)
            claim = next(c for c in queue if c["id"] == cid)
            self.assertEqual(claim["status"], "submitted")
            self.assertEqual(await self.request("GET", "claims", headers=self.foreign), [])
            path = f"materials/{claim['materials'][0]['id']}"
            await self.request("GET", path, 404, headers=self.foreign)
            self.assertEqual((await self.http.get(path)).content, image)
            self.assertEqual((await self.http.get(path, headers=self.admin)).content, image)
            review = f"review/claims/{cid}"
            body = {"action": decision, "note": "已核对材料", "reviewer": "测试员"}
            await self.request("POST", review, 403, json=body)
            await self.request("POST", review, json=body, headers=self.admin)
            await self.request("POST", review, 409, json=body, headers=self.admin)
            result = next(c for c in await self.request("GET", "claims") if c["id"] == cid)
            self.assertEqual(result["status"], decision)
            self.assertEqual(result["review_note"], body["note"])
            self.assertIsNotNone(result["reviewed_at"])
            queue = await self.request("GET", "review/claims", headers=self.admin)
            self.assertNotIn(cid, [c["id"] for c in queue])
