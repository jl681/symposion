# 02.3.5 · Dynamic Termination

在 beliefs-02 里，两人四次追问「痛苦是否包含心理恐惧」。如果新一轮有人追问「剧痛会不会摧毁判断能力」，这个反例可能改变德性是否充分的论证。停止的依据需要包括新理由与未回答的问题。

## 谁决定继续

[去中心化调度器](../src/symposion/mas/topology/decentralized.py) 把终止策略交给 [共享运行时](../src/symposion/mas/runtime.py)。任一发言失败会触发 `agent_failure`，保留尝试记录并跳过本轮评估。动态终止和立场修订均要求开启对话行为选择，二者可分别启用。

双方成功后，[TerminationPolicy.check](../src/symposion/mas/deliberation/termination.py) 先检查轮次上下限。需要评估时调用一次模型，输入包括原问题、此前已提交的公开图、本轮两份候选公开图、回应关系、行为标签和上一轮评估（无效时为空）。私有复述、选择理由和立场快照不会发送给评估器。运行时把停止决定和本轮记录一起提交。

| 检查顺序 | Python 的决定 |
|---|---|
| 达到 max_rounds | 直接结束，取本轮最后一位有问题节点的发言者的第一个问题作为备选追问 |
| 尚未达到 min_rounds | 继续 |
| 评估失败、引用无效、报告新增论据或变化不确定 | 继续，打断连续计数 |
| consensus | 本轮结束 |
| needs_user_input | 连续两次判断需要用户输入且无新论据，每次引用当前双方与更早的问题，第二次还要引用上轮已选中的问题 |
| stable_disagreement 或 no_progress | 同一状态连续两次且都没有新增论据才结束 |
| continue | 继续 |

开场算第 1 轮，默认范围为 2 到 5，因此最多有三次额外请求。上下限相等时直接按指定轮数运行。轮数上限只控制轮次，实际 token 成本取决于历史和每次发言的工具调用。

## 复现实验

以下命令运行一次真实辩论，发言和进度评估均会产生模型请求和费用。

```bash
symposion debate --live --topology decentralized --structured-arguments \
  --peer-understanding --dialogue-acts --belief-revision \
  --dynamic-termination --min-rounds 2 --max-rounds 5 --metrics --transcript runs/termination-02.jsonl
```

使用新的输出路径。每轮最后一行 JSONL 的 termination 保存模型判断 assessment、实际停止原因 stop_reason、追问、错误及独立 metrics。每轮评估成本只加一次。

先复核 `supporting_refs` 是否真正讨论同一条件，再对比 `changes` 与双方的新推论。旧版记录可查 `new_arguments`。程序可以校验引用存在及所属轮次，语义相关性依赖模型。达到轮数上限时展示的问题来自当轮公开图，可能仍以对方哲学家为提问对象。

## 独立回放

下面使用历史记录名 `runs/termination-01.jsonl`。如只运行了上面的命令，请改用自己生成的 `runs/termination-02.jsonl`。第一条命令仅检查记录，第二条会重新调用评估模型并产生费用。

```bash
symposion evaluate termination --replay runs/termination-01.jsonl
symposion evaluate termination --replay runs/termination-01.jsonl \
  --live --provider deepseek --model deepseek-flash \
  --output runs/termination-replay-01.jsonl
```

默认模式重验已保存的评估与策略，零 API 请求。旧日志缺少原始评估时显示原错误。`--live` 从第一轮开始累计公开图，只在可评估的轮次调用评估器。按新决策停止或读到已提交记录的末尾。输出文件需使用新路径。termination-01 第三轮单方失败，回放只需评估第二轮一次。可用 beliefs-02 复核连续两次判断。

新日志在 termination.rejected_calls 中保存被拒绝的工具名与参数，另记 rejected_finish_reason。校验错误会指出缺失或未知的引用。无效评估中断连续计数。policy_reason 中 new_arguments 表示出现新论据，await_confirmation 表示等待下一次判断，unconfirmed_question 表示缺少共同的上一轮问题引用。程序检查引用连续性，语义上是否仍为同一歧义由模型判断。

## Progress Assessment Schema v2

工具 schema 把 changes.ref 限定为本轮图的节点和推论，把 question_refs 限定为可见公开图中的问题节点。运行时仍会复核。出现明确新理由时 policy_reason 为 new_arguments。只有不确定项与重述、澄清时记为 uncertain，保守继续并中断连续确认。

termination-replay-02 第二轮的理由说「没有实质新增论证」，旧模型却把两处澄清写进 new_arguments，打断了连续确认。现在模型给出双方的关系 relation 和逐条变化 changes，每条包含 kind、当前消息的节点或推论 ref、简短说明 summary。Python 根据变化推导 status，执行轮次与确认规则。旧回放沿用原来的非空列表判断。

| kind | 示例 | 规则 |
|---|---|---|
| restatement | 换句话表达同一主张 | 可计入连续确认 |
| clarification | 说清原来已有的条件 | 可计入连续确认 |
| new_evidence / new_premise | 新文本依据或新理由 | 继续 |
| counterexample | 剧痛使判断能力丧失的边界情形 | 继续 |
| scope_change / belief_revision | 新增限制条件或改变结论 | 继续 |
| uncertain | 无法判断是否出现新理由 | 保守地继续 |

例如「只要判断能力尚在」若开场已明确，后续重申可以归为 clarification。若开场声称德性在任何情况下都足够，后来才加上该限制，则归为 scope_change。任一方有实质变化或不确定项，程序输出 continue 并重置连续判断。

shared_ambiguity 要求双方都需要用户澄清同一条件。question_refs 专门指向双方当前问题和更早的问题。两次确认还需共享上轮问题引用。若一人在问幸福的定义，另一人在问题设中的痛苦类型，应标为 open。引用校验能核对节点类型和轮次，语义判断仍需通过真实回放检验。
