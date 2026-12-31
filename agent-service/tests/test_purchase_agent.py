# Ai修改+2026-12-30 17:10+投保子图与方案中断隔离测试，模拟模型，数据库外层事务回滚
import json
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import InMemorySaver
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker

# Ai修改+2026-12-30 20:17+投保测试分别替换子图模型与工具数据库会话
# Ai修改+2026-12-30 20:21+测试引用图编排包
from app.agents.graph import orchestrator
from app.agents.graph.schemas import RouteResult
from app.agents.subagents import purchase, recommendation
from app.agents.tools import purchase as purchase_tools
from app.agents.tools import recommendation as recommendation_tools
from app.infra.database import engine
from app.modules.agent_chat.service import ChatAgentService


class FakeModel(FakeMessagesListChatModel):
    def bind_tools(self, tools, **kwargs):
        return self


def call(name, **args):
    return AIMessage(content="", tool_calls=[dict(name=name, args=args, id=str(uuid4()), type="tool_call")])


class PurchaseTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.addAsyncCleanup(engine.dispose)
        self.conn = await engine.connect()
        self.addAsyncCleanup(self.conn.close)
        tx = await self.conn.begin()
        self.addAsyncCleanup(tx.rollback)
        sessions = async_sessionmaker(self.conn, expire_on_commit=False, join_transaction_mode="create_savepoint")
        self.uid = uuid4().int % 10**13 + 10000
        self.thread = uuid4()
        await self.conn.execute(text("""
            INSERT INTO users(id, username, email, password_hash)
            VALUES (:uid,:name,:email,'unused')
        """), dict(uid=self.uid, name=f"test-{self.uid}", email=f"{self.uid}@example.invalid"))
        await self.conn.execute(text("""
            INSERT INTO products(id, name, clause_name, category, insurer, min_premium)
            VALUES (:id,'测试产品','测试条款','medical','测试公司',128.50)
        """), dict(id=self.uid))
        self.enterContext(patch.object(purchase_tools, "AsyncSessionFactory", sessions))
        self.enterContext(patch.object(recommendation_tools, "AsyncSessionFactory", sessions))
        self.route = self.enterContext(patch.object(orchestrator.intent_router, "route", new=AsyncMock()))
        self.buy = FakeModel(responses=[])
        self.plan = FakeModel(responses=[])
        with patch.object(purchase, "init_chat_model", return_value=self.buy), \
                patch.object(recommendation, "init_chat_model", return_value=self.plan):
            graph = orchestrator.init_insurance_orchestrator(InMemorySaver())
        self.chat = ChatAgentService(None, graph)
        self.chat.repository = SimpleNamespace(find_owned=AsyncMock(return_value=True))
        self.args = dict(product_id=self.uid, holder_name="测试甲", insured_name="测试乙", phone="13000001234")

    async def send(self, message=None, decision=None):
        frames = [frame async for frame in self.chat.chat_agent(self.uid, message, self.thread, decision)]
        card = (await self.chat.get_messages(str(self.thread))).interrupt
        if card:
            event = next(f for f in frames if f.startswith("event: interrupt"))
            self.assertEqual(json.loads(event.split("data: ", 1)[1]), card)
        return card, "".join(frames)

    async def counts(self):
        row = await self.conn.execute(text("""
            SELECT (SELECT count(*) FROM orders WHERE user_id=:uid),
                   (SELECT count(*) FROM policies WHERE user_id=:uid)
        """), dict(uid=self.uid))
        return tuple(row.one())

    async def test_separate_interrupts(self):
        self.route.return_value = RouteResult(intent="recommendation_plan", reason="测试")
        self.plan.responses = [
            call("save_insurance_plan", plan_name="测试方案", items=[dict(product_id=self.uid, product_name="测试产品")]),
            AIMessage(content="方案已保存"),
        ]
        card, _ = await self.send("保存方案")
        self.assertEqual(card["type"], "save_plan")
        save = dict(type="save_plan", action="approve", interrupt_id=card["interrupt_id"])
        await self.send(decision=save)
        self.assertEqual(await self.counts(), (0, 0))
        async with purchase_tools.AsyncSessionFactory() as session:
            options = await purchase_tools.BusinessService(session).purchase_options(self.uid)
            item = next(p for p in options["products"] if p["product_id"] == self.uid)
        self.route.return_value = RouteResult(intent="purchase", reason="测试")
        self.buy.responses = [
            call("query_purchase_options"),
            call("purchase_insurance", **self.args, plan_id=str(item["plan_id"]), item_id=str(item["item_id"])),
            AIMessage(content="模拟出单完成"),
        ]
        card, _ = await self.send("买刚才方案里的产品")
        self.assertEqual(card["type"], "purchase")
        self.assertEqual(card["order"]["total_premium"], 128.5)
        self.assertEqual(card["order"]["phone_tail"], "1234")
        self.assertEqual(await self.counts(), (1, 0))
        approve = dict(type="purchase", action="approve", interrupt_id=card["interrupt_id"], order_id=card["order"]["id"])
        for invalid in (save, dict(approve, order_id=str(uuid4())), dict(approve, type="save_plan")):
            self.assertEqual((await self.send(decision=invalid))[0], card)
        self.assertEqual(await self.counts(), (1, 0))
        result, stream = await self.send(decision=approve)
        self.assertIsNone(result)
        self.assertIn("模拟出单完成", stream)
        await self.send(decision=approve)
        self.assertEqual(await self.counts(), (1, 1))
        self.assertEqual(await self.conn.scalar(text("SELECT status FROM insurance_plans WHERE user_id=:u"),
                                                dict(u=self.uid)), "insured")

    async def test_reject_then_resume_existing_order(self):
        self.route.return_value = RouteResult(intent="purchase", reason="测试")
        self.buy.responses = [call("purchase_insurance", **self.args), AIMessage(content="已取消支付")]
        card, _ = await self.send("直接投保")
        oid = card["order"]["id"]
        reject = dict(type="purchase", action="reject", interrupt_id=card["interrupt_id"], order_id=oid)
        await self.send(decision=reject)
        self.assertEqual(await self.counts(), (1, 0))
        self.buy.responses = [call("purchase_insurance", order_id=oid), AIMessage(content="已支付")]
        new, _ = await self.send("继续付款")
        self.assertNotEqual(new["interrupt_id"], card["interrupt_id"])
        await self.send(decision=dict(reject, action="approve"))
        self.assertEqual(await self.counts(), (1, 0))
        await self.send(decision=dict(reject, action="approve", interrupt_id=new["interrupt_id"]))
        self.assertEqual(await self.counts(), (1, 1))
