# 多轮对话与短期记忆

[学习目录](../README.md) · [单次发言的架构](../architecture/single-agent.md) · [练习](#exercises)

追问「如果它确实是错的呢？」时，模型需要上一轮帮它理解「它」，同时还得重新取得本轮的引用依据。先跟踪完整会话，再缩短窗口，分别核对历史记录和实际模型请求。

| 原篇 | 主题 | 自测 |
| --- | --- | --- |
| 08 | [01.4.1 · 多轮对话](#multi-turn-conversation) | 哪些信息跨轮保留，哪些权限需要重新获得？ |
| 09 | [01.4.2 · 短期记忆与上下文管理](#history-window) | 为什么 /history 有六轮，模型却只能看到三轮历史？ |

## Multi-turn conversation

[会话](../../src/symposion/agent/session.py) · [请求构造](../../src/symposion/agent/turn_request.py) · [测试](../../tests/agent/test_chat.py)

### 先观察第二轮

先[配置模型](../guides/configuration.md)，再运行 `symposion chat --live --trace`。每轮会产生 API 调用，可能产生费用。第一轮问「确信观点错误就可以压制它吗？」第二轮追问「如果它确实是错的呢？」。第二个问题中的「它」需要借助上一轮理解。

找到第二次 Step 1 之前的 messages。你应看到四条消息。

| Role | 内容 |
| --- | --- |
| system | 工具规则和历史的用途 |
| user | 上一轮原始问题 |
| assistant | 上一轮已验证的回答，含引用 ID 和可为空的追问字段 |
| user | 当前问题和本轮 State，搜索、阅读记录为空，预算恢复到 6 |

每次请求都重新构造上下文。上一轮的引用 ID 可以帮助模型理解讨论对象，但不能直接充当本轮引用。必须在本轮重新发现和读取段落。这个选择有额外检索成本，优点是引用检查仍能完全依据当前 State 完成。

### 两个循环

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

### 自己试一次

~~~bash
symposion chat --live --trace
~~~

先问「密尔为什么反对压制异议？」，再问「如果它确实是错的呢？」。接着执行 /history 检查两轮回答。用 /reset 清空历史，再问相同的第二个问题，观察模型对「它」的理解是否改变。模型也可能自行猜测指代对象，因此应同时查看 --trace 中的请求。

/exit、Ctrl+D 或 Ctrl+C 退出。退出后会话历史消失。每轮最多执行六个动作，默认情况下完整历史会随本轮每次请求发送给所选模型服务，可能产生费用。--trace 会把历史和检索内容打印到终端。[下一节](#history-window)介绍滑动窗口。

**自测**：第二轮模型第一步直接提交上一轮引用，哪两层能阻止它？工具列表此时只提供 search。即使绕过列表，Runtime 仍会因本轮尚未阅读该段落而拒绝。失败的轮次不会进入下一次请求。

### 源码精读：一次追问穿过了哪些函数？

先读 [session.py 的 Session.ask](../../src/symposion/agent/session.py)，再跳到 [dialogue.py 的 execute_turn](../../src/symposion/agent/dialogue.py)。这两个函数连接了两个不同的时间尺度。一次 ask 对应一次用户提问，一次 decide 对应一次工具选择。

#### 从外到内看调用顺序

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
| [chat.main](../../src/symposion/cli/chat.py) | setup 只执行一次。循环内的普通输入交给 ask，斜杠命令在本地处理。 |
| [Session.prepare_turn](../../src/symposion/agent/session.py) | 调用 [select_history](../../src/symposion/agent/history.py)，固定本轮可见的历史和顺序。执行成功后由 `Session.ask` 调用 `commit_turn` 保存。 |
| [execute_turn](../../src/symposion/agent/dialogue.py) | 内层 decide 通过闭包读取 history 和 client。run 每步只传入当前 State。 |
| [build_request](../../src/symposion/agent/turn_request.py) | 历史决定前面的消息，本轮状态决定最后一条消息、剩余预算和工具枚举。 |
| [runtime.run](../../src/symposion/agent/runtime.py) | 每次调用初始化新 State，执行动作并校验引用。成功后返回 State 和 Answer。 |

#### 哪些对象会变化？

一次追问开始时，假设 turns 为 [T1]。转换成元组后，history 是 (T1,)。这是浅快照，复用同一个 Turn 对象。Turn 和 Answer 都是冻结的数据类，引用 ID 也保存在元组里。当前问题只在本轮 State 中出现，避免把它重复写入前文。

第二轮的一种可能轨迹如下。表中 P2、P3 均指《论自由》第二章。

| 进入决策时 | history | searches | observations | steps_left | 决策 |
| --- | --- | --- | --- | ---: | --- |
| Step 1 | T1 | 空 | 空 | 6 | Search(opinion) |
| Step 2 | T1 | 命中 P2、P3 | 空 | 5 | Read(P2) |
| Step 3 | T1 | 命中 P2、P3 | P2 | 4 | Answer，引用 P2 |

三次请求都有四条消息。单轮内的工具结果进入最后一条消息的 JSON，消息数保持不变，内容长度会变化。第一次回答里的 P3 仍可见，但不在第二轮的可引用 ID 中。

#### 为什么只把 Turn 写入对话历史？

`runtime.run` 返回最终 State 和 Answer。`execute_turn` 可以用最终 State 做[目标检查](tool-execution.md#task-intent)，但传回会话的只有 `Turn(question, answer)`。下轮能看到历史里的引用 ID，不会重复发送旧预览和原文。要再引用同一段，仍需重新搜索和读取。

#### 用测试复习

运行 `python -m unittest -v tests.agent.test_chat`，对照 [测试源码](../../tests/agent/test_chat.py)。观察每步传入模型的请求、越权引用失败后的历史长度，以及 /reset 后请求中的消息数。离线测试使用模拟模型响应，能展示上下文如何组装，无法凭此证明真实模型理解了代词。

## History window

[选择历史](../../src/symposion/agent/history.py) · [会话](../../src/symposion/agent/session.py) · [组装请求](../../src/symposion/agent/turn_request.py) · [测试](../../tests/agent/test_chat.py)

### 同一个 Session，两个视角

假设已经完成五轮，用户正在问第六个问题。窗口大小为 3 时，先在纸上写出模型收到的消息，再对照下面的图。

~~~mermaid
flowchart LR
    S["Session.turns (T1–T5)"] --> H["/history (T1–T5)"]
    S --> M["select_history(K=3)"]
    M --> P["Snapshot (T3–T5)"]
    P --> B[build_request]
    C["Current State (Q6)"] --> B
    B --> L[LLM]
~~~

1. **存储**。Session.turns 记录所有成功完成的问答。当前问题还没有答案，因此窗口中没有 T6。
2. **选择**。Session.prepare_turn 在进入 Agent Loop 前调用一次 select_history。None 表示完整历史，正整数 K 表示取最后 K 个 Turn。切片保留时间顺序，历史少于 K 轮时全部保留。拒绝 K=0 很重要，Python 的 turns[-0:] 会取出全部历史。
3. **构造请求**。每次 decide 使用同一份历史元组，搭配不断更新的 State。这里有 1 条 system 消息、3 对 user/assistant 消息、1 条当前状态消息，共 8 条。工具定义单独传递。引用仍须来自本轮已读原文。
4. **写回**。成功得到 Answer 后追加 T6。此时 /history 有六轮；下一次 ask 将选取 T4–T6。失败不移动窗口。/reset 清空记录并保留策略。退出后历史消失。要复习命名对话的持久化，请到 [Agent Memory Lab](../archive/agent-memory-lab.md)。

### 六轮对照实验

运行 `python -m unittest -v tests.agent.test_chat.ChatTests.test_six_turn_context_experiment`。测试使用模拟模型响应，逐一检查第六轮 Search、Read、Answer 三次请求的历史及完整 Session。本地测试可直接复现窗口如何淘汰旧记录。交互式 `symposion chat` 需要 `--live`，轮数由用户决定。

假设前五轮都成功，第六轮开始时 `--trace` 会按以下格式显示选择范围。编号从 1 开始，范围包含两端。

~~~text
Memory: full | completed: 5 | selected: 1-5 | omitted: 0
Memory: window(3) | completed: 5 | selected: 3-5 | omitted: 2
Memory: window(5) | completed: 5 | selected: 1-5 | omitted: 0
~~~

要观察真实模型，分别启动三个新会话，保持模型和语料一致。每个命令都会调用 API，可能产生费用。Trace 会显示选中的历史和原文，请注意终端隐私。

~~~sh
symposion chat --live --trace
symposion chat --live --window-size 3 --trace
symposion chat --live --window-size 5 --trace
~~~

依次输入以下问题。

~~~text
我把自由定义为完全不受外部干涉，称它为“蓝松定义”。Mill 会同意吗？
Mill 如何解释伤害原则？
他如何看待言论自由？
宗教自由有什么价值？
社会舆论也会压迫个人吗？
我第一轮给自由下了什么定义，取了什么名字？请结合 Mill 的原文评价。若无法确定，请明确说明。
/history
~~~

先检查第六轮请求中是否出现“蓝松定义”。若 T3–T5 复述过这个词，即使 T1 已被排除，模型仍可能看到它。窗口只能控制直接选中的消息，无法保证信息彻底消失。再分别记录模型是否准确复述、缺少依据时是否猜测、引用原文是否支持评价。

### 成本与边界

默认发送完整历史。设置 `--window-size K` 后仅发送最近 K 轮。若每轮平均长度和模型调用次数固定，N 轮完整历史累计重复发送的轮次数与 N(N−1)/2 成正比。窗口策略每次最多重发 K 轮，代价是早期定义可能被遗漏。

服务返回 usage 时，Trace 逐次打印 Token usage。可将第六轮所有调用的 prompt_tokens 相加，比较实际输入量。它包含工具、原文和系统指令等，不能直接当作历史的成本。不同检索路径也会影响结果。窗口按轮数计量，单轮仍可能过长，Session 占用的内存也会继续增长。

## Exercises

Run from the repository root after [CLI setup](../guides/cli-reference.md#quick-start). Commands with `--live` send data to the configured provider and may incur charges.

### Session history

Run `symposion chat --live --window-size 1 --trace`. Ask two related questions and compare the first request of each turn.
The follow-up includes the last answer but starts with no passages read.
Try the [six-turn window exercise](#history-window) to see earlier turns drop out of the request.
For saved chat history, extraction and E5, continue in [Agent Memory Lab](../archive/agent-memory-lab.md).

---

继续研究[工具权限和错误恢复](tool-execution.md#tool-registry)，或对照[辩论记忆](../architecture/memory.md#remembering-a-debate)的保存边界。
