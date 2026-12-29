# 02.4.4.4 · Shared Orchestration Runtime

前面三节统一了消息、投递和发言上下文。还有一个问题留在三种拓扑的循环里。如果第一位哲学家成功、第二位失败，第一位的发言是否应该进入下一轮？

Symposion 保留它供用户查看和核算成本，同时禁止下一轮使用这一批消息。现在四种拓扑都由 [OrchestrationRuntime](../src/symposion/mas/runtime.py) 执行这条规则。

## 两个层次的 Runtime

[单 Agent Runtime](../src/symposion/agent/runtime.py) 处理一次发言里的步骤，例如 Search → Read → Answer。[MAS Runtime](../src/symposion/mas/runtime.py) 管理一场讨论里的多个私有 Session，每次调用 run_round 执行一轮。_execute_stage 连接这两个层次，负责单个发言者的阅读、立场修订提案、对话行为、回答和计量。

调度器本身是 Python 程序。它没有增加模型请求。Chair 选择争点和进展评估仍是独立操作，分别由对应拓扑决定何时调用。

## 一轮如何执行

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

## 02.6.5.4 · 私有 Turn 与公共 Round 的提交边界

[Session.prepare_turn](../src/symposion/agent/session.py) 使用已提交的历史生成候选 Turn。单独调用 Session.ask 或 run_stage 时，成功后立即调用 commit_turn。通过 run_round 组织辩论时，所有发言者都先交出候选结果，固定开场回放也走同一条路径。

当所有发言者都成功且候选消息通过校验后，_commit_round 向每个私有 Session 追加一次 Turn，把需要投递的消息加入 completed，再推进 next_round。即使无人接收消息，独立发言和自我质疑也会提交私有历史。若追加中断，运行时会恢复各自的历史长度、已发布消息和轮次编号，并阻止继续执行。

每个 Session 只负责内存中的发言历史。对于命名辩论，[_commit_round](../src/symposion/mas/runtime.py) 还要在发布前通过 [RoundCheckpoint](../src/symposion/mas/persistence/checkpoint.py) 把本轮发言、投递记录、协调状态和派生记忆写入同一个 SQLite 事务。写入失败时撤销本轮追加。[重启恢复](../src/symposion/mas/persistence/restoration.py) 从上次成功提交的位置继续。

## 哪些决定仍由拓扑负责

| 入口 | 调度策略 |
| --- | --- |
| [independent](../src/symposion/mas/topology/independent.py) | 默认只收集开场，无收件人。`--matched-rounds` 增加一轮私有自我质疑 |
| [centralized](../src/symposion/mas/topology/centralized.py) | 开场只交给 Chair。主持成功后将两份任务交给第二轮，回答直接返回用户 |
| [hybrid](../src/symposion/mas/topology/hybrid.py) | 开场交给 Chair 和对方，第二轮结合主持任务与同行完整论证 |
| [decentralized](../src/symposion/mas/topology/decentralized.py) | 指定对方为收件人。选择固定阶段或自主回应。按配置生成候选立场和停止决定，与本轮一起提交 |

## 如何验证

阅读 [Runtime 测试](../tests/mas/test_orchestration_runtime.py)，重点对照第二轮失败时的 batch.messages 与 runtime.completed。再看 [Chair 测试](../tests/mas/topology/test_centralized.py) 中被篡改的第二份任务，观察它为什么可以在任何回应请求发出前阻止整批投递。

```sh
PYTHONPATH=src python -m unittest tests.mas.test_orchestration_runtime tests.mas.topology.test_centralized
```
