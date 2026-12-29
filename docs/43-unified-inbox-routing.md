# 02.4.4.2 · Unified Inbox & Message Routing

上一节解决了如何表示发言与任务。这一节解决另一个问题。假设开场和主持任务都保存在同一份记录中，如何保证 Epictetus 只能读到分配给自己的片段？

## 从已完成消息构造 Inbox

[build_inbox](../src/symposion/mas/communication/messages.py) 是一个确定性函数。每次调用都从已完成消息中生成一个只读元组。读取不会删除消息，调换输入顺序也不会改变输出顺序。

```python
inbox = build_inbox("epictetus", snapshot, round_id=2, topology="centralized")
```

- **轮次** 决定哪些消息已可用。只取消息轮次严格小于请求轮次的记录，按轮次和消息 ID 排序。
- **地址** 决定哪些消息属于这个收件人。同一份记录可以为不同角色生成不同的 Inbox。
- **拓扑** 决定哪些通信关系合法。即使地址匹配，违反拓扑的消息也会触发错误。重复消息 ID 同样会被拒绝。

## 用同一对哲学家对照两种拓扑

| 第二轮开始前 | decentralized | centralized |
| --- | --- | --- |
| Chair | 不参与 | 两位哲学家的公开开场 |
| Epictetus | Epicurus 的完整开场 | 1-chair-epictetus |
| Epicurus | Epictetus 的完整开场 | 1-chair-epicurus |

[去中心化流程](../src/symposion/mas/topology/decentralized.py) 在一轮中只读上一批已完成消息。双方都成功后才发布本轮结果。回应必须指向有权访问的目标，结构化引用还要通过节点校验。

[中心化流程](../src/symposion/mas/topology/centralized.py) 在第一轮结束后分两次构造快照。先用两个开场生成 Chair 的 Inbox。Chair 选好任务后，再将任务加入开场快照，分别生成两位哲学家的 Inbox。两次读取都用第二轮作为可见性边界，任务记在产生它的第一轮。

路由器利用完整快照核对来源消息、节点、逐字摘录及收件人参会记录。哲学家仅获得自己的一份任务。如果第二份任务被篡改，第一位哲学家也不会提前开始回应。已经完成的开场和主持调用仍有成本。

## 路由与模型输入的边界

本节最初只解决了任务投递。现在 [run_round](../src/symposion/mas/runtime.py) 通过 [MemoryAccess.inbox](../src/symposion/mas/memory/ownership.py) 调用路由器，为每位发言者构造 [AgentContext](44-agent-context.md)。[Hybrid](47-hybrid-debate.md) 允许来自同一开场的主持任务与同行消息同时进入收件箱。

复习可从 [路由测试](../tests/mas/communication/test_message_routing.py) 的乱序快照开始。先预测每个收件人的结果，再看 [中心化集成测试](../tests/mas/topology/test_centralized.py) 如何核对实际发给模型的内容。
