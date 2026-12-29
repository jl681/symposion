# 02.5 · Hybrid Debate 与同轮次对照

[Current Decentralized walkthrough](multi-agent-architecture.md) · [Recorded Hybrid example](#recorded-example-from-hybrid-01) · [Topology experiments](evaluation.md#topology-experiments)

Hybrid is a comparison condition and a saved session format. New debates use direct peer exchange.

## 用同一个节点检验两条通信路径

假设 Epicurus 的开场把痛苦分为长期可忍受的疾病和持续剧痛。Chair 选中假设 a2，要求 Epictetus 检查它的适用范围。只读 a2 时，回应者可能错过前文对痛苦的限定。只读整篇开场时，回应者又可能避开 a2。Hybrid 让两种信息同时可见，便于观察这些条件是否真正进入回应。

```mermaid
sequenceDiagram
    participant A as Epictetus
    participant C as Chair
    participant B as Epicurus
    Note over A,B: Both openings complete before delivery
    A->>C: Opening A
    B->>C: Opening B
    C->>A: Assignment on B / a2
    B->>A: Full opening B
    C->>B: Assignment on A / t1
    A->>B: Full opening A
    Note over A,B: Each sees one peer graph and one assignment
```

图中的箭头表示信息可见性。程序只创建两份开场消息，每份有两个收件人。Chair 和同行读的是同一份已完成开场。两位发言者在第二轮开始前各自获得完整的收件快照，互相看不到本轮尚未完成的回应。

## 对照代码

1. [run_hybrid](../src/symposion/mas/topology/hybrid.py) 复用 [run_chaired](../src/symposion/mas/topology/centralized.py) 的两轮调度。第一轮分别把开场交给 Chair 和对方。Chair 从对方的非问题节点中选一个，分配 scope、assumption、counterexample 或 evidence。
2. [Runtime](../src/symposion/mas/runtime.py) 和 [build_inbox](../src/symposion/mas/communication/messages.py) 在任何一方回应前核对接收者、来源轮次、节点与逐字摘录。若一份任务被篡改，两位都不会开始回应。
3. [AgentContext](../src/symposion/mas/communication/context.py) 按消息类型提取 peers 和 assignment。两者必须指向同一份开场。判断消息类型不依赖它在 Inbox 中的位置。
4. [build_request](../src/symposion/agent/turn_request.py) 在 inbox 中保留完整论证图，去掉重复的渲染文本与主持摘录。任务保留 source_message、source_node 和 challenge。主持理由与另一份任务不进入哲学家的请求。
5. Hybrid 的 target_refs 必须只含指定节点，例如 `["a2"]`。Chair 可以选主论点 t1，普通去中心化质疑仍只允许前提、假设或推理。模型可以支持、反驳、限定该节点，或解释为什么找不到符合条件的反例。引用仍需来自本轮自己读过的原著。

**验收分两层。** 节点 ID 一致可以自动核对。要判断回答有没有歪曲对方的条件、是否真的回应了主持问题，还要读论证内容。后者属于 02.6 的评测。

## 运行与检查

新建辩论统一使用 Decentralized。要比较四组，可先预览[拓扑评测](48-topology-evaluation.md)在 T01 上的排期。此命令不发起模型请求，也不生成辩论记录。

```bash
symposion evaluate topology --probes T01
```

| 拓扑 | 第一轮 | 对照模式的第二轮 | 第二轮可见的外部信息 |
| --- | --- | --- | --- |
| independent | 独立开场 | self_critique | 无，只复查自己的开场 |
| decentralized | 独立开场 | objection | 对方完整开场 |
| centralized | 独立开场 | response | 主持任务和选中摘录 |
| hybrid | 独立开场 | response | 主持任务和对方完整开场 |

四组评测均使用两位哲学家和两轮结构化论证，禁用额外的私有同行阅读、对话行为、立场修订及动态终止。日常命令 `symposion debate` 默认三轮，添加 `--matched-rounds` 只运行上表的 Decentralized 两轮流程。

保存的四份 transcript 各自保留原始开场。两组有 Chair 的实验各多一行 assignment。对照模式匹配的是每人发言次数。四次独立运行会重新生成开场，无法保证开场内容、模型调用次数和 Token 成本相同。进一步控制这些变量时，可依次查看[固定开场与证据](54-fixed-opening-evidence.md)、[通信消融](55-communication-ablation.md)和[同预算对照](56-equal-budget.md)。

复习时打开历史记录 `runs/hybrid-01.jsonl` 或已完成评测中的 `T01-1-hybrid.jsonl`。从第三行的 chair.assignments 找到接收者和来源节点，再查看对应回应的 inbox_ids、target_message_id 和 result.answer.target_refs。回到来源开场，检查回应是否保留了原论证的条件。相关离线用例见 [test_hybrid.py](../tests/mas/topology/test_hybrid.py)。

## Recorded example from hybrid-01

> Can a perfectly virtuous person be happy despite lifelong suffering?

This earlier run used the same question as the [direct exchange](multi-agent-architecture.md). Both speakers opened with empty inboxes. Each opening had two recipients, the peer and the Chair. The Chair read both graphs in one model call and selected a claim and challenge for each respondent.

![Two openings commit together. The Chair assigns Epicurus's p1 to Epictetus and Epictetus's t1 to Epicurus. Both respond before the second commit.](diagrams/hybrid-exchange.svg)

| Respondent | Selected claim, summarized in English | Assigned challenge |
| --- | --- | --- |
| Epictetus | `1-epicurus/p1` · Pleasure reaches its limit when all pain is removed. | **Assumption** · What unstated assumption does this claim depend on? |
| Epicurus | `1-epictetus/t1` · Happiness can survive suffering if it depends on judgment and choice. | **Scope** · Under which conditions does this claim hold or fail? |

The [runtime](../src/symposion/mas/topology/centralized.py) paired each local node ID with its opening message. Each inbox contained the peer graph and one validated assignment. Only the assigned focus could appear in the response's `target_refs`. The other assignment and the Chair's rationale stayed out of the speaker request.

Both responses pointed to the assigned IDs. Epictetus then examined whether pain could impair judgment. That tested a condition of his own position and left the assumption behind Epicurus's premise largely unexplored. This is why [quality evaluation](50-evaluation-rubric.md) checks substantive engagement separately from reference validity.

The two openings used 4 and 7 model calls, the Chair used 1, and the responses used 5 and 6. The run ended with **23 calls across two rounds**. These counts describe the recorded trial. The [matched pilot](48-topology-evaluation.md) controls turn counts when comparing schedules.
