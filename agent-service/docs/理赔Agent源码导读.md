<!-- Ai修改+2026-12-30 20:13+理赔申请源码阅读顺序 -->
# 从“我要理赔”到人工审核

<!-- Ai修改+2026-12-30 20:17+更新理赔子图与工具的阅读路径 -->
先在 [subagents/claim.py](../app/agents/subagents/claim.py) 看提示词和工具绑定。再到 [tools/claim.py](../app/agents/tools/claim.py) 的 `decision = interrupt(...)` 和 `BusinessService(session).submit(...)` 两行打断点，观察第一次暂停和第二次恢复。

<!-- Ai修改+2026-12-30 20:22+主图源码路径 -->

| 顺序 | 阅读位置 | 重点 |
|---|---|---|
| 1 | [graph/orchestrator.py](../app/agents/graph/orchestrator.py) | route 识别 claim，进入独立理赔子图 |
| 2 | [tools/claim.py](../app/agents/tools/claim.py) 和 [tools/clause.py](../app/agents/tools/clause.py) | query_user_policies 查本人保单，选中保单后用 product_id 调用 query_product_clause 检索条款 |
| 3 | [tools/claim.py](../app/agents/tools/claim.py) | submit_claim 校验保单归属，interrupt 发出 claim_application 卡片，尚未写入案件 |
| 4 | [聊天 Service](../app/modules/agent_chat/service.py) | 通过 SSE 发送 interrupt 和 done，结束第一次请求 |
| 5 | [AdvisorPage.tsx](../../frontend/src/AdvisorPage.tsx) 和 [ClaimForm.tsx](../../frontend/src/ClaimForm.tsx) | 显示材料提示，用户填写日期、金额、经过并选择测试文件 |
| 6 | [api.ts](../../frontend/src/api.ts) 和 [聊天 Router](../app/modules/agent_chat/router.py) | 确认后用 multipart/form-data 发起第二次请求，复用 ClaimCreate 校验 |
| 7 | [聊天 Service](../app/modules/agent_chat/service.py) | 校验用户、会话、中断和保单。Command 传入选择，AgentContext.claim_form 传递本次表单 |
| 8 | [业务 Service](../app/modules/business/service.py) 和 [Repository](../app/modules/business/repository.py) | 工具重新执行，interrupt 返回确认决定，调用 submit 在同一事务写入案件和材料，进入人工审核台 |

## 两种按钮分别发送什么

- 确认提交使用 `POST /api/v1/chat/{thread_id}/claims/{interrupt_id}`，请求头带 `x-user-id`。字段与 [手动申请](手动投保与理赔接口.md) 一致，包括 policy_id、incident_date、amount、description、files。多个文件重复使用 files 字段。
- 取消使用原来的 `POST /api/v1/chat`，decision 包含 type、interrupt_id 和 action=reject，不传文件，不生成案件。

聊天卡片刷新后可恢复。浏览器不会保存未提交的表单和附件。检索和工具选择由模型根据提示词决定，材料提示仅供参考。提交成功代表等待人工审核，不代表审核通过。
