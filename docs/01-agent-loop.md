[学习目录](README.md) · [上一课：MAS 架构](00-mas.md)

# 01.1 · 单个 Agent 如何执行

**读代码时先找两个位置。谁决定下一步？谁执行这个决定？** 在 [runtime.py](../src/symposion/agent/runtime.py) 里，前者是传给 `run()` 的 `decide`，本例使用 [demo.py](../src/symposion/agent/demo.py) 中的 `mill_demo`。后者是 `run()` 本身。

## 从角色提示到决策循环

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

当前示例用固定规则模拟决策，只接受一个预设问题。这样可以先验证控制流程，无需 API Key，也不会把模型输出的随机性带进测试。

## 跟踪一次执行

在仓库根目录使用 Python 3.10 或更高版本运行以下命令。

~~~bash
symposion demo
python3 -m unittest -v
~~~

问题是「如果履行一个真诚的承诺会造成伤害，这个承诺是否仍然具有道德约束力？」

| 时刻 | Policy 看见什么 | Policy 返回什么 | Runtime 做什么 |
| --- | --- | --- | --- |
| 初始化 | 尚未调用 | — | 用问题和空的 observations 创建 State |
| 第一次决策 | 问题，没有阅读记录 | Read(key) | 从 MILL 取出原文，创建 Observation 和新 State |
| 第二次决策 | 问题和一条阅读记录 | Answer(...) | 检查引用 ID 是否读过，返回状态和回答 |

在代码里，`Read` 是请求，`Observation` 是请求执行后获得的结果。二者之间隔着一次由 Runtime 执行的查表操作。策略可以请求任意 ID，但只有语料库里存在的 ID 才能读到。

用公式记忆这个循环，动作是 aₜ = π(sₜ)，环境返回 oₜ = E(aₜ)，下一状态是 sₜ₊₁ = U(sₜ, aₜ, oₜ)。这里 π 对应 `mill_demo`，E 对应查表，U 对应把阅读结果追加到新状态的过程。有效的 Answer 直接结束循环。

## 读懂回答中的证据边界

代码读取的是密尔[《功利主义》第二章](https://www.gutenberg.org/files/11224/11224-h/11224-h.htm)中关于行为与幸福关系的片段。回答需要区分三个层次。

| 层次 | 本例中的内容 |
| --- | --- |
| Textual claim | 原文把行为的正当性与其促进幸福的倾向联系起来 |
| Interpretation | 可以据此从行为对幸福的影响来评价行动 |
| Application | 在承诺案例中，比较履约造成的伤害与违约造成的信任损失 |

最后一步是教学示例中的推演。仅凭这段引文，无法判断两种损失哪一种更大。因此示例还追问「谁会受伤害？承诺能否重新协商？」

注意两个实现细节。第一，`clarification` 是最终回答里的字段，程序还不会暂停并等待用户回答。第二，脚本只检查有没有阅读记录，回答文字已经写好。即使替换原文，脚本也不会重新理解它。

## 动手实验：为什么读到了还会失败？

先预测下面命令的结果，再运行。它不会修改源代码。

~~~bash
python3 -c 'from symposion.agent.runtime import run; from symposion.agent.demo import QUESTION, MILL, mill_demo; run(QUESTION, mill_demo, MILL, max_steps=1)'
~~~

<details>
<summary>展开核对结果</summary>

预期出现 `RuntimeError: Decision budget exhausted`。第一次决策只发出了 Read，读取成功后循环已无剩余步数。把预算改成 2 就足够完成这个示例。这里的 step 统计策略决策次数，包括最终回答。

</details>

## 用测试复习失败模式

打开 [test_agent.py](../tests/test_agent.py)，尝试解释每个测试为何需要单独存在。

| 测试 | 保护的行为 |
| --- | --- |
| test_read_then_answer | 两次决策可以完成一次查阅和回答 |
| test_corpus_membership_does_not_prove_access | 即使 ID 存在，当前运行没有读过也不能引用 |
| test_unknown_passage | 不存在的 ID 会被拒绝 |
| test_repeated_reads_are_bounded | 一直请求阅读的策略会耗尽预算并停止 |

**复习题**：如果策略读过真实段落，却在回答里曲解了原文，现有检查能发现吗？

<details>
<summary>展开答案</summary>

不能。Runtime 只验证引用 ID 出现在当前阅读记录中。判断原文是否支持结论还需要核对语义。未来进入 MAS 阶段，同样要区分「收到过对方的消息」和「准确回应了对方的论证」。

</details>

## 继续阅读

- [ReAct](https://arxiv.org/abs/2210.03629) — 关注行动如何获取新信息，以及信息如何影响后续选择。当前脚本仅演示动作与反馈循环。
- [OpenAI Agents SDK](https://github.com/openai/openai-agents-python) — 对照 Agent、Runner 和 Tools 的分工，找出工具结果回到模型输入的位置。

[下一课](02-llm-policy.md)将尝试用 LLM 实现 `decide(state)`，保留 Runtime 对工具权限、引用和决策预算的控制。
