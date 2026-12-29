# 01.4.5.3.1 · Task Intent Schema & Goal Representation

如果用户问“把我刚才的观点和 Mill 的看法对照一下，并引用他的原著”，一次 Search 只能找到书中的段落。即使最后的引用合法，回答也可能漏掉用户的观点。TaskIntent 用来描述整轮所需的证据，GoalCheck 则记录每一步还缺什么。

## 目标由哪些信息组成

[State](../src/symposion/agent/state.py) 中的 question 保留用户原话。调用方可以另行提供 [TaskIntent](../src/symposion/agent/intent.py)。当前没有独立的模型分类器。

```python
from symposion.agent.intent import TaskIntent

intent = TaskIntent.from_dict({
    "task_type": "compare",
    "evidence_scope": "hybrid",
    "dialogue_source": "recent",
    "needs_clarification": False,
})
```

| 字段 | 描述 |
| --- | --- |
| task_type | remember 记录新观点，recall 回顾近期对话，explain 解释，compare 比较，discuss 讨论 |
| evidence_scope | dialogue 对话，corpus 原著，hybrid 两者都需要 |
| dialogue_source | none 无需对话，current 当前输入，recent 当前可见的历史 |
| needs_clarification | 是否仍需澄清。这里只标记，不会自动追问 |

`TaskIntent.from_dict` 校验字段组合。仅需原著的任务使用 none，remember 要求 current，recall 要求 recent。任务标签本身不会写入数据库或启用新工具。这里的 hybrid 表示需要两种证据，与 [Hybrid 辩论拓扑](47-hybrid-debate.md) 含义不同。

## 目标与记忆检索

原来的 [R07](29-single-agent-review.md) 需要寻找窗口以外的旧立场。`older` 和 `RecallMemory` 随这项实验移到 [Agent Memory Lab](agent-memory-lab.md)。Symposion 的辩论由 [MAS Runtime](../src/symposion/mas/runtime.py) 在发言前按权限和预算选择记忆。发言者仍需从自己的原著取得引用。

## 离线观察证据缺口

在 Symposion 根目录执行[示例](../examples/task_intent.py)。两次都用相同的 Search、Read 和 Answer，只改变是否有近期历史。

```sh
PYTHONPATH=src .venv/bin/python -S examples/task_intent.py
```

| 观察时点 | pending 待满足条件 | evidence_gaps 证据缺口 |
| --- | --- | --- |
| 搜索后、阅读前 | read_corpus、answer | 无历史时为 missing_history |
| 读取原文后 | answer | 无历史时仍为 missing_history |
| 提交合法引用后 | 空 | 有历史时为空，否则仍为 missing_history |

[请求构造](../src/symposion/agent/turn_request.py) 在指定目标后附上检查结果。`Session(agentic=True)` 的 ask 方法接受 `task_intent=intent` 和 `metrics=True`，可查看最终 goal_check。下一轮需重新指定。

## 检查边界

- pending 记录尚未满足的条件。只有 Search 结果时仍需 Read。最终引用应当非空、无重复且全部来自本轮已读段落。
- evidence_gaps 记录缺少的输入。即使缺少近期历史，当前检查也不会阻止提交答案。
- 两项为空只能说明观察到所需步骤和材料。示例使用占位答案，恰好说明这项检查无法判断用户观点是否相关、回答是否真的完成了比较。

[单元测试](../tests/test_task_intent.py) 覆盖字段校验、目标保护、证据缺口、调用计数和跨轮隔离。
