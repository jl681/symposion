# 01.4.1 · Multi-turn Conversation

[学习目录](README.md) · [会话](../src/symposion/agent/session.py) · [请求构造](../src/symposion/agent/turn_request.py) · [测试](../tests/agent/test_chat.py)

## 先观察第二轮

先[配置模型](configuration.md)，再运行 `symposion chat --live --trace`。每轮会产生 API 调用，可能产生费用。第一轮问「确信观点错误就可以压制它吗？」第二轮追问「如果它确实是错的呢？」。第二个问题中的「它」需要借助上一轮理解。

找到第二次 Step 1 之前的 messages。你应看到四条消息。

| Role | 内容 |
| --- | --- |
| system | 工具规则和历史的用途 |
| user | 上一轮原始问题 |
| assistant | 上一轮已验证的回答，含引用 ID 和可为空的追问字段 |
| user | 当前问题和本轮 State，搜索、阅读记录为空，预算恢复到 6 |

每次请求都重新构造上下文。上一轮的引用 ID 可以帮助模型理解讨论对象，但不能直接充当本轮引用。必须在本轮重新发现和读取段落。这个选择有额外检索成本，优点是引用检查仍能完全依据当前 State 完成。

## 两个循环

~~~mermaid
flowchart TD
    A[Session] --> B[User input]
    B --> C[Freeze completed turns]
    C --> D[Fresh State]
    subgraph Agent Loop
        D --> E[Build messages and tools]
        E --> F[Select action]
        F -->|Search or read| G[Update current state]
        G --> E
        F -->|Answer| H[Validate citations]
    end
    H -->|Success| I[Append turn]
    I --> B
    H -->|Failure| B
~~~

- **Message** 是送给模型的一条带角色的消息。当前实现直接用 role 和 content 字典。
- **Turn** 是一次用户提问和一次通过校验的 Answer。一次 Turn 内可以有多次模型决策。
- **Session** 是内存中的已完成 Turn 列表。Session.ask 把历史快照交给 execute_turn，成功返回后才追加记录。
- **State** 仍由 runtime.run 每轮创建。历史里不保存工具预览、检索轨迹或完整原文。

## 自己试一次

~~~bash
symposion chat --live --trace
~~~

先问「密尔为什么反对压制异议？」，再问「如果它确实是错的呢？」。接着执行 /history 检查两轮回答。用 /reset 清空历史，再问相同的第二个问题，观察模型对「它」的理解是否改变。模型也可能自行猜测指代对象，因此应同时查看 --trace 中的请求。

/exit、Ctrl+D 或 Ctrl+C 退出。退出后会话历史消失。每轮最多执行六个动作，默认情况下完整历史会随本轮每次请求发送给所选模型服务，可能产生费用。--trace 会把历史和检索内容打印到终端。[下一节](09-memory.md)介绍滑动窗口。

**自测**：第二轮模型第一步直接提交上一轮引用，哪两层能阻止它？工具列表此时只提供 search。即使绕过列表，Runtime 仍会因本轮尚未阅读该段落而拒绝。失败的轮次不会进入下一次请求。

## 源码精读：一次追问穿过了哪些函数？

先读 [session.py 的 Session.ask](../src/symposion/agent/session.py)，再跳到 [dialogue.py 的 execute_turn](../src/symposion/agent/dialogue.py)。这两个函数连接了两个不同的时间尺度。一次 ask 对应一次用户提问，一次 decide 对应一次工具选择。

### 从外到内看调用顺序

~~~mermaid
sequenceDiagram
    participant C as chat.main
    participant S as Session.ask
    participant D as execute_turn
    participant R as runtime.run
    participant P as decide
    C->>S: question, corpus, client
    S->>S: prepare_turn selects history
    S->>D: question + snapshot of completed turns
    D->>R: question, decide, corpus, max_steps=6
    loop One decision per step
        R->>P: Current State
        P->>P: build_request with history
        P-->>R: Search, Read or Answer
        R->>R: Execute tool or validate answer
    end
    R-->>D: Final State, Answer
    D-->>S: Turn
    S->>S: commit_turn appends the accepted Turn
    S-->>C: Answer
~~~

| 阅读位置 | 重点 |
| --- | --- |
| [chat.main](../src/symposion/cli/chat.py) | setup 只执行一次。循环内的普通输入交给 ask，斜杠命令在本地处理。 |
| [Session.prepare_turn](../src/symposion/agent/session.py) | 调用 [select_history](../src/symposion/agent/history.py)，固定本轮可见的历史和顺序。执行成功后由 `Session.ask` 调用 `commit_turn` 保存。 |
| [execute_turn](../src/symposion/agent/dialogue.py) | 内层 decide 通过闭包读取 history 和 client。run 每步只传入当前 State。 |
| [build_request](../src/symposion/agent/turn_request.py) | 历史决定前面的消息，本轮状态决定最后一条消息、剩余预算和工具枚举。 |
| [runtime.run](../src/symposion/agent/runtime.py) | 每次调用初始化新 State，执行动作并校验引用。成功后返回 State 和 Answer。 |

### 哪些对象会变化？

一次追问开始时，假设 turns 为 [T1]。转换成元组后，history 是 (T1,)。这是浅快照，复用同一个 Turn 对象。Turn 和 Answer 都是冻结的数据类，引用 ID 也保存在元组里。当前问题只在本轮 State 中出现，避免把它重复写入前文。

第二轮的一种可能轨迹如下。表中 P2、P3 均指《论自由》第二章。

| 进入决策时 | history | searches | observations | steps_left | 决策 |
| --- | --- | --- | --- | ---: | --- |
| Step 1 | T1 | 空 | 空 | 6 | Search(opinion) |
| Step 2 | T1 | 命中 P2、P3 | 空 | 5 | Read(P2) |
| Step 3 | T1 | 命中 P2、P3 | P2 | 4 | Answer，引用 P2 |

三次请求都有四条消息。单轮内的工具结果进入最后一条消息的 JSON，消息数保持不变，内容长度会变化。第一次回答里的 P3 仍可见，但不在第二轮的可引用 ID 中。

### 为什么只把 Turn 写入对话历史？

`runtime.run` 返回最终 State 和 Answer。`execute_turn` 可以用最终 State 做[目标检查](28-task-intent.md)，但传回会话的只有 `Turn(question, answer)`。下轮能看到历史里的引用 ID，不会重复发送旧预览和原文。要再引用同一段，仍需重新搜索和读取。

### 用测试复习

运行 `python -m unittest -v tests.agent.test_chat`，对照 [测试源码](../tests/agent/test_chat.py)。观察每步传入模型的请求、越权引用失败后的历史长度，以及 /reset 后请求中的消息数。离线测试使用模拟模型响应，能展示上下文如何组装，无法凭此证明真实模型理解了代词。
