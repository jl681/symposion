# 01.4.5.2.6 · Action Validation & Recovery

[Phase 01 路由实验](23-routing-evaluation.md)中，R06 和 R07 在 V2 共执行六次，其中三次因 Read 参数不合法而终止。旧记录缺少当时的候选集合，无法判断具体属于重复阅读还是从未发现。新版本分别记录这两种情况。

## 同一个 Step 可以有两次决策

假设 Search 找到 P1、P2，Step 2 已读 P1，Step 3 又请求 P1。

| 阶段 | 结果 |
| --- | --- |
| Step 3 第一次决策 | 校验器返回 repeated_read，尚未调用阅读工具 |
| 反馈 | 模型获知已有原文，Read 的参数枚举仍只包含 P2 |
| Step 3 第二次决策 | 模型可改读 P2、在预算允许时重新搜索或直接引用 P1 回答 |

若直接回答，整轮共有 4 次 LLM 调用和 3 个执行动作。被拒的决策消耗推理费用，State、观察记录和剩余动作预算保持不变。即便下一次决策成功，同一 Turn 后续也没有第二次检索恢复机会。

在当前 Symposion 辩论中，已持有原文又触发 repeated_read 时，[TurnRecovery](../src/symposion/agent/recovery.py) 会把这次重新决策限制为 Answer。上表展示的是 Phase 01 路由实验的处理方式。

## 职责边界

- [Search](../src/symposion/agent/tools/search.py) 和 [Read](../src/symposion/agent/tools/read.py) 将可恢复的问题标记为 InvalidRetrieval。repeated_read 是已读，undiscovered_read 是未被本轮搜索发现，unavailable_read 是已有候选但当前不能 Read。重复搜索和不含英文检索词的查询分别为 repeated_search 和 invalid_query。
- [Runtime](../src/symposion/agent/runtime.py) 只在执行前的计划和校验阶段处理这种异常。若批次中的一个参数无效，整批均不运行。重新决策时不会自动补执行被丢弃的其他工具。
- [TurnRecovery](../src/symposion/agent/recovery.py) 在 agentic 模型路径中只给下一次请求附加固定错误提示。模型返回的未知 ID 不拼到系统指令。可用动作继续由 Execution Policy 决定。普通 `symposion run` 和 `symposion chat` 未开启 `agentic`，不会自动重试。
- [Answer 修正](24-answer-validation.md) 只允许重新生成 Answer。检索恢复允许改选合法动作。这两项与多工具冲突重试独立计数。未读引用、工具执行阶段的异常、无可用步骤等不会触发这次恢复。

## 验证 V2 的失败案例

Run this paid benchmark from [Agent Memory Lab](agent-memory-lab.md#command-and-source-map) with a configured provider and corpus.

```sh
agent-memory-lab evaluate routing --live --provider deepseek --model deepseek-flash \
  --probes R06 R07 --repeat 3 --output runs/routing-recovery
```

对照 routing-v2/summary.json 的 by_probe.R06、by_probe.R07。比较相同题目的完成率和 LLM 调用数。replan_trials 统计发起检索重规划的试验数，completed_after_replan 统计其中最终完成的次数，rejection_counts 按原因统计所有拒绝（包括第二次失败）。没有触发重规划时无法仅据完成率判断它是否有效。

per_trial.jsonl 的 rejections 保存 step、code、passage_id、read_ids、unread_ids、被拒的动作和是否重试。actions 仍记录所有解析出的提议，forbidden_action_rate 继续覆盖这些提议。action_path 排除因 InvalidRetrieval 拒绝的整批提议，用于 route_ok，避免未运行的 RecallMemory 被计作混合任务已覆盖。它仍可能包含因其他异常而未完成的动作，需对照 completed 和 error。聊天模式的 --metrics 仅在 rejected_actions 中列出错误代码。

离线复习可阅读[恢复测试](../tests/agent/test_action_recovery.py)，其中用固定回复复现了同一步改选动作、整批拒绝、预算约束和再次失败。
