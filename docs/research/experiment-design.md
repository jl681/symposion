# 用哲学对话研究多智能体协作

[学习目录](../README.md) · [评测与回放](evaluation.md)

如果两次讨论得出了不同结论，怎样判断变化来自通信方式？先用三人思想实验拆分变量，再对照早期英文提案和[后来真正运行的双人试验](evaluation-methodology.md#topology-pilot)。[当前产品](../architecture/multi-agent.md)采用两位发言者直接交流。

| 原篇 | 主题 | 自测 |
| --- | --- | --- |
| 00 | [00 · MAS 架构与实验设计](#research-questions) | 为什么共享聊天记录可能破坏拓扑实验？ |
| 提案 | [Original proposal](#original-proposal) | 三人提案中哪些条件在双人实验里改变了？ |

## Research questions

> 当前[新建辩论](../architecture/multi-agent.md#2-who-sees-what)统一使用 Decentralized，默认由爱比克泰德和伊壁鸠鲁发言，也可以选择密尔。Single 对应[单个发言者的执行过程](../architecture/single-agent.md)。[拓扑评测](evaluation-methodology.md#topology-pilot)仍对比四种双人结构。

假设康德、密尔和亚里士多德收到同一个问题。

> 如果履行一个真诚的承诺会造成伤害，这个承诺是否仍然具有道德约束力？

从对话体验看，我们想知道三位哲学家会追问什么、如何论证、在哪些前提上无法达成一致。从系统设计看，我们想知道**允许他们互相阅读发言，会怎样改变论证？** 这要求系统可以单独改变通信方式。

### 拆开四个设计决策

| 概念 | 它决定什么 | 承诺问题中的例子 |
| --- | --- | --- |
| Agent | 谁在判断，能参考哪些材料 | 密尔可以查阅《功利主义》 |
| Protocol | 哪个阶段执行什么任务 | 先独立立论，再质询，最后回应 |
| Topology | 谁能向谁传递信息 | 康德能否直接读取密尔的质询 |
| State | 哪些信息被保存，何时更新 | 本轮结束后，质询才进入下一轮收件箱 |

把质询从一轮增加到三轮，改的是 Protocol。让质询必须由主持人转交，改的是 Topology。如果同时做这两项改动，就很难判断哪一项改善了回答。

### 比较五种结构

以下是 Symposion 的实验设想。假设密尔提出「违约会造成多大的信任损失？」这是教学重构，并非原话。

| 结构 | 问题如何传播 | 值得观察的问题 |
| --- | --- | --- |
| Single | 只有密尔自行推演 | 一种视角能发现多少隐含前提？ |
| Independent | 其他人看不到，各自反思 | 额外的独立思考能带来多少改善？ |
| Centralized | 主持人读到问题，选择如何转交 | 转述是否丢掉了重要限定条件？ |
| Decentralized | 同行可直接阅读并回应 | 直接质询是否带来实质性修正？ |
| Hybrid | 同行直接阅读，主持人也能指定回应重点 | 主持人的引导是否值得额外成本？ |

这里把 Independent 设计为独立反思，省去投票。早期的[独立开场](../multi-agent/agent-profile.md#independent-openings)只运行一轮。[同轮次对照](../multi-agent/topologies.md#hybrid-debate)让每位作者再独立反思一轮。哲学讨论可以保留多个互相冲突的结论，票数也无法验证诠释是否忠于原文。

~~~mermaid
flowchart LR
    subgraph Centralized
        A[Mill] <--> H[Chair]
        H <--> B[Kant]
    end
    subgraph Decentralized
        C[Mill] <--> D[Kant]
    end
    subgraph Hybrid
        E[Mill] <--> F[Kant]
        E <--> G[Chair]
        F <--> G
    end
~~~

图中只画两位作者，便于看清主持人的作用。Decentralized 也可以只连接部分同行。若要比较无向环和全连接图，至少需要四位作者，因为三人环已经包含所有两两连接。

### 为什么画对了图，实验仍可能失败？

假设 Centralized 只允许密尔调用「发送给主持人」的工具，但下一次调用康德时，程序把完整聊天记录放入了 prompt。康德就能直接看到密尔的问题，即使主持人决定不转交。仅检查发送工具无法发现问题。

建议保留完整事件日志用于复盘，同时为每位作者单独构造输入。

~~~mermaid
flowchart LR
    L[Completed round events] --> P[Routing policy]
    P --> K[Kant inbox]
    P --> M[Mill inbox]
    P --> A[Aristotle inbox]
~~~

每轮从同一个已完成的快照读取。否则最后执行的作者可能看到本轮其他人的答案，执行顺序也会影响结果。测试时记录每次模型调用实际收到的消息 ID，并检查私信是否泄露。

### 如何判断讨论变好了？

第一版可以让所有人先提出澄清问题并独立立论，再质询具体前提，最后说明自己修改了什么或为何坚持原结论。输出保留共同前提、核心分歧、最强反驳和留给读者的问题。

复盘时分别检查三件事。

1. **文本依据**。引用的段落是否支持对作者的诠释？
2. **准确复述**。回应者是否正确理解了对方提出的前提？
3. **实质回应**。回应者是否解释了这个前提如何影响自己的结论？

固定题目、作者、模型和材料，先比较相同作者发言轮数下的表现，单列主持人成本。再固定总 token 预算重做一次，计入重复上下文。前者衡量额外协调的效果，后者衡量相同成本下的表现。两者可能得出不同排序。

## Original proposal

| 设计变量 | 初始提案 | 后来的拓扑评测 |
| --- | --- | --- |
| 参与者 | 三位作者与一名可选主持人 | 固定两位作者，按条件加入主持人 |
| 交流机会 | 质询之后再回应 | 两轮，开场之后每人再发言一次 |
| 质量判断 | 包含主持复核的设想 | [独立盲评](evaluation-methodology.md#blind-judge)，主持人不评分 |
| 资源约束 | 先匹配轮次，再匹配总用量 | [等预算实验](controlled-experiments.md#equal-token-budget)把完成率和质量分开报告 |

[Project overview](../../README.md) · [Current debate architecture](../architecture/multi-agent.md) · [Implemented experiments](evaluation.md#topology-experiments)

The design below predates the working debate runtime.
The [topology pilot](evaluation-methodology.md#topology-pilot) compares two authors over two
rounds. In Centralized and Hybrid, the Chair assigns challenges after the
openings. The [blind judge](evaluation-methodology.md#blind-judge) grades saved responses separately.
The three-author fixture, final Chair review, reader branching and LangGraph port
below are proposed exercises. New debate turns require a model.

### First experiment

Can a perfectly virtuous person be happy despite lifelong suffering?
Give Epictetus and Epicurus the same question and separate, curated passage packs.
Leave the answer open in both profiles. Reserve the promise-and-harm question for a later comparison of Kant, Mill and Aristotle. Treat each contribution as a reconstruction. A reader should be able to inspect the passage and challenge the interpretation.

The first product is a transcript with a map of contested premises and one follow-up question the reader can answer. Preserve minority arguments. A vote cannot establish textual fidelity.

### Separate four decisions

- **Perspective** determines which texts and interpretive instructions an agent receives. Store edition, translator, stable section, passage ID and text. Begin with hand-selected passages to keep retrieval fixed.
- **Protocol** determines what happens next. Each agent independently asks a clarifying question and offers a provisional argument. After exchange, each responds to a specific objection and records what changed or why it stands. Let the reader answer a question and branch from that round later.
- **Topology** determines who can send to whom. Compute a private inbox from an immutable snapshot at each round boundary. Keep the full event log outside model context. A shared transcript would bypass routing.
- **Presentation** renders the same event types for every condition. Start with a deterministic transcript. If adding a summarizer, give it read-only access after the last round and evaluate its omissions separately.

### Communication policies

| Policy        | Exchange after independent openings                                                                                                             | Learning objective                                      |
| ------------- | ----------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------- |
| Independent   | No exchange. Each author self-critiques.                                                                                                        | Estimate the effect of extra reflection.                |
| Centralized   | A chair reads openings, assigns each author a targeted challenge, then reviews replies. Authors see only their own work and assigned challenge. | Measure mediation and omissions.                        |
| Decentralized | Each author receives both peers' openings and selects a premise to challenge.                                                                   | Observe direct critique and convergence.                |
| Hybrid        | Authors receive both peer openings and the chair's targeted challenge.                                                                          | Test whether guidance adds value under direct exchange. |

These are adaptations. Independent omits voting. The chair is a separate role with no philosophical vote. For a clean comparison, use a common challenge phase followed by a reply phase. Route peer challenges directly in decentralized and hybrid runs. In centralized runs the chair relays challenges with original IDs. In independent runs keep both phases private. Bound every phase by a turn limit.

### First implementation exercise

Use Python and a scripted model adapter. Implement one pure function first.

```python
def inbox(recipient, completed_events, topology, round_id):
    """Return only earlier events this recipient is allowed to read."""
```

Represent each event with id, round, sender, recipients, kind, body, target_id and passage_ids. Distinguish textual claims, interpretations and modern applications. Require a passage for textual claims and a visible target for objections. For relays, keep the original ID as audit metadata and address replies to the visible relay. Validate passage membership in code and review entailment by hand.

1. Write fixtures with three authors and one chair. Assert that a private objection never reaches an unauthorized peer, same-round writes are invisible, and changing execution order preserves sorted inboxes.
2. Run the same fixture through all four policies. Save JSONL events and actual input IDs per call. Check that chair messages cannot leak through shared chat history or model sessions.
3. Replace scripted turns with one model and fixed passage packs. Log model version, prompt version, token usage, latency and retries. Keep failed turns visible.
4. Port the same protocol to LangGraph. Map phases to super-steps, fan out author calls and merge events by ID. Compare inboxes against the fixtures before adding persistence or retrieval.

### Evaluation

Start with three questions covering interpretation, a moral dilemma and a modern application. Repeat each condition and blind the reviewer to policy names. Score each response from 0 to 2 for passage support, faithful reconstruction of the opposing premise and substantive engagement. Use 0 for missing or contradicted, 1 for partial and 2 for clear and specific. Record unsupported attributions and unresolved disagreements separately.

Compare at equal author turns first and report extra chair cost. Then repeat under a fixed total token budget including chair calls and repeated context. These comparisons answer different questions. For a routing-only ablation, freeze openings and chair prompts and vary peer visibility. A small pilot can reveal failure modes but cannot establish a universal ranking.

### Reading path

- [Towards a Science of Scaling Agent Systems](https://arxiv.org/abs/2512.08296) motivates controlled comparisons. Compare how the five architectures control for the task and model. Its benchmarks do not establish which policy works best for philosophy.
- [Improving Multi-Agent Debate with Sparse Communication Topology](https://arxiv.org/abs/2406.11776) motivates testing fewer peer links. With three authors an undirected ring already connects every pair. Use at least four for that comparison.
- [LangGraph Graph API](https://docs.langchain.com/oss/python/langgraph/graph-api) covers state, reducers and parallel execution. Graph execution edges alone do not enforce inbox privacy.
- [OpenAI Agents SDK](https://github.com/openai/openai-agents-python) provides a second implementation reference for delegation, handoffs and tracing. Compare who owns the next turn before choosing a delegation mechanism.

---

进入[实验方法](evaluation-methodology.md#topology-pilot)，查看实际题集、可见性控制和盲评条件。
