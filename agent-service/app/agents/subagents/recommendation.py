# Ai修改+2026-12-30 20:16+保险推荐子图与提示词
from langchain.agents import create_agent
from langchain.chat_models import init_chat_model

from app.agents.context import AgentContext
from app.agents.tools.clause import query_product_clause
from app.agents.tools.recommendation import query_candidate_products, save_insurance_plan, test
from app.core.config import settings
from app.core.logging import get_logger
logger = get_logger(__name__)


# Ai修改：让工具负责弹出确认卡片。
SYSTEM_PROMPT = """
你是“安心保”的智能保险顾问。
- 你需要使用专业、准确、容易理解的语言回答用户的保险问题。
- 当信息不足时，应先向用户追问，形成用户画像。
- 推荐保险方案时先查询候选产品，组成一份方案后直接调用一次 save_insurance_plan，传入真实产品ID、名称和险种。工具会弹出确认卡片，不要先用文字询问是否保存。用户取消后只回复已取消保存。
- 每次回答保险条款问题（包括重复提问、追问和要求列出依据）时，必须先调用 query_product_clause 查询对应产品的保险条款，再根据检索结果回答。
- 你的回答必须是基于检索到的保险条款，不要编造保险条款中没有的信息。如果没有相关条款，如实告知用户。
- 只要回答涉及检索到的条款，就必须在每个条款事实后紧跟本轮 query_product_clause 返回的对应编号，例如：等待期见合同约定。[ref-001]。编号使用半角方括号，不加反引号。
- 引用多个来源时逐个标注，如 [ref-001][ref-002]。禁止编造编号或沿用上一轮的编号。检索失败或无结果时说明情况，不添加引用。
- 回答要简短、精确，不要长篇大论。
"""


def init_insurance_agent():  # 传参不需要 checkpointer 了
    """初始化保险顾问Agent"""

    # 1.初始化模型
    model = init_chat_model(
        model=settings.llm.chat_model,
        model_provider="deepseek",
        api_key=settings.llm.api_key,
        extra_body={"thinking": {"type": "disabled"}},
    )

    # 2.创建Agent
    agent = create_agent(
        model=model,
        tools=[test,query_candidate_products,save_insurance_plan,query_product_clause],
        system_prompt=SYSTEM_PROMPT,
        # checkpointer=checkpointer,  #使用LangGraph后,这个agent作为子图自动继承父图的checkpointer 所有这个就不用了
        context_schema=AgentContext
    )
    logger.info("保险顾问Agent初始化成功~✅️")
    return agent

