# 从一次阅读到一份回答：Agent Loop 与 LLM Policy

[学习目录](../README.md) · [单次发言的架构](../architecture/single-agent.md) · [练习](#exercises)

让密尔读完一段原著后，如果系统立刻停止，用户就收不到回答。沿着一次 `Read` 和一次 `Answer`，分别看 Runtime 如何更新状态、Policy 如何选动作，以及请求如何送到模型。先用离线测试观察循环，再决定是否[配置服务商](../guides/configuration.md#model-configuration)做真实调用。

| 原篇 | 主题 | 自测 |
| --- | --- | --- |
| 01 | [01.1 · 单个 Agent 如何执行](#agent-loop) | 为什么读完一段著作还需要一次决策？ |
| 02 | [01.2 · 从脚本到 LLM Policy](#llm-policy) | 哪些决定由模型做出，哪些由 Runtime 限制？ |
| 06 | [01.3.5 · 模型适配与项目密钥](#model-adapter) | 切换模型时，哪些参数由适配器负责？ |

## Agent loop

**读代码时先找两个位置。谁决定下一步？谁执行这个决定？** [runtime.run](../../src/symposion/agent/runtime.py) 把当前 State 传给 `decide`，再按返回的 Action 找到已注册的工具，调用它的校验和执行函数。下面先用测试中的固定动作观察这个循环。随后看 [CLI](../../src/symposion/cli/policy.py) 如何用模型实现 `decide`。

### 从角色提示到决策循环

给 LLM 一句「你是密尔」可以改变回答的视角。如果程序只调用一次模型并立即显示结果，执行路径完全由程序预先确定。要让模型根据查阅结果选择继续阅读或回答，就需要把反馈送回下一次决策。

~~~mermaid
flowchart TD
    Q[Question] --> S[State]
    S --> P[Policy]
    P --> A{Action}
    A -->|Read| R[Runtime looks up passage]
    R --> O[Observation]
    O --> S
    A -->|Answer| V[Runtime checks citation]
    V -->|Valid| F[Return answer]
    V -->|Invalid| X[Stop with error]
~~~

### 跟踪一次执行

用本地测试检查流程，无需 API Key。要观察模型实际选择的动作，可在[配置模型](../guides/configuration.md)后运行 `symposion policy --live`，这会产生 API 请求和费用。

~~~bash
python3 -m unittest -v tests.agent.test_agent tests.agent.test_llm_policy
~~~

问题是「如果履行一个真诚的承诺会造成伤害，这个承诺是否仍然具有道德约束力？」

| 时刻 | Policy 看见什么 | Policy 返回什么 | Runtime 做什么 |
| --- | --- | --- | --- |
| 初始化 | 尚未调用 | — | 用问题和空的 observations 创建 State |
| 第一次决策 | 问题，没有阅读记录 | Read(key) | 从 MILL 取出原文，创建 Observation 和新 State |
| 第二次决策 | 问题和一条阅读记录 | Answer(...) | 检查引用 ID 是否读过，返回状态和回答 |

本例的 [Read](../../src/symposion/agent/tools/read.py) 直接在 `MILL` 字典中查表，将正文和 ID 放进 `Observation`。换成[可检索语料库](knowledge-retrieval.md#agentic-retrieval)后，Read 还会检查该段是否已在本轮搜索中出现。

用公式记忆这个循环，动作是 aₜ = π(sₜ)，环境返回 oₜ = E(aₜ)，下一状态是 sₜ₊₁ = U(sₜ, aₜ, oₜ)。这里 π 对应 `decide`，E 对应查表，U 对应把阅读结果追加到新状态的过程。有效的 Answer 直接结束循环。

### 读懂回答中的证据边界

代码读取的是密尔[《功利主义》第二章](https://www.gutenberg.org/files/11224/11224-h/11224-h.htm)中关于行为与幸福关系的片段。回答需要区分三个层次。

| 层次 | 本例中的内容 |
| --- | --- |
| Textual claim | 原文把行为的正当性与其促进幸福的倾向联系起来 |
| Interpretation | 可以据此从行为对幸福的影响来评价行动 |
| Application | 在承诺案例中，比较履约造成的伤害与违约造成的信任损失 |

最后一步是教学示例中的推演。仅凭这段引文，无法判断两种损失哪一种更大。因此示例还追问「谁会受伤害？承诺能否重新协商？」

注意两个实现细节。第一，`clarification` 是最终回答里的字段，程序还不会暂停并等待用户回答。第二，运行时会验证引用是否读过，推论是否有充分依据仍需读者判断。

### 为什么读到了还会失败？

如果只有一个动作预算，第一次决策用来读原文后，循环就没有剩余步数提交答案。每次决策都占用一步，最终回答也计入预算。参见 `test_repeated_reads_are_bounded`。

### 用测试复习失败模式

打开 [test_agent.py](../../tests/agent/test_agent.py)，尝试解释每个测试为何需要单独存在。

| 测试 | 保护的行为 |
| --- | --- |
| test_read_then_answer | 两次决策可以完成一次查阅和回答 |
| test_corpus_membership_does_not_prove_access | 即使 ID 存在，当前运行没有读过也不能引用 |
| test_unknown_passage | 不存在的 ID 会被拒绝 |
| test_repeated_reads_are_bounded | 一直请求阅读的策略会耗尽预算并停止 |

**复习题**：如果策略读过真实段落，却在回答里曲解了原文，现有检查能发现吗？

<details>
<summary>展开答案</summary>

不能。Runtime 只验证引用 ID 出现在当前阅读记录中。判断原文是否支持结论还需要核对语义。在 [MAS 辩论](../multi-agent/deliberation.md#peer-understanding)中，同样要区分「收到过对方的消息」和「准确回应了对方的论证」。

</details>

### 继续阅读

- [ReAct](https://arxiv.org/abs/2210.03629) — 关注行动如何获取新信息，以及信息如何影响后续选择。可用运行时测试观察动作与反馈循环。
- [OpenAI Agents SDK](https://github.com/openai/openai-agents-python) — 对照 Agent、Runner 和 Tools 的分工，找出工具结果回到模型输入的位置。

## LLM policy

先想一个问题。把密尔的回答从固定文本换成模型生成后，模型究竟获得了哪些决定权？

在仓库根目录运行 `python3 -m unittest -v tests.agent.test_llm_policy`，检查第一次请求暴露的工具。对照 [policy.py](../../src/symposion/cli/policy.py) 中的 build_request 和 [runtime.py](../../src/symposion/agent/runtime.py) 中的 run 阅读。

### 1. 一次决策如何穿过系统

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

### 2. 三种约束各自解决什么问题

| 位置 | 例子 | 能保证什么 |
| --- | --- | --- |
| System Prompt | 区分密尔的观点与当代应用 | 描述期望行为，仍可能被模型误解 |
| Tool Schema | strict、必填字段、citation 枚举 | 在支持该功能的模型上约束参数结构和候选值 |
| Runtime | 校验阅读记录、限制三步 | 即使策略有错误，也能拒绝未读引用和无限循环 |

`build_request` 将 `tool_choice` 设为 `required`、`parallel_tool_calls` 设为 `false`，声明严格参数结构。[模型适配器](#model-adapter) 按服务商调整这些字段。这条单段查阅路径要求每次返回一个完整动作，最终由 [parse_action](../../src/symposion/agent/policy.py) 检查。参见 [OpenAI Function Calling](https://developers.openai.com/api/docs/guides/function-calling/)。

**第一步有多少自由度？** 只有 read 可用，且候选段落只有一条，因此第一步已经确定。读完后可以再读或回答，重复读取仍消耗步数。模型主要决定追问、诠释和应用的内容。clarification 会随最终答案返回，尚未实现等待用户回复。

### 3. State 与 Context 有什么区别？

State 是程序保存的运行状态。Context 是某次请求实际交给模型的信息，还包括指令和可选工具。这里每次都从 State 重建一个独立请求，之前的查阅结果作为 observations 传入。没有续接上一轮 API 消息，也没有使用服务端会话。

试读 [test_llm_policy.py](../../tests/agent/test_llm_policy.py) 的第一个测试。它模拟两次模型返回，检查第一次请求不包含原文、第二次包含正确的原文。[Agent Context 测试](../../tests/mas/communication/test_agent_context.py) 用相同思路检查辩论中发言者实际收到的消息。

### 4. 真实调用

请先按[模型适配与项目密钥](#model-adapter)配置服务商。默认使用 DeepSeek。

~~~bash
symposion policy --live '如果守约会伤害无辜的人，我还应该守约吗？'
~~~

这会向所选服务商发送问题和后续查阅的材料，最多请求三次，可能产生费用。问题可以更换，但材料仍只有《功利主义》第二章的一段。不要把模型对其他主题的推演当成密尔的原话。

### 5. 自测

假设模型第一次就返回字段齐全的 answer，且引用 ID 真实存在。跳过了哪些环节？系统会接受吗？

<details>
<summary>展开答案</summary>

正常的第一次请求没有提供 answer 工具。即使模拟一个绕过工具列表的返回值，parse_action 能识别 Answer，但 run 检查到当前阅读记录为空，会抛出 Unread citation。结构合法、实际读过、原文支持结论是三个独立的问题。

</details>

## Model adapter

[适配器](../../src/symposion/models/client.py) · [隔离测试](../../tests/models/test_model_client.py)

各服务商的密钥来源与默认模型见[配置表](../guides/configuration.md#model-configuration)。用 DeepSeek 做一次对照，观察 `--model` 如何覆盖项目配置。

~~~bash
symposion policy --help
symposion run --live '我们有权压制错误的意见吗？'
symposion run --live --model deepseek-v4-pro '我们有权压制错误的意见吗？'
~~~

第一条仅显示参数。后两条各最多调用六次，问题和检索材料会发送至 DeepSeek，可能产生费用。若 data/processed/mill 存在，在线检索优先选用该目录，可通过 --directory 覆盖。

### 沿一次调用理解分工

[build_request](../../src/symposion/agent/turn_request.py) 组装工具和上下文 → ModelClient.prepare 适配参数 → complete 选择地址并附加认证 → [parse_action](../../src/symposion/agent/policy.py) 解析工具调用 → Runtime 执行。请求跟踪与实际请求复用 prepare，密钥只在 complete 内进入请求头。

本项目对 DeepSeek 使用 [Beta 接口](https://api-docs.deepseek.com/guides/tool_calls/)，关闭 thinking，移除 `parallel_tool_calls`。只有一个工具且要求调用时，显式指定其名称。MiniMax 适配器移除 `parallel_tool_calls`、`tool_choice` 和函数的 `strict` 字段，用系统提示要求一次调用一个工具。OpenAI 保留原有工具参数。

普通 `run` 和 `chat` 收到多次同类 search 或 read 时只执行第一个，收到结果后重新决策。混合调用、多个 answer 和截断响应会被拒绝。辩论中的[批量执行规则](tool-execution.md#tool-registry)另有约束。`--trace` 可查看 `finish_reason` 和调用数量。比较模型时，先固定语料版本、问题、预算和工具集合，再比较动作轨迹。

**自测**：使用 DeepSeek 或 MiniMax 时，如果项目密钥为空而 shell 已配置同名变量，会发生什么？在线调用在发送请求前停止。这样可以避免误用其他项目的额度。

## Exercises

Start with the [CLI setup](../guides/cli-reference.md#quick-start). For a focused offline check, run `python -m unittest tests.agent.test_chat tests.agent.test_agent_profiles`.

### Single-agent execution

Follow the [runtime](../../src/symposion/agent/runtime.py) from a question
through a read action to an observation and an answer. The
[runtime tests](../../tests/agent/test_agent.py) cover missing evidence, unread
citations and step limits without sending requests.

### Model-driven decisions

[Configure a provider](../guides/configuration.md) before using `--live`. Each of the
following model commands sends data to that provider and can incur charges.
Run `symposion policy --live "Is a promise binding if it causes harm?"`
to interpret one [Mill excerpt](https://www.gutenberg.org/files/11224/11224-h/11224-h.htm).
The [policy](#llm-policy) exposes the answer tool after a read.

Continue with [search, reading and ingestion](knowledge-retrieval.md#exercises) or [session history](conversation.md#exercises).

---

在[原著检索](knowledge-retrieval.md#corpus-and-search)中，把预先指定的段落换成由模型自己找到的证据。
