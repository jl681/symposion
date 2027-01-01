# 一条发言如何送达另一位哲学家

[学习目录](../README.md) · [当前辩论流程](../architecture/multi-agent.md)

以 `1-epicurus` 为例，依次检查公开消息写了什么、谁可以读取、哪些字段进入下一次请求，以及失败时哪些状态可以保留。先看固定三轮的文本基线，再用历史 Chair 任务检验同一条投递路径。新辩论的[问题收件人与回复状态](../architecture/multi-agent.md#who-should-answer-a-question)在问题节点上另行追踪。

| 原篇 | 主题 | 自测 |
| --- | --- | --- |
| 33 | [02.2 · 消息协议与通信](#message-protocol) | 为什么收到的质疑可以指向自己的开场？ |
| 42 | [02.4.4.1 · 统一消息协议](#message-envelope) | 主持任务和同行发言怎样共用消息头，同时保留观点来源？ |
| 43 | [02.4.4.2 · 统一收件箱与消息路由](#inbox-routing) | 同一份消息记录如何按拓扑、收件人和轮次生成不同的 Inbox？ |
| 44 | [02.4.4.3 · Agent Context](#agent-context) | 如何让主持任务跨步骤保留，同时避免它被记录为用户原话？ |
| 45 | [02.4.4.4 · 共享调度 Runtime](#round-execution) | 各拓扑如何共享轮次执行与失败处理，同时保留各自的决策？ |

## Message protocol

[配置模型并导入语料](../guides/configuration.md)后运行以下命令。每次选择新的记录路径。模型请求可能产生费用。

```bash
symposion debate --live --no-structured-arguments --metrics --trace --transcript runs/exchange.jsonl
```

这条命令关闭结构化论证及依赖它的后续步骤，复现固定三轮的文本基线。每位角色每轮有独立的六步动作预算，顺利完成共六次发言。去掉 `--no-structured-arguments` 后恢复默认的结构化论证、同行阅读、立场修订和[对话行为选择](deliberation.md#dialogue-acts)。此时还可启用[动态终止](deliberation.md#dynamic-termination)。

### 从 Epicurus 的位置观察

| 轮次 | 私有历史 | 收到的公开消息 | 本轮目标 |
| --- | --- | --- | --- |
| 1 | 空 | 空 | 独立开场 |
| 2 | 自己的开场 | 1-epictetus | 质疑对方开场中的一项推论 |
| 3 | 自己的开场和质疑 | 1-epictetus、2-epictetus | 回应 2-epictetus，说明坚持或修订的理由 |

第三轮收到的 2-epictetus 指向 1-epicurus。Epicurus 自己发出了这条开场，所以它能在私有历史里找到原论证。校验目标时允许本人发过的消息，Inbox 只收投递给本人的消息。

### 跟着代码读

1. [messages.py](../../src/symposion/mas/communication/messages.py) 定义不可变消息。build_inbox 按接收者和轮次筛选，再校验目标是否更早、类型正确、双方可见。
2. [run_decentralized](../../src/symposion/mas/topology/decentralized.py) 选择阶段和收件人。[run_round](../../src/symposion/mas/runtime.py) 从同一份已提交记录生成双方的上下文。两人都成功才提交。任一人失败会保留本轮尝试记录并结束，CLI 返回 1。
3. [build_request](../../src/symposion/agent/turn_request.py) 通过 [DebateResponse](../../src/symposion/mas/communication/response.py) 把 `inbox` 和 `target_message_id` 放进回应请求。用 `--trace` 查看最后一条 user 消息。对方的引用 ID 用于追踪论证，自己要引用原著仍需在本轮 Search 和 Read。
4. [通信测试](../../tests/mas/topology/test_decentralized.py) 交换名单顺序，检查每一步发送给模拟客户端的消息。JSONL 的每行记录发言结果、公开消息、收件 ID 和指标。按 round_id 重建 Inbox 可回看信息流。模型采样结果以保存的回答为准。

复盘时沿着 reply → objection → opening 检查质疑是否准确复述了前提，以及回应是否解释了修改理由。消息 ID 能标明回应对象，语义质量需要阅读论证判断。

## Message envelope

### 为什么在 Hybrid 前做这一步

假设 Epictetus 同时收到 Epicurus 的开场和 Chair 关于这段开场的追问。两条消息可能讨论同一个前提，但作者、用途和可见范围不同。仅靠字符串拼接，后续代码很难判断谁在说话，也容易把主持人转发的观点算成主持人自己的主张。

现在两类消息都继承 [MessageEnvelope](../../src/symposion/mas/communication/messages.py)。调用者可以先读取五个公共字段，再按消息类型解释内容。

| 字段 | 同行开场示例 | 主持任务示例 |
| --- | --- | --- |
| id | 1-epicurus | 1-chair-epictetus |
| round_id | 1 | 1 |
| sender_id | epicurus | chair |
| recipient_ids | epictetus | epictetus |
| kind | opening | assignment |
| payload | Argument 或纯文本 | Assignment |

表中两列分别展示两种拓扑。当前 centralized 的开场只发给 chair。主持任务沿用来源开场的轮次，表示它在第一轮结束时产生，供第二轮回应使用。

### 如何追踪观点归属

在 [centralized.py](../../src/symposion/mas/topology/centralized.py) 中，Chair 看到两份公开论证图，为每位发言者选择对方的一个节点和一种挑战。假设它为 Epictetus 选中 Epicurus 的 a2，要求检查适用范围。

1. 程序从收件人为 chair 的开场中定位 1-epicurus，检查 a2 确实存在且不是问题节点。
2. `AssignmentMessage.from_opening` 从节点复制原文。任务携带 `source_message`、`source_node`、`excerpt`、`challenge` 和 `recipient`。收件人必须与消息头一致。
3. Epictetus 收到指定片段和问题。主持理由及另一份任务留在 ChairResult 中。回答引用仍需来自 Epictetus 自己读取的原著。

这就区分了任务发送者 chair、观点作者 epicurus 和回应者 epictetus。节点 ID 只在所属消息内有效，单独一个 a2 无法标识作者。

### 复习时注意的边界

- 统一的是内存中的消息接口。DebateMessage 通过 payload 属性读取原有 argument 或 body，保留旧 JSON 字段。ChairResult.transcript() 仍按原格式写出 assignments。
- `decode_message` 校验单条消息的结构。核对摘录真实性还需要来源图，不能仅凭反序列化成功就信任外部数据。
- 本节完成时，同行与主持任务仍走不同的投递路径。[02.4.4.2](#inbox-routing) 统一了投递入口，02.4.4.3 再分离用户问题与任务上下文。

离线练习见 [协议测试](../../tests/mas/communication/test_message_protocol.py)。尝试改变收件人、冒用 chair 或选择问题节点，观察错误出现在哪一层。

## Inbox routing

假设开场和主持任务都保存在同一份记录中，如何保证 Epictetus 只能读到分配给自己的片段？

### 从已完成消息构造 Inbox

[build_inbox](../../src/symposion/mas/communication/messages.py) 是一个确定性函数。每次调用都从已完成消息中生成一个只读元组。读取不会删除消息，调换输入顺序也不会改变输出顺序。

```python
inbox = build_inbox("epictetus", snapshot, round_id=2, topology="centralized")
```

- **轮次** 决定哪些消息已可用。只取消息轮次严格小于请求轮次的记录，按轮次和消息 ID 排序。
- **地址** 决定哪些消息属于这个收件人。同一份记录可以为不同角色生成不同的 Inbox。
- **拓扑** 决定哪些通信关系合法。即使地址匹配，违反拓扑的消息也会触发错误。重复消息 ID 同样会被拒绝。

### 用同一对哲学家对照两种拓扑

| 第二轮开始前 | decentralized | centralized |
| --- | --- | --- |
| Chair | 不参与 | 两位哲学家的公开开场 |
| Epictetus | Epicurus 的完整开场 | 1-chair-epictetus |
| Epicurus | Epictetus 的完整开场 | 1-chair-epicurus |

[去中心化流程](../../src/symposion/mas/topology/decentralized.py) 在一轮中只读上一批已完成消息。双方都成功后才发布本轮结果。回应必须指向有权访问的目标，结构化引用还要通过节点校验。

[中心化流程](../../src/symposion/mas/topology/centralized.py) 在第一轮结束后分两次构造快照。先用两个开场生成 Chair 的 Inbox。Chair 选好任务后，再将任务加入开场快照，分别生成两位哲学家的 Inbox。两次读取都用第二轮作为可见性边界，任务记在产生它的第一轮。

路由器利用完整快照核对来源消息、节点、逐字摘录及收件人参会记录。哲学家仅获得自己的一份任务。如果第二份任务被篡改，第一位哲学家也不会提前开始回应。已经完成的开场和主持调用仍有成本。

### 路由与模型输入的边界

本节最初只解决了任务投递。现在 [run_round](../../src/symposion/mas/runtime.py) 通过 [MemoryAccess.inbox](../../src/symposion/mas/memory/ownership.py) 调用路由器，为每位发言者构造 [AgentContext](#agent-context)。[Hybrid](topologies.md#hybrid-debate) 允许来自同一开场的主持任务与同行消息同时进入收件箱。

复习可从 [路由测试](../../tests/mas/communication/test_message_routing.py) 的乱序快照开始。先预测每个收件人的结果，再看 [中心化集成测试](../../tests/mas/topology/test_centralized.py) 如何核对实际发给模型的内容。

## Agent context

### 为什么收件箱还不够

假设用户问「一个有德性的人终身受苦，仍可能幸福吗？」。第二轮，Chair 要求 Epictetus 检查 Epicurus 某个前提的适用范围。这两个问题的作者与用途不同。

02.4.4.2 已经能正确投递任务，但旧的 `_chair_prompt` 把原问题、主持指令和摘录拼成了一个字符串，再传给 `Session.ask`。由于 `execute_turn` 最后返回 `Turn(question, answer)`，整段字符串都会成为历史中的用户发言。若随后继续对话，模型就可能把主持人的指令当成用户说过的话。

现在 [AgentContext](../../src/symposion/mas/communication/context.py) 保存一位哲学家在一次发言中使用的固定输入。下面的 inbox 已经由路由器筛选。

```python
context = AgentContext(
    question=question,
    agent_id="epictetus",
    round_id=2,
    stage="response",
    inbox=inbox,
)
```

### 从收件到保存

```mermaid
flowchart TD
    R[build_inbox] --> C[AgentContext]
    Q[Original question] --> C
    C --> S[_execute_stage]
    S --> A[Session.prepare_turn]
    A --> T[execute_turn]
    T --> B[build_request]
    H[Private history] --> B
    D[Current step observations] --> B
    B --> L[LLM]
    L -->|Search or Read| D
    L -->|Validated answer| F[Turn]
    Q --> F
```

| 对象 | 负责回答的问题 | 什么时候变化 |
| --- | --- | --- |
| AgentContext | 哪位哲学家在第几轮、哪个阶段，针对什么问题、哪些消息发言？ | 下一次发言时重新构造 |
| State | 已经搜索和阅读了哪些段落，还剩几步？ | 执行动作后更新 |
| Session | 这位哲学家已经完成过哪些问答？ | MAS 整轮成功后追加 Turn |

[_execute_stage](../../src/symposion/mas/runtime.py) 在调用私有阅读或立场修订之前先核对收件人。AgentContext 固定收件快照，拒绝同轮及未来消息。消息的来源真实性和拓扑权限仍由 [build_inbox](../../src/symposion/mas/communication/messages.py) 校验。手工创建 AgentContext 无法替代这一步。

### LLM 每一步看见什么

[build_request](../../src/symposion/agent/turn_request.py) 从 State 取得原始 question，核对它与 AgentContext 一致，再写入 round_id 和 stage。模型收到的其他字段取决于可见消息。

- **开场** 没有同行目标或主持任务。
- **同行回应** 收到 inbox 和 target_message_id。结构化回答中的 target_refs 指向获准引用的同行论证节点或推理。
- **Centralized 回应** 收到 `chair_assignment` 和 `chair_question`。前者带有来源消息、节点和逐字摘录，后者由 challenge 对应的固定模板生成。哲学家看不到对方的完整论证图，因而使用空的 `target_refs`。
- **[Hybrid 回应](topologies.md#hybrid-debate)** 同时收到完整的同行论证和对应的主持任务。[DebateResponse](../../src/symposion/mas/communication/response.py) 省略任务中的重复摘录，并要求 `target_refs` 只指向主持人选定的节点。

同一 Turn 的任务和收件快照在搜索、阅读与回答修正时保持不变。来源节点标明讨论对象，引用原著仍须在本轮读取。提交时 `Turn` 保存原问题和实际回答。后续回答可见的历史和记忆由[上下文预算](../guides/cli-reference.md#debate-memory)决定。

### 如何复习

运行 `PYTHONPATH=src python -m unittest tests.mas.communication.test_agent_context`。重点阅读 [重试与历史测试](../../tests/mas/communication/test_agent_context.py)。模拟模型先错误填写 target_refs，修正成功后再问一个新问题。比较修正请求和下一轮请求中的用户消息，就能看出哪些信息只属于当轮。

## Round execution

前面三节统一了消息、投递和发言上下文。还有一个问题留在三种拓扑的循环里。如果第一位哲学家成功、第二位失败，第一位的发言是否应该进入下一轮？

Symposion 保留它供用户查看和核算成本，同时禁止下一轮使用这一批消息。现在四种拓扑都由 [OrchestrationRuntime](../../src/symposion/mas/runtime.py) 执行这条规则。

### 两个层次的 Runtime

[单 Agent Runtime](../../src/symposion/agent/runtime.py) 处理一次发言里的步骤，例如 Search → Read → Answer。[MAS Runtime](../../src/symposion/mas/runtime.py) 管理一场讨论里的多个私有 Session，每次调用 run_round 执行一轮。_execute_stage 连接这两个层次，负责单个发言者的阅读、立场修订提案、对话行为、回答和计量。

调度器本身是 Python 程序。它没有增加模型请求。Chair 选择争点和进展评估仍是独立操作，分别由对应拓扑决定何时调用。

### 一轮如何执行

```mermaid
flowchart TD
    A[Topology chooses stage and routes] --> B[Freeze prior messages and current assignments]
    B --> C[Build every AgentContext]
    C -->|Invalid route| D[Abort before speaker calls]
    C -->|Valid| E[Run speakers in roster order]
    E --> F[Collect results and candidate messages]
    F --> G{All speakers succeeded?}
    G -->|Yes| H[Commit private turns and publish routed messages]
    G -->|No| I[Keep partial results and block next round]
```

这里的同步指双方从同一份历史中取消息。程序按名单顺序执行。即使第二位发言者更晚开始，第一位刚生成的内容也不会出现在它的 Inbox 中。

| 数据 | 用途 |
| --- | --- |
| `RoundResult.contexts` | 每位发言者执行前已经确定的输入 |
| `RoundResult.results` | 单人回答、错误、私有分析及成本，供调度和审计使用 |
| `RoundResult.messages` | 按名单排列的候选公开发言。失败或无需投递时对应位置为 None |
| `runtime.completed` | 已通过整轮检查、允许后续路由的发言。Chair 任务单独随本轮传入 |
| `runtime.next_round` | 下一次执行使用的轮次编号，从 1 开始，仅在整轮成功后递增 |

**例子**　第一轮双方都成功。第二轮 Epictetus 遇到网络错误，Epicurus 成功。此时第二轮 results 仍有两项，messages 中保留 Epicurus 的候选发言。completed 只有第一轮的两条消息。next_round 停在 2，同一 Runtime 拒绝继续执行。双方的私有 Session 都只保留第一轮的 Turn。已发生的模型调用仍计入成本。去中心化策略也跳过这一轮的立场提交和进展评估。

### 02.6.5.4 · 私有 Turn 与公共 Round 的提交边界

[Session.prepare_turn](../../src/symposion/agent/session.py) 使用已提交的历史生成候选 Turn。单独调用 Session.ask 或 run_stage 时，成功后立即调用 commit_turn。通过 run_round 组织辩论时，所有发言者都先交出候选结果，固定开场回放也走同一条路径。

当所有发言者都成功且候选消息通过校验后，_commit_round 向每个私有 Session 追加一次 Turn，把需要投递的消息加入 completed，再推进 next_round。即使无人接收消息，独立发言和自我质疑也会提交私有历史。若追加中断，运行时会恢复各自的历史长度、已发布消息和轮次编号，并阻止继续执行。

每个 Session 只负责内存中的发言历史。对于命名辩论，[_commit_round](../../src/symposion/mas/runtime.py) 还要在发布前通过 [RoundCheckpoint](../../src/symposion/mas/persistence/checkpoint.py) 把本轮发言、投递记录、协调状态和派生记忆写入同一个 SQLite 事务。写入失败时撤销本轮追加。[重启恢复](../../src/symposion/mas/persistence/restoration.py) 从上次成功提交的位置继续。

### 哪些决定仍由拓扑负责

| 入口 | 调度策略 |
| --- | --- |
| [independent](../../src/symposion/mas/topology/independent.py) | 默认只收集开场，无收件人。`--matched-rounds` 增加一轮私有自我质疑 |
| [centralized](../../src/symposion/mas/topology/centralized.py) | 开场只交给 Chair。主持成功后将两份任务交给第二轮，回答直接返回用户 |
| [hybrid](../../src/symposion/mas/topology/hybrid.py) | 开场交给 Chair 和对方，第二轮结合主持任务与同行完整论证 |
| [decentralized](../../src/symposion/mas/topology/decentralized.py) | 指定对方为收件人。选择固定阶段或自主回应。按配置生成候选立场和停止决定，与本轮一起提交 |

### 如何验证

阅读 [Runtime 测试](../../tests/mas/test_orchestration_runtime.py)，重点对照第二轮失败时的 batch.messages 与 runtime.completed。再看 [Chair 测试](../../tests/mas/topology/test_centralized.py) 中被篡改的第二份任务，观察它为什么可以在任何回应请求发出前阻止整批投递。

```sh
PYTHONPATH=src python -m unittest tests.mas.test_orchestration_runtime tests.mas.topology.test_centralized
```

---

消息 ID 能指向一份发言。要区分反驳的是原文、前提还是推论，需要[论证图](argumentation.md#design-rationale)。
