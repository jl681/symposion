[学习目录](README.md) · [上一课](01-agent-loop.md)

# 01.2 · 从 Scripted Policy 到 LLM Policy

先想一个问题。把密尔的回答从固定文本换成模型生成后，模型究竟获得了哪些决定权？

在仓库根目录运行 `python3 -m unittest -v tests.agent.test_llm_policy`，检查第一次请求暴露的工具。对照 [policy.py](../src/symposion/cli/policy.py) 中的 build_request 和 [runtime.py](../src/symposion/agent/runtime.py) 中的 run 阅读。

## 1. 一次决策如何穿过系统

~~~mermaid
sequenceDiagram
    participant R as Runtime
    participant P as Policy
    participant M as Model
    R->>P: State(question, observations=())
    P->>M: Instructions + question + read schema
    M-->>P: read(passage_id)
    P-->>R: Read
    R->>R: Validate ID and read local text
    R->>P: State(question, observations=(excerpt,))
    P->>M: Instructions + question + excerpt + both schemas
    M-->>P: answer(clarification, interpretation, application, citation)
    P-->>R: Answer
    R->>R: Validate citation and return
~~~

图中是一条成功路径。模型通过 Function Calling 返回函数名和 JSON 参数。parse_action 将参数转换为 Python 对象。真正查表的是 run，模型没有直接访问本地文件的权限。answer 也被设计成一个工具，调用它表示请求结束本轮讨论。

## 2. 三种约束各自解决什么问题

| 位置 | 例子 | 能保证什么 |
| --- | --- | --- |
| System Prompt | 区分密尔的观点与当代应用 | 描述期望行为，仍可能被模型误解 |
| Tool Schema | strict、必填字段、citation 枚举 | 在支持该功能的模型上约束参数结构和候选值 |
| Runtime | 校验阅读记录、限制三步 | 即使策略有错误，也能拒绝未读引用和无限循环 |

`build_request` 将 `tool_choice` 设为 `required`、`parallel_tool_calls` 设为 `false`，声明严格参数结构。[模型适配器](06-model-adapter.md) 按服务商调整这些字段。这条单段查阅路径要求每次返回一个完整动作，最终由 [parse_action](../src/symposion/agent/policy.py) 检查。参见 [OpenAI Function Calling](https://developers.openai.com/api/docs/guides/function-calling/)。

**第一步有多少自由度？** 只有 read 可用，且候选段落只有一条，因此第一步已经确定。读完后可以再读或回答，重复读取仍消耗步数。模型主要决定追问、诠释和应用的内容。clarification 会随最终答案返回，尚未实现等待用户回复。

## 3. State 与 Context 有什么区别？

State 是程序保存的运行状态。Context 是某次请求实际交给模型的信息，还包括指令和可选工具。这里每次都从 State 重建一个独立请求，之前的查阅结果作为 observations 传入。没有续接上一轮 API 消息，也没有使用服务端会话。

试读 [test_llm_policy.py](../tests/agent/test_llm_policy.py) 的第一个测试。它模拟两次模型返回，检查第一次请求不包含原文、第二次包含正确的原文。[Agent Context 测试](../tests/mas/communication/test_agent_context.py) 用相同思路检查辩论中发言者实际收到的消息。

## 4. 真实调用

请先按[模型适配与项目密钥](06-model-adapter.md)配置服务商。默认使用 DeepSeek。

~~~bash
symposion policy --live '如果守约会伤害无辜的人，我还应该守约吗？'
~~~

这会向所选服务商发送问题和后续查阅的材料，最多请求三次，可能产生费用。问题可以更换，但材料仍只有《功利主义》第二章的一段。不要把模型对其他主题的推演当成密尔的原话。

## 5. 自测

假设模型第一次就返回字段齐全的 answer，且引用 ID 真实存在。跳过了哪些环节？系统会接受吗？

<details>
<summary>展开答案</summary>

正常的第一次请求没有提供 answer 工具。即使模拟一个绕过工具列表的返回值，parse_action 能识别 Answer，但 run 检查到当前阅读记录为空，会抛出 Unread citation。结构合法、实际读过、原文支持结论是三个独立的问题。

</details>

[下一课](03-knowledge-retrieval.md)换用包含三个段落的语料库，先观察哪些候选会出现在模型面前。
