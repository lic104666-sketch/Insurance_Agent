
import json
import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from uuid import UUID

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, ToolMessage
from langgraph.graph.state import CompiledStateGraph
from langgraph.stream import CustomTransformer
from sqlalchemy.ext.asyncio import AsyncSession
from langgraph.types import Command
from app.modules.chat_thread.exceptions import ChatThreadNotFoundError
from app.modules.chat_thread.repository import ChatThreadRepository
from app.modules.agent_chat.schemas import ChatMessageResponse, ChatHistoryResponse
from app.agents.context import AgentContext
from app.modules.business.schemas import ClaimCreate  # Ai修改+2026-12-30 19:07+复用理赔表单校验


def sse_event(event: str, data: str | dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


# Ai修改+2026-12-30 17:07+方案和支付卡片携带各自的中断 ID，兼容旧方案检查点
def interrupt_payload(pending) -> dict:
    return {"type": "save_plan", **pending.value, "interrupt_id": pending.id}


REFERENCE = re.compile(r"\[(ref-[0-9]+)\]") #正则表达式


def messages_with_sources(
    messages: Iterable[BaseMessage],
) -> Iterator[tuple[HumanMessage | AIMessage, dict[str, dict]]]:
    """只在同一会话内复用最近一轮检索结果。新检索（包括失败）替换旧来源。"""
    sources = {}
    searched_this_turn = False
    for message in messages:
        if isinstance(message, HumanMessage):
            searched_this_turn = False
            yield message, {}
        elif isinstance(message, ToolMessage) and message.name == "query_product_clause":
            if not searched_this_turn:
                sources = {}
                searched_this_turn = True
            try:
                result = json.loads(message.text) #反序列化。json.loads() 用于将 JSON 字符串转换为 Python 对象v
            except json.JSONDecodeError:
                # 旧版工具和未命中时返回纯文本。
                continue
            if isinstance(result, dict):
                sources.update({
                    key: item for key, item in result.items()
                    if isinstance(item, dict) and item.get("content")
                })  #这一部分对应工具层query_product_clause的sources格式
        elif isinstance(message, AIMessage) and message.text:
            cited = {
                key: sources[key] for key in REFERENCE.findall(message.text)
                if key in sources
            }
            # 模型漏标编号时，仍提供本轮命中的原文供用户核对。
            if searched_this_turn and not message.tool_calls and not cited:
                cited = sources.copy()
            yield message, cited



@dataclass
class ChatAgentService():
    session: AsyncSession
    agent:CompiledStateGraph
    repository: ChatThreadRepository = field(init=False)

    def __post_init__(self):
        self.repository = ChatThreadRepository(self.session)

    #ai聊天
    # Ai修改：同一个会话既能发送消息，也能恢复中断。
    # Ai修改+2026-12-30 19:07+聊天理赔请求单独传递附件
    async def chat_agent(
        self, user_id: int, message: str | None, thread_id: UUID,
        decision: dict | None = None, *, claim_form: ClaimCreate | None = None,
    ):

        # 1.校验会话是否属于当前用户
        thread = await self.repository.find_owned(
           thread_id,
            user_id,
        )
        if thread is None:
            raise ChatThreadNotFoundError

        #2.ai对话
        #会话ID分类

        config = {"configurable": {"thread_id": str(thread_id)}}

        #流式输出
        context = AgentContext(user_id=user_id, claim_form=claim_form)
        # Ai修改+2026-12-30 17:07+只恢复当前会话的对应卡片，防止过期按钮或方案确认误触发支付
        snapshot = await self.agent.aget_state(config)
        pending = snapshot.interrupts
        if pending:
            card = interrupt_payload(pending[0])
            choice = decision or {}
            matches = (
                choice.get("action") in ("approve", "reject")
                and choice.get("type", "save_plan") == card["type"]
                and choice.get("interrupt_id") == card["interrupt_id"]
                and (card["type"] != "purchase" or choice.get("order_id") == card["order"]["id"])
            )
            # Ai修改+2026-12-30 19:07+提交前核对卡片、表单与保单，取消时不要求上传文件
            if card["type"] == "claim_application" and choice.get("action") == "approve":
                matches = matches and claim_form is not None and str(claim_form.policy_id) == card["policy"]["id"]
            if not matches:
                yield sse_event("message", "请核对当前待确认的内容，重新选择。")
                yield sse_event("interrupt", card)
                yield sse_event("done", "[DONE]")
                return
            graph_input = Command(resume={card["interrupt_id"]: choice})
        elif decision is not None or not message:
            yield sse_event("message", "当前没有待确认的操作。")
            yield sse_event("done", "[DONE]")
            return
        else:
            graph_input = {"messages": [HumanMessage(content=message)]}

        stream = await self.agent.astream_events(
            graph_input,
            version="v3",
            transformers=[CustomTransformer],
            config=config,
            context=context,
        )

        text_parts = []
        sent_sources = set()

        # v3 的 stream.messages 只包含主图消息，原始事件流同时包含子图事件。
        async for event in stream:
            params = event["params"]
            namespace = params["namespace"]
            # Ai修改+2026-12-30 17:07+允许投保支付子图的流式回复
            # Ai修改+2026-12-30 19:07+接收理赔回复和条款来源事件
            if namespace and namespace[0].split(":", 1)[0] not in ("recommendation_plan", "chitchat", "purchase", "claim"):
                continue

            if event["method"] == "custom":
                data = params["data"]
                if isinstance(data, dict) and data.get("type") == "additional_info":
                    sent_sources.update(data["data"])
                    yield sse_event("additional_info", data["data"])
            elif event["method"] == "messages":
                payload, metadata = params["data"]
                if metadata.get("langgraph_node") == "route":
                    continue
                if isinstance(payload, AIMessage):
                    text = payload.text
                elif isinstance(payload, dict) and payload.get("event") == "content-block-delta":
                    delta = payload["delta"]
                    if delta["type"] != "text-delta":
                        continue
                    text = delta["text"]
                else:
                    continue
                if text:
                    text_parts.append(text)
                    yield sse_event("message", text)




        # Ai修改：把暂停时的方案发给前端，结束本次请求，等待点击按钮。
        interrupts = await stream.interrupts()
        if interrupts:
            yield sse_event("interrupt", interrupt_payload(interrupts[0]))  # Ai修改+2026-12-30 17:07+推送独立确认卡片
            yield sse_event("done", "[DONE]")
            return

        # 节点可能只把最终回复写入状态，或只流出了调用工具前的提示语。
        output = await stream.output()
        #这段是兜底补发文本：流式过程中可能有些最终回复没推出去，这里从最终状态里把最后一轮 AI 的完整文本还原出来，和已经推给前端的文本比对，把漏掉的尾部补发。
        messages = (output or {}).get("messages", [])
        sent_text = "".join(text_parts)
        if messages and isinstance(messages[-1], AIMessage) and messages[-1].text:
            turn = []
            for msg in reversed(messages):
                if isinstance(msg, HumanMessage):
                    break     #break（最后信息是用户提出的。到用户提问边界，停止）
                if isinstance(msg, AIMessage):
                    turn.append(msg.text)
            turn_text = "".join(reversed(turn))
            if turn_text.startswith(sent_text) and len(turn_text) > len(sent_text):
                yield sse_event("message", turn_text[len(sent_text):])
                sent_text = turn_text

        #这段是兜底补发溯源
        # 追问可能直接引用上次的条款，没有新的 custom 事件。
        missing = set(REFERENCE.findall(sent_text)) - sent_sources
        if missing or len(sent_sources) < context.source_count:
            cited = {}
            for msg, refs in messages_with_sources(messages):
                if isinstance(msg, HumanMessage):
                    cited = {}
                else:
                    cited.update(refs)

            extra = {key: value for key, value in cited.items() if key not in sent_sources} #去重处理。
            if extra:
                yield sse_event("additional_info", extra)
        yield sse_event("done", "[DONE]")



    #呈现所以历史消息
    async def get_messages(self,thread_id:str):
        # 会话ID分类
        config = {"configurable": {"thread_id": str(thread_id)}}
        snapshot = await self.agent.aget_state(config)
        messages = snapshot.values.get("messages", [])
        history: list[ChatMessageResponse] = []
        for message, cited in messages_with_sources(messages):
            history.append(ChatMessageResponse(
                role="user" if isinstance(message, HumanMessage) else "assistant",
                content=message.text,
                additional_info=cited or None,
            ))

        return ChatHistoryResponse(
            thread_id=thread_id,
            messages=history,
            interrupt=interrupt_payload(snapshot.interrupts[0]) if snapshot.interrupts else None,  # Ai修改+2026-12-30 17:07+恢复待确认卡片
        )



























