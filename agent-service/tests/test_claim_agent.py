# Ai修改+2026-12-30 19:11+理赔对话测试：模拟模型与检索，真实表单和数据库，结束回滚
import sys
import unittest
from datetime import date
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import InMemorySaver
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker

# Ai修改+2026-12-30 20:17+理赔测试分别导入子图和工具
# Ai修改+2026-12-30 20:21+测试引用图编排包
from app.agents.graph import orchestrator
from app.agents.graph.schemas import RouteResult
from app.agents.subagents import claim
from app.agents.tools import claim as claim_tools
from app.infra.database import engine
from app.modules.agent_chat.router import router, get_service
from app.modules.agent_chat.service import ChatAgentService
from app.modules.business.service import BusinessService
from test_purchase_agent import FakeModel, call


class ClaimTest(unittest.IsolatedAsyncioTestCase):
    async def test_claim_chat(self):
        self.addAsyncCleanup(engine.dispose)
        conn = await engine.connect()
        self.addAsyncCleanup(conn.close)
        tx = await conn.begin()
        self.addAsyncCleanup(tx.rollback)
        sessions = async_sessionmaker(conn, expire_on_commit=False, join_transaction_mode="create_savepoint")
        self.enterContext(patch.object(claim_tools, "AsyncSessionFactory", sessions))

        uid = uuid4().int % 10**13 + 10000
        pid = uuid4()
        tid = str(uuid4())
        await conn.execute(text("""
            INSERT INTO users(id,username,email,password_hash) VALUES (:u,:name,:email,'unused')
        """), dict(u=uid, name=f"test-{uid}", email=f"{uid}@example.invalid"))
        await conn.execute(text("""
            INSERT INTO products(id,name,clause_name,category,insurer,min_premium)
            VALUES (:id,'测试产品','测试条款','medical','演示',100)
        """), dict(id=uid))
        await conn.execute(text("""
            INSERT INTO policies(id,user_id,product_id,policy_number,effective_at)
            VALUES (:id,:u,:u,:num,now()-interval '1 day')
        """), dict(id=pid, u=uid, num="TEST-"+pid.hex))

        chunk = SimpleNamespace(product_id=uid, clause_name="测试条款", section_path="材料", content="模拟发票")
        rag = SimpleNamespace(retriever=SimpleNamespace(retrieve=AsyncMock(return_value=[chunk])))
        self.enterContext(patch.dict(sys.modules, {"app.rag": rag}))
        self.enterContext(patch.object(orchestrator.intent_router, "route",
                                       AsyncMock(return_value=RouteResult(intent="claim", reason="测试"))))
        def application():
            return call("submit_claim", policy_id=str(pid), required_materials=["模拟发票"])

        model = FakeModel(responses=[
            call("query_user_policies"),
            call("query_product_clause", query="材料", product_id=uid),
            application(), AIMessage(content="已取消"),
            application(), AIMessage(content="等待人工审核"),
            call("query_claim_records"), AIMessage(content="已查询进度"),
        ])
        with patch.object(claim, "init_chat_model", return_value=model):
            graph = orchestrator.init_insurance_orchestrator(InMemorySaver())
        chat = ChatAgentService(None, graph)
        chat.repository = SimpleNamespace(find_owned=AsyncMock(return_value=True))
        app = FastAPI()
        app.include_router(router)
        app.dependency_overrides[get_service] = lambda: chat
        http = AsyncClient(transport=ASGITransport(app=app), base_url="http://test/api/v1/",
                           headers={"x-user-id": str(uid)})
        self.addAsyncCleanup(http.aclose)

        async def open_card():
            resp = await http.post("chat", json={"thread_id": tid, "message": "申请理赔"})
            self.assertIn("event: interrupt", resp.text)
            card = (await chat.get_messages(tid)).interrupt
            self.assertEqual(card["type"], "claim_application")
            self.assertEqual(card["policy"]["id"], str(pid))
            return card["interrupt_id"]

        first = await open_card()
        rag.retriever.retrieve.assert_awaited_once_with("材料", 5, uid)
        cancel = {"type": "claim_application", "action": "reject", "interrupt_id": first}
        await http.post("chat", json={"thread_id": tid, "decision": cancel})
        self.assertEqual(await conn.scalar(text("SELECT count(*) FROM claims WHERE user_id=:u"), dict(u=uid)), 0)

        path = f"chat/{tid}/claims/{await open_card()}"
        form = dict(policy_id=str(pid), incident_date=date.today().isoformat(), amount="95.50", description="模拟申请")
        files = {"files": ("demo.pdf", b"%PDF-1.7 test material", "application/pdf")}
        wrong = await http.post(path, data=dict(form, policy_id=str(uuid4())), files=files)
        self.assertIn("event: interrupt", wrong.text)
        submitted = await http.post(path, data=form, files=files)
        self.assertIn("等待人工审核", submitted.text)
        await http.post(path, data=form, files=files)
        async with sessions() as session:
            svc = BusinessService(session)
            records = await svc.claims(uid)
            self.assertEqual(len(records), 1)
            self.assertEqual(records[0]["status"], "submitted")
            self.assertIn(records[0]["id"], [r["id"] for r in await svc.claims(None)])
            data = await svc.material(uid, records[0]["materials"][0]["id"], is_reviewer=False)
            self.assertEqual(data["content"], files["files"][1])
        status = await http.post("chat", json={"thread_id": tid, "message": "查询进度"})
        self.assertIn("已查询进度", status.text)
        self.assertNotIn("test material", str((await chat.get_messages(tid)).messages))
