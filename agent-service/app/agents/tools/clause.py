# Ai修改+2026-12-30 20:16+推荐与理赔共用的条款检索及引用来源
import json

from langchain.tools import ToolRuntime, tool
from langgraph.config import get_stream_writer

from app.agents.context import AgentContext
from app.core.logging import get_logger

logger = get_logger(__name__)


@tool
async def query_product_clause(
        query: str,
        product_id: int,
        runtime: ToolRuntime[AgentContext],
) -> str:
    """查询指定保险产品的条款内容。

    Args:
        query: 需要从保险条款中查询的问题。
        product_id: 保险产品ID。
    """
    try:
        from app.rag import retriever

        chunks = await retriever.retrieve(query, 5, product_id)
    except Exception:
        logger.exception("保险条款检索失败")
        return "保险条款检索服务暂时异常，请稍后重试。"

    if not chunks:
        return "没有查询到相关保险条款。"

    sources = {}
    for chunk in chunks:
        runtime.context.source_count += 1
        source_id = f"ref-{runtime.context.source_count:03d}"
        sources[source_id] = {
            "product_id": chunk.product_id,
            "clause_name": chunk.clause_name,
            "section_path": chunk.section_path,
            "content": chunk.content,
        }

    writer = get_stream_writer()
    writer({"type": "additional_info", "data": sources})
    return json.dumps(sources, ensure_ascii=False)
