# 谁选择争点，谁能看到完整论证？

[学习目录](../README.md) · [当前辩论流程](../architecture/multi-agent.md)

新建辩论使用 [Decentralized](../architecture/multi-agent.md)，由发言者直接阅读同行发言并选题。以下比较历史实验和回放中的安排。比较时先分清**谁选题**和**能看到多少原文**，再看额外协调的成本。

| 对照条件 | 第二轮可见的同行材料 | 任务来源 |
| --- | --- | --- |
| [Independent](agent-profile.md#independent-openings) | 无 | 自我质疑 |
| Decentralized | 完整同行开场 | 发言者自主选题 |
| Centralized | 主持人选中的摘录 | Chair 指派 |
| Hybrid | 完整同行开场和指派 | Chair 指派 |

表中采用[两轮拓扑试验](../research/evaluation-methodology.md#topology-pilot)的口径。早期单轮独立开场和当前三轮讨论各有不同的结束条件。

| 原篇 | 主题 | 自测 |
| --- | --- | --- |
| 41 | [02.4 · 从去中心化到中心化](#coordination-problem) | 双方已经能互相回应，为什么还要引入 Chair？ |
| 40 | [02.4 · 中心化辩论](#centralized-debate) | 主持人如何选定争点，程序如何控制消息可见性？ |
| 47 | [02.5 · Hybrid Debate 与同轮次对照](#hybrid-debate) | 如何同时看到同行论证与主持任务？为什么两轮对照仍需单独比较成本？ |

## Coordination problem

> 如果一个人拥有完美的德性，却终身承受痛苦，他仍然可以是幸福的吗？

在一次讨论里，爱比克泰德和伊壁鸠鲁连续两轮都追问「痛苦」究竟指身体疼痛，还是也包含对痛苦和死亡的恐惧。两人都发现了题设的歧义。对用户而言，读完第四次追问后，仍有一个问题值得探究：**假如痛苦严重到损害判断能力，爱比克泰德用来解释幸福的前提还成立吗？**

引入 Chair 是为了检验一个具体的设计假设。让一个角色同时规划双方接下来要检验的论点，能否减少重复追问，让用户看到一个此前被忽略的前提？这里回顾这两种拓扑的首版实验。如今还可以用 [Hybrid](#hybrid-debate) 检查同一份主持任务在保留对方完整论证时的效果。

### 1. 原来的讨论为什么会重复？

在 02.3 的自主对话模式下，每位哲学家都能看到对方上一轮的完整公开论证图，也能查看自己的历史发言。每轮开始时，Python 从已完成轮次构建各自的 Inbox。双方依据同一轮开始前的记录独立决策，后一位发言者也看不到前一位刚刚作出的决定。

| 运行记录 | 观察到的行为 | 尚待解决的问题 |
|---|---|---|
| `acts-01` | 四次回应都选择了 `distinguish`，分别指向目标图中的 `a1` | 两人都想区分概念时，谁来检验区分背后的理由？ |
| `beliefs-02` | 四次回应都追问身体疼痛和心理恐惧的区别。爱比克泰德两次澄清，伊壁鸠鲁两次保留立场 | 各自的立场变化可以追踪，双方仍可能重复同一项工作 |

节点 ID 只在各自的论证图内有效。两个 `a1` 可以表达完全不同的假设。判断重复需要读节点和追问的内容。

这里的协调困难来自**两人各自选择下一步，却没有人同时比较这两个选择**。即使两人都读懂了对方，也可能各自认为澄清题设最有价值。对整场讨论而言，另一种分工也值得尝试，比如一人检验结论适用的范围，另一人尝试寻找反例。

### 2. 已经有 Orchestrator 和 Evaluator，为什么还要 Chair？

三个角色在不同时间回答不同的问题。下表对应各自启用的运行模式。

| 角色 | 介入时机 | 它能决定什么 |
|---|---|---|
| Python Orchestrator | 贯穿两种拓扑 | 谁可以看到哪些消息、何时执行、如何校验结果、失败后如何处理 |
| Progress Evaluator 与 Termination Policy | 去中心化模式完成一轮后 | 模型评估讨论进展，程序决定是否再开放一轮 |
| Chair | 中心化模式双方开场后、回应前 | 同时为两位哲学家选择对方的一个论点和一种质疑方式 |

例如，Evaluator 可以发现双方都在追问「痛苦」的含义。即使它建议继续，下一轮两人依然可能选择相同的追问。Chair 可以在下一次发言前分配两个互补任务。这个介入时间和决策权限上的差别，构成了这次架构调整的理由。

### 3. 哪些决策权发生了转移？

| 决策 | Decentralized 自主对话 | Centralized 首版 |
|---|---|---|
| 谁选择对方的争点 | 各自通过 `read_peer` 选择焦点 | Chair 一次选择双方的目标节点 |
| 谁决定回应方式 | 各自通过 `select_act` 选择交流行为 | Chair 指定质疑类型，程序套用问题模板 |
| 回应者看到多少对方信息 | 已投递的公开论证图 | 一个选中节点的原句、来源和任务 |
| 谁检索原著、解释证据、提出结论 | 各自的哲学家 Agent | 各自的哲学家 Agent |

Chair 与哲学家共用 ModelClient。两份开场都成功后，程序发起一次独立的 LLM 请求。模型看到原问题和两张公开论证图，通过 `assign_challenges` 同时返回两份选择和简短理由。可选任务为检验范围、寻找隐含假设、构造反例、核对证据。程序从对方图中列出可选主张、前提和假设，校验两份任务后，按节点 ID 取回原句。主持理由留给操作者复核。[主持决策与校验](../../src/symposion/mas/topology/centralized.py)

#### 首版如何投递？

下图保留 02.4 首版的两条路径，方便理解之后为什么要统一消息协议。

```mermaid
flowchart TB
    subgraph D[Decentralized]
        A[Peer graph] --> B[DebateMessage]
        B --> C[Recipient inbox]
        C --> E[Peer reading and act selection]
    end
    subgraph H[Centralized]
        F[Both opening graphs] --> G[Chair]
        G --> I[Validated assignments]
        I --> J[Selected excerpt and question template]
        J --> K[Recipient prompt]
    end
```

首版去中心化路径通过 `build_inbox()` 过滤历史消息，再把 `inbox` 交给 `run_stage()`。中心化路径曾把原问题、主持问题与摘录拼入提示，收件箱为空。这会把主持指令混进用户的历史发言。

**当前实现**中，[去中心化](../../src/symposion/mas/topology/decentralized.py)和[中心化](../../src/symposion/mas/topology/centralized.py)都经 [run_round](../../src/symposion/mas/runtime.py) 创建 [AgentContext](communication.md#agent-context)。前者投递对方发言，后者投递包含选中片段的主持任务。两者都单独保留用户原问题。

### 4. 真实试跑中，主持人改变了什么？

在 `centralized-01` 中，Chair 将争点概括为「幸福是否可以独立于身体痛苦」。它将这个分歧拆成了两项任务。

| 接收者 | 来源与任务 | 实际回应 |
|---|---|---|
| 爱比克泰德 | `1-epicurus/a2` · `scope` | 检验极端剧痛是否构成幸福的界限，进而追问剧痛能否使判断与选择在生理上变得不可能 |
| 伊壁鸠鲁 | `1-epictetus/t1` · `counterexample` | 尝试以终身持续的极端剧痛为反例，又在自己的 `p3` 中主张这种情形不会出现 |

第一项回应把原问题推进了一步。假如痛苦只改变身体状态，爱比克泰德仍可依靠判断与选择来解释幸福。假如痛苦损害了作出判断的能力，讨论就要检验理论自身依赖的条件。这个追问出现在爱比克泰德的回应节点 `2-epictetus/q1`，由哲学家在执行任务时提出。

第二项回应暴露了另一个问题。要反驳「正确运用判断与选择足以幸福」，需要构造一个仍满足该条件却无法幸福的案例。伊壁鸠鲁质疑了极端剧痛能否持续终身，也采用了另一套幸福标准，尚未说明上述反例如何成立。**分配反例任务和成功构造反例，需要分别评估。**

这次两份摘录都与源节点逐字一致，主持调用耗时约 1.14 秒，输入 2,564 tokens，输出 188 tokens。原句准确也可能遗漏上下文。例如，单独转发伊壁鸠鲁的 `a2` 会突出极端剧痛的限制，而完整的 `t1` 还保留了长期非极端病痛下仍可能幸福的分支。

### 5. 这次实验能支持什么结论？

试跑验证了主持人能够围绕同一分歧分配不同任务。去中心化的 `termination-01` 中，爱比克泰德也曾在第三轮草稿里提出判断能力受损的问题，只是该轮因对方检索失败未提交。两种路径都可能发现这个争点。

首版实验同时改变了选题权、可见上下文和执行步骤，单次结果无法分辨各因素的影响。后续实验用[固定开场和证据](../research/controlled-experiments.md#fixed-openings-and-evidence)、[通信消融](../research/controlled-experiments.md#communication-ablation)与[同预算评测](../research/controlled-experiments.md#equal-token-budget)分别控制这些条件。

[02.5 Hybrid](#hybrid-debate) 将完整同行消息和主持任务一起放进[统一 Inbox](communication.md#inbox-routing)。复习时可检查，面对同一条 `a2`，回应者能否从完整的 `t1` 找回摘录中缺失的条件。

## Centralized debate

在去中心化讨论中，双方自己从对方整张图选择争点。中心化实验把选题权交给 Chair。可以观察同一个问题在两种安排下引出了哪些不同的反例和限定。

```mermaid
flowchart LR
    A[Epictetus opening] --> C[Chair]
    B[Epicurus opening] --> C
    C --> D[Validate both assignments]
    D --> E[Epictetus response]
    D --> F[Epicurus response]
```

### 谁决定什么

[centralized.py](../../src/symposion/mas/topology/centralized.py) 复用两个独立 Session。第一轮各自检索和构图。两人成功后，Chair 用同一模型的独立请求读取原问题和两张公开图，调用 assign_challenges。每个字段以接收者命名，可选节点来自另一位作者。主持人可以选择主张、前提或假设，质疑方式有 scope、assumption、counterexample、evidence。

例如给 Epictetus 分配 Epicurus 的 t1 和 counterexample。Orchestrator 用 1-epicurus/t1 取出节点原句，并从模板取得反例问题。它把任务、来源和原问题交给 Epictetus。接收者继续用自己的历史和语料形成结构化回答。主持人理由仅供操作者复核。单个节点可能遗漏其他节点里的限定，原句也可能包含外部引用，因此需要检查转发保真度。

### 验证

新建辩论统一使用 Decentralized。要检查 Centralized 的主持分配与转发，可运行以下离线测试，不消耗 API 额度。

```bash
python3 -m unittest -v tests.mas.topology.test_centralized
```

查看[历史记录](debate-walkthrough.md)或[拓扑评测](../research/evaluation-methodology.md#topology-pilot)中的 Centralized 结果。两轮成功时共五行，按 opening、opening、assignment、response、response 排列。对照 chair.assignments 里的 recipient、source_message 和 source_node 找回原文，再检查第二轮是否回应了指定争点。主持成本只计一次，位于 chair.metrics。

主持选择和两份任务一起校验，任一非法就停止转发。第二轮完成后结束。本例采用两人两轮。比较成本或回答质量时，可继续读[同轮次对照](#hybrid-debate)和[同预算评测](../research/controlled-experiments.md#equal-token-budget)。

## Hybrid debate

[Current Decentralized walkthrough](../architecture/multi-agent.md) · [Recorded Hybrid example](#recorded-example-from-hybrid-01) · [Topology experiments](../research/evaluation.md#topology-experiments)

已保存的 Hybrid 会话可以回放，也可以作为拓扑实验的比较条件。

### 用同一个节点检验两条通信路径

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

### 对照代码

1. [run_hybrid](../../src/symposion/mas/topology/hybrid.py) 复用 [run_chaired](../../src/symposion/mas/topology/centralized.py) 的两轮调度。第一轮分别把开场交给 Chair 和对方。Chair 从对方的非问题节点中选一个，分配 scope、assumption、counterexample 或 evidence。
2. [Runtime](../../src/symposion/mas/runtime.py) 和 [build_inbox](../../src/symposion/mas/communication/messages.py) 在任何一方回应前核对接收者、来源轮次、节点与逐字摘录。若一份任务被篡改，两位都不会开始回应。
3. [AgentContext](../../src/symposion/mas/communication/context.py) 按消息类型提取 peers 和 assignment。两者必须指向同一份开场。判断消息类型不依赖它在 Inbox 中的位置。
4. [build_request](../../src/symposion/agent/turn_request.py) 在 inbox 中保留完整论证图，去掉重复的渲染文本与主持摘录。任务保留 source_message、source_node 和 challenge。主持理由与另一份任务不进入哲学家的请求。
5. Hybrid 的 target_refs 必须只含指定节点，例如 `["a2"]`。Chair 可以选主论点 t1，普通去中心化质疑仍只允许前提、假设或推理。模型可以支持、反驳、限定该节点，或解释为什么找不到符合条件的反例。引用仍需来自本轮自己读过的原著。

**验收分两层。** 节点 ID 一致可以自动核对。要判断回答有没有歪曲对方的条件、是否真的回应了主持问题，还要读论证内容。后者属于 02.6 的评测。

### 运行与检查

新建辩论统一使用 Decentralized。要比较四组，可先预览[拓扑评测](../research/evaluation-methodology.md#topology-pilot)在 T01 上的排期。此命令不发起模型请求，也不生成辩论记录。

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

保存的四份 transcript 各自保留原始开场。两组有 Chair 的实验各多一行 assignment。对照模式匹配的是每人发言次数。四次独立运行会重新生成开场，无法保证开场内容、模型调用次数和 Token 成本相同。进一步控制这些变量时，可依次查看[固定开场与证据](../research/controlled-experiments.md#fixed-openings-and-evidence)、[通信消融](../research/controlled-experiments.md#communication-ablation)和[同预算对照](../research/controlled-experiments.md#equal-token-budget)。

复习时打开历史记录 `runs/hybrid-01.jsonl` 或已完成评测中的 `T01-1-hybrid.jsonl`。从第三行的 chair.assignments 找到接收者和来源节点，再查看对应回应的 inbox_ids、target_message_id 和 result.answer.target_refs。回到来源开场，检查回应是否保留了原论证的条件。相关离线用例见 [test_hybrid.py](../../tests/mas/topology/test_hybrid.py)。

### Recorded example from hybrid-01

> Can a perfectly virtuous person be happy despite lifelong suffering?

This earlier run used the same question as the [direct exchange](../architecture/multi-agent.md). Both speakers opened with empty inboxes. Each opening had two recipients, the peer and the Chair. The Chair read both graphs in one model call and selected a claim and challenge for each respondent.

![Two openings commit together. The Chair assigns Epicurus's p1 to Epictetus and Epictetus's t1 to Epicurus. Both respond before the second commit.](../diagrams/hybrid-exchange.svg)

| Respondent | Selected claim, summarized in English | Assigned challenge |
| --- | --- | --- |
| Epictetus | `1-epicurus/p1` · Pleasure reaches its limit when all pain is removed. | **Assumption** · What unstated assumption does this claim depend on? |
| Epicurus | `1-epictetus/t1` · Happiness can survive suffering if it depends on judgment and choice. | **Scope** · Under which conditions does this claim hold or fail? |

The [runtime](../../src/symposion/mas/topology/centralized.py) paired each local node ID with its opening message. Each inbox contained the peer graph and one validated assignment. Only the assigned focus could appear in the response's `target_refs`. The other assignment and the Chair's rationale stayed out of the speaker request.

Both responses pointed to the assigned IDs. Epictetus then examined whether pain could impair judgment. That tested a condition of his own position and left the assumption behind Epicurus's premise largely unexplored. This is why [quality evaluation](../research/evaluation-methodology.md#evaluation-rubric) checks substantive engagement separately from reference validity.

The two openings used 4 and 7 model calls, the Chair used 1, and the responses used 5 and 6. The run ended with **23 calls across two rounds**. These counts describe the recorded trial. The [matched pilot](../research/evaluation-methodology.md#topology-pilot) controls turn counts when comparing schedules.

---

逐步检查[一次历史 Centralized 运行](debate-walkthrough.md)，或直接比较[固定输入、通信消融与等预算实验](../research/controlled-experiments.md#fixed-openings-and-evidence)。
