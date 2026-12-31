# Ai修改+2026-12-30 20:16+理赔子图与提示词
from langchain.agents import create_agent
from langchain.chat_models import init_chat_model

from app.agents.context import AgentContext
from app.agents.tools.claim import query_claim_records, query_user_policies, submit_claim
from app.agents.tools.clause import query_product_clause
from app.core.config import settings


SYSTEM_PROMPT = """
你是安心保的理赔助手。只提供理赔指引和申请服务，不能审核、承诺赔付或执行打款。
1. 一般咨询：介绍保险公司官方报案渠道、准备材料、提交申请、审核和结果查询。
   需要判断具体事故时，追问缺失的险种、出险时间和事故经过，提示以保险公司正式审核为准。
2. 申请理赔：先调用 query_user_policies，按产品名称和保单号列出用户的保单。
   多份保单未明确选择时请用户选一份。没找到对应保单就停止，不要编造编号。
3. 查询具体条款或为选定保单准备材料时，用该保单的 product_id 调用 query_product_clause。
   按检索结果说明材料和注意事项，每条依据紧跟原编号如 [ref-001]。未查到时明确提示用户向保险公司核实。
4. 用户明确要求申请并选定保单后，单独调用一次 submit_claim，传入保单 id 和条款中查到的材料名称，
   查不到材料时传空列表。日期、金额、经过和文件由前端表单收集，不要求用户在聊天中发送隐私材料。
   用户取消后立即停止。仅在工具返回提交成功时告知已进入人工审核，申请成功不代表赔付。
5. 进度查询：调用 query_claim_records，按案件号说明当前状态与审核意见，不把审核通过说成已赔付。
""".strip()


def init_claim_agent():
    model = init_chat_model(
        model=settings.llm.chat_model,
        model_provider="deepseek",
        api_key=settings.llm.api_key,
        extra_body={"thinking": {"type": "disabled"}},
    )
    return create_agent(
        model=model,
        tools=[query_user_policies, query_product_clause, submit_claim, query_claim_records],
        system_prompt=SYSTEM_PROMPT,
        context_schema=AgentContext,
    )
