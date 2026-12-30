# Centralized 实验回放：从点击 Start debate 到两位哲学家回应

[学习目录](../README.md) · [Current three-round exchange](../architecture/multi-agent.md) · [Historical Centralized experiment](topologies.md#centralized-debate) · [Topology evaluation](../research/evaluation.md#topology-experiments)

> 如果一个人拥有完美的德性，却终身承受痛苦，他仍然可以是幸福的吗？

本章复盘一场历史 Centralized 实验。Epictetus 和 Epicurus 先各自作答，Chair 从两份开场中选出值得追问的论点，再请双方回应。当前[工作台](../guides/user-guide.md)和 CLI 新建辩论统一使用 [Decentralized](../architecture/multi-agent.md)，双方直接阅读彼此的开场。

[启动表单](../../frontend/src/debate/LaunchDialog.tsx) 通过 [launch](../../frontend/src/shared/api.ts) 提交 `POST /api/debates`。[FastAPI](../../src/symposion/web/api.py) 调用 [prepare](../../src/symposion/web/sessions.py) 创建命名会话和检查点，后台任务进入 `run_configured`。[useDebate](../../frontend/src/debate/useDebate.ts) 监听事件流，收到 `round.committed` 后重新加载快照。

下文沿历史 Centralized 路径追踪一次调用。论点、动作序列和调用次数来自重构前的真实记录 `runs/centralized-01.jsonl`。没有这份记录时，可以用第 7 节的离线测试检查调度和事件。

## 1. 先看一场讨论，再放大一次发言

```mermaid
sequenceDiagram
    participant U as User
    participant E as Debate entry
    participant T as Centralized policy
    participant R as OrchestrationRuntime
    participant A as Epictetus
    participant B as Epicurus
    participant C as Chair
    U->>E: Send question and settings
    E->>T: run_centralized
    T->>R: run_round opening
    R->>A: Original question, empty inbox
    A-->>R: StageResult
    R->>B: Original question, empty inbox
    B-->>R: StageResult
    R-->>T: RoundResult and committed openings
    T->>C: Two public arguments
    C-->>T: ChairResult with two assignments
    T->>R: run_round response
    R->>A: Original question and task about B
    A-->>R: StageResult
    R->>B: Original question and task about A
    B-->>R: StageResult
    R-->>T: RoundResult
    T-->>E: Openings, plan, replies
    E-->>U: Display contributions and sources
```

图中每条发给哲学家的箭头都可能触发多次模型调用。先记住四种计数单位。

| 单位 | 在本例中的含义 | 成功运行时的数量 |
| --- | --- | --- |
| Debate | 用户提交一个问题，启动一次讨论 | 1 场 |
| Round | 所有哲学家基于同一份已完成记录各发言一次 | 2 轮 |
| Turn | 一位哲学家完成一次问答 | 每人 2 次，共 4 次 |
| Step | 单次发言中的动作执行进度，例如检索或阅读 | 取决于决策与预算 |

Chair 在两轮之间做一次分配。它有单独的模型请求和成本记录，不占用哲学家的 Turn。程序按名单顺序调用两位哲学家，提前为双方准备好各自的输入。因此，即使 Epicurus 后执行，也看不到 Epictetus 刚完成的同轮发言。

## 2. 从入口到两个私有 Session

![Historical chaired schedule. Python runs each speaker with a separate session and corpus. The Chair assigns challenges between rounds.](../diagrams/multi-agent-overview.svg)

当前 CLI 可以回放已完成的 Centralized 命名会话。先列出本地会话，再将下方名称换成已有会话名。回放依赖 SQLite 中的检查点，单独的 JSONL 文件只能用于阅读记录。

```bash
symposion debate --list-sessions
symposion debate --resume "saved-centralized-session" --metrics
```

已完成的会话回放不会重新调用模型。沿着下面三个入口阅读旧会话的恢复路径。

1. [cli.main](../../src/symposion/cli/__init__.py) 将 `debate` 子命令交给 [debate.main](../../src/symposion/cli/debate.py)。后者读取保存的参数，检查语料目录，为两位哲学家创建 Participant，并配置 ModelClient。
2. [run_configured](../../src/symposion/mas/runner.py) 根据 [DebateConfig](../../src/symposion/mas/config.py) 中保存的拓扑，经 [run_control](../../src/symposion/mas/topology/experiments.py) 进入 [run_chaired](../../src/symposion/mas/topology/centralized.py)。
3. [OrchestrationRuntime](../../src/symposion/mas/runtime.py) 恢复已提交的轮次。已完成的讨论直接返回开场、主持任务和回应。下文追踪的是这些内容最初如何生成。

| 对象 | 它负责什么 | Epictetus 的例子 |
| --- | --- | --- |
| [AgentProfile](../../src/symposion/domain/profile.py) | 提供身份、作者约束和角色提示 | 以爱比克泰德的文本为依据 |
| [Corpus](../../src/symposion/knowledge/corpus.py) | 搜索和读取指定作者的语料 | 《手册》 |
| [Participant](../../src/symposion/mas/runtime.py) | 把身份配置与语料配成一组 | Epictetus 的 Profile 和 Corpus |
| [PhilosopherAgent](../../src/symposion/agent/philosopher.py) | 检查作者匹配，持有模型、语料和私有 Session | 只积累自己的问答 |
| [ToolRegistry](../../src/symposion/agent/tools/registry.py) | 按名称和动作类型查找[工具定义](../architecture/overview.md#speaker-tools) | 允许查阅自己的原著并提交论证 |
| [ModelClient](../../src/symposion/models/client.py) | 适配模型提供方并发送请求 | 双方和 Chair 共用客户端 |

这里可以回答一个常见疑问。**同一个模型为什么能扮演两个 Agent？** 每次请求分别使用各自的身份、历史、消息和工具结果。共用客户端不会自动合并两个 Session。历史实验没有传入 `--session`，仅在进程内保留历史。[命名辩论](../guides/cli-reference.md#named-debate-sessions)由 MAS 按整轮保存。

## 3. 放大 Epictetus 的第一次发言

第一轮的收件人是 Chair。调用 [run_round](../../src/symposion/mas/runtime.py) 时，Runtime 先确定所有发言者的上下文，再逐个执行 [_execute_stage](../../src/symposion/mas/runtime.py)。Epictetus 的输入可以写成：

```python
AgentContext(
    question=question,
    agent_id="epictetus",
    round_id=1,
    stage="opening",
    inbox=(),
)
```

`_execute_stage` 用 Meter 包装模型客户端，在启用历史窗口或召回时通过 [answer_context](../../src/symposion/mas/runtime.py) 确定回答时可见的历史和记忆，再调用 `agent.session.prepare_turn(...)`。从这一行开始，控制权进入 Phase 01 的单 Agent 执行流程。

```mermaid
flowchart TD
    A[Session.prepare_turn] --> B[execute_turn]
    B --> C[agent.runtime.run]
    C --> D[State]
    D --> E[decide and build_request]
    X[Profile, AgentContext, history, tools] --> E
    E --> F[Meter and ModelClient]
    F --> G[LLM tool call]
    G --> H[parse_action]
    H --> I{Validated action}
    I -->|Search or Read| J[ToolRegistry and Corpus]
    J -->|Update observations| D
    I -->|StructuredAnswer| K[Turn]
    K --> L[Pending turn and StageResult]
```

### 一次决策如何变成一次原著检索

1. [Session.prepare_turn](../../src/symposion/agent/session.py) 选取自己的历史。第一次发言没有历史。它调用 [execute_turn](../../src/symposion/agent/dialogue.py)，后者定义决策函数 `decide(state)`，再把它交给 [agent.runtime.run](../../src/symposion/agent/runtime.py)。
2. 单 Agent Runtime 创建 [State](../../src/symposion/agent/state.py)。初始状态没有搜索结果和已读段落。按本次任务的工具规则，第一步只能 Search。
3. [build_request](../../src/symposion/agent/turn_request.py) 组装系统提示、原问题、轮次、当前状态、历史和可用的工具定义。辩论时，AgentContext 提供 [DebateResponse](../../src/symposion/mas/communication/response.py)，按本轮可见内容补充提示和工具约束。真实运行时，[Meter.complete](../../src/symposion/instrumentation.py) 计量并转交 [ModelClient.complete](../../src/symposion/models/client.py)。到这里才发出第一条模型请求。
4. 假设模型选择 `Search(query="virtue happiness pain")`。[parse_action](../../src/symposion/agent/policy.py) 将工具调用解码为 Python 对象。[执行策略](../../src/symposion/agent/execution.py) 检查动作组合和预算，Runtime 校验参数后调用 [Search 处理函数](../../src/symposion/agent/tools/search.py)，由 [Corpus.search](../../src/symposion/knowledge/corpus.py) 执行 [BM25 检索](../single-agent/bm25.md)。
5. 候选段落进入 `State.searches`。下一次决策可以选择 Read。[Read 处理函数](../../src/symposion/agent/tools/read.py) 取回原文，写入 `State.observations`。**搜到段落和读过段落是两件事**，本轮可引用的 ID 来自已读结果。
6. 模型提交 [StructuredAnswer](../../src/symposion/agent/actions.py)，其中的 [Argument](../../src/symposion/domain/argument.py) 包含论点、前提、假设、问题和推理。程序校验引用及论证结构。结构合法仍不能证明哲学推理成立。

### 哪些信息跨步骤或跨轮保留

| 对象 | 同一次发言内 | 下一次发言时 |
| --- | --- | --- |
| [AgentContext](../../src/symposion/mas/communication/context.py) | 原问题、收件人、轮次、阶段、Inbox 固定 | 按新一轮可见消息重新构造 |
| State | 每次执行动作后更新搜索、阅读和步数 | 从新状态开始，上一轮读过的段落不会自动成为本轮证据 |
| [Turn](../../src/symposion/domain/turn.py) | 成功结束时生成，包含原问题和最终回答 | 整轮提交后进入该 Agent 自己的历史记录 |
| Session | 持有之前的 Turn | 继续使用，同一场讨论中各位哲学家的历史彼此隔离 |

## 4. 私有结果怎样变成对外消息

`execute_turn` 返回 `Turn(question, answer)`。_execute_stage 将候选 Turn 和 StageResult 一起交还给调度器。这里同一份回答会出现在三种不同用途的对象里。

| 对象 | 谁使用 | 内容 |
| --- | --- | --- |
| [StageResult](../../src/symposion/mas/runtime.py) | 调度与审计 | 一位发言者的回答、错误、成本，以及启用时的私有分析 |
| [DebateMessage](../../src/symposion/mas/communication/messages.py) | 获准接收的角色 | 公开论证、引用、消息 ID、发送者和收件人 |
| [RoundResult](../../src/symposion/mas/runtime.py) | 拓扑控制流程 | 本轮所有 AgentContext、StageResult 和候选消息 |

两位哲学家都成功且消息校验通过后，Runtime 提交双方私有 Turn，并将 `1-epictetus` 和 `1-epicurus` 加入 `completed`。它们的收件人都是 `chair`。此时两位哲学家仍然看不到对方的开场。

如果一位失败，成功者的结果和成本仍可查看，但本轮候选消息不会发布，Chair 也不会启动。两位哲学家的私有历史都停留在上一轮提交的位置。

## 5. 追踪 Epicurus 的 a2，直到 Epictetus 收到它

[build_inbox](../../src/symposion/mas/communication/messages.py) 从已完成消息中按轮次、收件人和拓扑筛选内容。程序先为 Chair 构建 Inbox，再由 [chair](../../src/symposion/mas/topology/centralized.py) 将原问题和两份公开论证图交给模型。Chair 调用 `assign_challenges`，选择要讨论的节点以及检查范围、假设、反例或证据中的一种任务。

历史运行中选出了这两项任务。

| 收件人 | 来源消息和节点 | 主持任务 |
| --- | --- | --- |
| Epictetus | `1-epicurus/a2` | `scope`，检验极端痛苦是否必然排除幸福 |
| Epicurus | `1-epictetus/t1` | `counterexample`，尝试反驳幸福取决于判断和选择的主张 |

以第一行为例，**观点作者是 Epicurus，任务发送者是 Chair，回应者是 Epictetus**。当前实现通过 [AssignmentMessage.from_opening](../../src/symposion/mas/communication/messages.py) 从来源图逐字复制选中的节点。Chair 的理由保留在 ChairResult 中。路由器在双方作答前核对两份任务的来源和收件人。

第二轮调用 `run_round("response", chair_plan=plan, final=True, controlled=False)`。Runtime 从 `plan.messages` 取出两份任务，分别放入对应的收件箱。Epictetus 的模型输入相对第一轮有以下变化。

| 模型能看到的信息 | Opening | Response |
| --- | --- | --- |
| 用户原问题 | 原文 | 同一原文 |
| 私有历史 | 空 | 自己的开场问答 |
| Chair 任务 | 无 | `chair_question` 和 `chair_assignment`，含 a2 摘录 |
| Epicurus 完整论证、另一份任务和主持理由 | 不可见 | 不可见 |
| 当前可引用段落 | 从空集合开始 | 再次从空集合开始 |

第二轮复用第 3 节的执行循环。a2 标出要讨论的观点，不能代替 Epictetus 自己的原著证据。由于没有收到完整同行图，主持回应使用 `target_refs=[]`。主持任务在重试时保留，也不会被拼入 `Turn.question` 冒充用户原话。

## 6. 一场讨论的结果和成本

`run_centralized` 返回 `(openings, plan, replies)`。CLI 回放这类会话时展示两份开场、主持分配、两份回应及其来源。指定 `--transcript` 后，成功运行会写出五行 JSONL。[工作台](../guides/user-guide.md)通过事件流展示进度，提交后读取已保存的轮次。中心化流程到两位哲学家回应为止，没有额外的裁决或综合总结。

在 `centralized-01.jsonl` 中，按行读取哲学家的 `result.metrics` 和主持的 `chair.metrics`，可以复核以下数字。

| 记录 | 已执行动作 | 模型调用 | 触发修正的原因 |
| --- | ---: | ---: | --- |
| 1-epictetus | 6 | 7 | p9 未支撑主论点 |
| 1-epicurus | 6 | 6 | 无 |
| Chair | 单独分配 | 1 | 无 |
| 2-epictetus | 5 | 6 | 推理指向不存在的结论 p4 |
| 2-epicurus | 6 | 7 | 把问题节点用作推理前提 |
| **合计** | **23 个哲学家动作** | **27** | **3 次修正** |

这一次的 27 次调用可以分解为 23 个哲学家动作、3 次回答修正和 1 次主持分配。其他运行可能出现批量工具调用、重规划或提前失败，不能把这个等式当作固定预算。

## 7. 自己走一遍

在仓库根目录激活虚拟环境并按 [安装说明](../../README.md#quick-start) 安装项目。先用测试检查调度，无需 API Key。

```bash
python3 -m unittest -v tests.mas.topology.test_centralized tests.mas.test_runtime_events
```

想查清某个现象时，可以直接从以下位置开始。

| 自测问题 | 先看哪里 |
| --- | --- |
| 两人共用模型，为什么后一位看不到同轮答案？ | [共享调度](communication.md#round-execution) 和 [Runtime 测试](../../tests/mas/test_orchestration_runtime.py) |
| 怎样证明只有指定片段被转发？ | [消息路由](communication.md#inbox-routing) 和 [主持集成测试](../../tests/mas/topology/test_centralized.py) |
| 如何检查重试保留了任务，下一轮历史却只保存用户原问题？ | [Agent Context](communication.md#agent-context) 和 [上下文测试](../../tests/mas/communication/test_agent_context.py) |
| 换成 decentralized 后，哪个环节最先变化？ | [拓扑入口](../../src/symposion/mas/topology/decentralized.py) 将开场交给同行，后续按配置启用理解、对话行为、立场修订与终止评估 |
| 只想复习一次 Agent 决策怎么办？ | [当前单 Agent 流程](../architecture/single-agent.md) |
