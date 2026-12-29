# 02.4.4.3 · Agent Context

## 为什么收件箱还不够

假设用户问「一个有德性的人终身受苦，仍可能幸福吗？」。第二轮，Chair 要求 Epictetus 检查 Epicurus 某个前提的适用范围。这两个问题的作者与用途不同。

02.4.4.2 已经能正确投递任务，但旧的 `_chair_prompt` 把原问题、主持指令和摘录拼成了一个字符串，再传给 `Session.ask`。由于 `execute_turn` 最后返回 `Turn(question, answer)`，整段字符串都会成为历史中的用户发言。若随后继续对话，模型就可能把主持人的指令当成用户说过的话。

现在 [AgentContext](../src/symposion/mas/communication/context.py) 保存一位哲学家在一次发言中使用的固定输入。下面的 inbox 已经由路由器筛选。

```python
context = AgentContext(
    question=question,
    agent_id="epictetus",
    round_id=2,
    stage="response",
    inbox=inbox,
)
```

## 从收件到保存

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

[_execute_stage](../src/symposion/mas/runtime.py) 在调用私有阅读或立场修订之前先核对收件人。AgentContext 固定收件快照，拒绝同轮及未来消息。消息的来源真实性和拓扑权限仍由 [build_inbox](../src/symposion/mas/communication/messages.py) 校验。手工创建 AgentContext 无法替代这一步。

## LLM 每一步看见什么

[build_request](../src/symposion/agent/turn_request.py) 从 State 取得原始 question，核对它与 AgentContext 一致，再写入 round_id 和 stage。模型收到的其他字段取决于可见消息。

- **开场** 没有同行目标或主持任务。
- **同行回应** 收到 inbox 和 target_message_id。结构化回答中的 target_refs 指向获准引用的同行论证节点或推理。
- **Centralized 回应** 收到 `chair_assignment` 和 `chair_question`。前者带有来源消息、节点和逐字摘录，后者由 challenge 对应的固定模板生成。哲学家看不到对方的完整论证图，因而使用空的 `target_refs`。
- **[Hybrid 回应](47-hybrid-debate.md)** 同时收到完整的同行论证和对应的主持任务。[DebateResponse](../src/symposion/mas/communication/response.py) 省略任务中的重复摘录，并要求 `target_refs` 只指向主持人选定的节点。

同一 Turn 的任务和收件快照在搜索、阅读与回答修正时保持不变。来源节点标明讨论对象，引用原著仍须在本轮读取。提交时 `Turn` 保存原问题和实际回答。后续回答可见的历史和记忆由[上下文预算](cli-reference.md#debate-memory)决定。

## 如何复习

运行 `PYTHONPATH=src python -m unittest tests.mas.communication.test_agent_context`。重点阅读 [重试与历史测试](../tests/mas/communication/test_agent_context.py)。模拟模型先错误填写 target_refs，修正成功后再问一个新问题。比较修正请求和下一轮请求中的用户消息，就能看出哪些信息只属于当轮。
