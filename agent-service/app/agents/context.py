from dataclasses import dataclass
from app.modules.business.schemas import ClaimCreate  # Ai修改+2026-12-30 19:06+理赔表单类型


@dataclass
class AgentContext:
    user_id: int
    # 每轮对话独立编号，同一轮查询多个产品时共享序号。
    source_count: int = 0
    # Ai修改+2026-12-30 19:06+只在本次请求内传递理赔表单，文件不进入聊天消息和检查点
    claim_form: ClaimCreate | None = None
