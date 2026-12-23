# 01.4.5.3.1 · Task Intent Schema & Goal Representation

一个 Turn 有一个用户目标，可能需要多份证据。以 R07 为例，用户希望比较自己目前对限制言论的立场与 Mill 的立场，并引用原著。即使成功返回一段用户观点摘要，比较任务仍可能缺少原著依据。

## 目标由哪些信息组成

[State](../src/symposion/agent/state.py) 中的 question 保留用户原话，task_intent 描述本轮任务的结构。两者一起表示目标，不需要再让模型另写一份目标摘要。当前步骤手动提供意图，尚未接入分类模型。

```python
from symposion.agent.intent import TaskIntent

intent = TaskIntent.from_dict({
    "task_type": "compare",
    "evidence_scope": "hybrid",
    "dialogue_source": "older",
    "needs_clarification": False,
})
```

| 字段 | 描述 |
| --- | --- |
| task_type | remember 记录新观点，recall 回顾既有对话，explain 解释，compare 比较，discuss 讨论 |
| evidence_scope | dialogue 对话，corpus 原著，hybrid 两者都需要 |
| dialogue_source | none 无需对话，current 当前输入，recent 当前可见的历史，older 还需要窗口外的旧记忆 |
| needs_clarification | 是否仍需向用户澄清。当前只标记，不会自动追问 |

dialogue_source 表示为完成任务最远需要访问哪一部分对话。比如用户在当前问题中完整陈述自己的观点并要求与 Mill 比较，可选 hybrid + current。R07 的窗口中只有 T9 的教育观点，个人立场在 T8，故需 hybrid + older。窗口扩大后同一句话可能只需 recent。

[TaskIntent.schema()](../src/symposion/agent/intent.py) 提供 JSON Schema。from_dict 额外校验字段组合，例如 corpus 只能配 none，recall 需要 recent 或 older。TaskIntent 是不可变对象，工具不能声明写入该字段。

## 与 RecallMemory 的区别

TaskIntent 在本轮各步保持一致。RecallMemory 则在实际选择检索时才产生，携带 query、subject、temporal_intent 等参数。例如 R07 的 compare 没有规定具体查询词，也不保证模型正确使用 latest。现有 RecallMemory.evidence_scope 仍供隐式路由使用，当前没有用任务意图覆盖它。

## 离线观察三个结局

在项目根目录执行以下命令，使用固定动作、示例摘录和内置语料，无需 API 或 E5。

```sh
PYTHONPATH=src .venv/bin/python -S examples/task_intent.py
```

| 结局 | pending 待满足条件 | evidence_gaps 证据缺口 |
| --- | --- | --- |
| 提前返回对话回答 | recall_memory、read_corpus、valid_citations | 空 |
| 召回为空，已阅读和引用 | 空 | no_recalled_evidence |
| 召回有结果，已阅读和引用 | 空 | 空 |

整个过程在 [Runtime](../src/symposion/agent/runtime.py) 保留同一份意图。[build_request](../src/symposion/agent/turn_request.py) 在每次请求中附上当前检查结果。Session(agentic=True) 的 ask 方法接受 task_intent=intent 和 metrics=True，可查看最终 goal_check。下一轮需要重新指定意图。没有传入意图时沿用原请求，不会向数据库写入新的目标字段。

## 检查边界

- pending 表示仍未观察到某项必要条件。Search 只产生候选，必须 Read 才能满足原著阅读要求。最终引用要非空、无重复且都来自本轮已读段落。
- evidence_gaps 表示缺少可用输入。旧记忆未查时需要召回，查过为空时应承认证据不足。当前聊天层也可能将检索故障降级为空结果，需结合警告查看。空结果不能证明用户没说过某个观点。
- 两项为空只能说明结构检查通过。它不验证摘录是否相关、立场是否最新、回答是否真的比较了双方、引用是否支持观点，或新观点是否已成功持久化。示例故意使用占位答案展示这个限制。
- 本阶段不会根据检查结果禁止结束、改变工具权限或额外请求 LLM。后续独立评测任务分类和运行时约束。

[单元测试](../tests/test_task_intent.py) 覆盖字段校验、目标保护、证据缺口、提前回答、调用计数和跨轮隔离。
