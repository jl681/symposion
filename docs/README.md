# Symposion documentation

[Symposion](../README.md) · [Quick start](../README.md#quick-start) · [Repository map](architecture.md#repository-map) · [Python import changes](python-imports.md) · [Test guide](../tests/README.md)

## Current system

Start with [one question, two philosophers and three rounds](multi-agent-architecture.md).
Trace one inference from Epicurus's opening into Epictetus's response, then
check what each speaker remembers. The [repository map](architecture.md#repository-map)
links each step to its implementation.

| What do you want to do? | Start here |
| --- | --- |
| Run a debate or review a saved session | [Model and corpus setup](configuration.md) · [Workspace guide](user-guide.md) · [CLI reference](cli-reference.md) |
| Follow a question through the code | [Three-round exchange](multi-agent-architecture.md) · [One speaker's tools](single-agent-architecture.md) · [Offline checks](multi-agent-architecture.md#verify-the-flow) |
| Understand what each speaker can see | [Message routing](43-unified-inbox-routing.md) · [Debate memory](memory-evolution.md#remembering-a-debate) · [Memory Inspector](user-guide.md#memory-inspector) |
| Connect a client or edit the UI | [API and events](api.md) · [React workspace and HTML export](architecture.md#live-workspace-and-offline-replay) |
| Compare experiments | [Historical schedules](#historical-topology-experiments) · [Evaluation guide](evaluation.md) · [Offline replay](evaluation.md#debate-replay-ui) |
| Study earlier chat memory experiments | [Memory design history](memory-evolution.md) · [Agent Memory Lab handoff](agent-memory-lab.md) |

After [installing the CLI](cli-reference.md#quick-start), these checks use bundled data and require no credentials. The first ranks Mill passages. The second checks what each participant can see in a debate using local test responses.

```sh
symposion search opinion
symposion evaluate memory-isolation
```

## Symposion 学习笔记

编号保留了项目的演进顺序。想了解当前实现，可以先看[一场辩论的执行流程](multi-agent-architecture.md)，再按问题选读。早期的[实验设想](00-mas.md)和[独立聊天记忆实验](#phase-01-memory-lab)各有适用范围。文中引用的 `runs/` 是本地实验记录，新检出的仓库不包含这些结果。

## Symposion · Agent runtime

从[单 Agent 练习](single-agent-exercises.md)开始。当前的 Mill 聊天保留进程内历史。第 24、26–28 课讲解辩论发言者复用的工具与执行机制，早期聊天路由实验见 [Agent Memory Lab](agent-memory-lab.md)。

| 章节 | 自测 |
| --- | --- |
| [00 · MAS 架构与实验设计](00-mas.md) | 为什么共享聊天记录可能破坏拓扑实验？ |
| [01.1 · 单个 Agent 如何执行](01-agent-loop.md) | 为什么读完一段著作还需要一次决策？ |
| [01.2 · 从脚本到 LLM Policy](02-llm-policy.md) | 哪些决定由模型做出，哪些由 Runtime 限制？ |
| [01.3.1–2 · 知识库与 BM25](03-knowledge-retrieval.md) | 排名更高的段落一定更适合引用吗？ |
| [专题 · BM25 与 retrieval.py](BM25.md) | 加入 infallible 后，为什么两个段落交换了排名？ |
| [01.3.3 · Agentic Retrieval](04-agentic-retrieval.md) | 搜到的段落为什么不能直接引用？ |
| [01.3.4 · 原著导入流水线](05-ingestion.md) | 如何发现重新导入导致的引用错位？ |
| [01.3.5 · 模型适配与项目密钥](06-model-adapter.md) | 切换模型时，哪些参数由适配器负责？ |
| [01.3.6 · Retrieval Evaluation](07-retrieval-evaluation.md) | 为什么池内 Recall 无法代表全库召回率？ |
| [01.4.1 · 多轮对话](08-multi-turn.md) | 哪些信息跨轮保留，哪些权限需要重新获得？ |
| [01.4.2 · 短期记忆与上下文管理](09-memory.md) | 为什么 /history 有六轮，模型却只能看到三轮历史？ |
| [01.4.5.2.3 · Output Validation & Self-Correction](24-answer-validation.md) | 如何在不重复检索的情况下修正无效回答？ |
| [01.4.5.2.5 · Tool Registry & Generic Execution Policy](26-tool-registry.md) | 新工具如何声明依赖、结果和批量执行能力？ |
| [01.4.5.2.6 · Action Validation & Recovery](27-action-recovery.md) | 非法检索动作如何在同一步重新决策？ |
| [01.4.5.3.1 · Task Intent Schema & Goal Representation](28-task-intent.md) | 如何判断一轮回答还缺少哪些证据？ |

## Symposion · Multi-agent debates

| 章节 | 自测 |
| --- | --- |
| [02.1.1 · Agent Abstraction & Profile](30-agent-profile.md) | 如何共享 Runtime，同时隔离身份、记忆与证据？ |
| [02.1.2 · 哲学家语料库](31-philosopher-corpora.md) | 为什么短摘录与完整节段需要不同的引用 ID？ |
| [02.2 · 消息协议与通信](33-message-protocol.md) | 为什么收到的质疑可以指向自己的开场？ |
| [02.3.1 · 结构化论证表示](34-structured-arguments.md) | 为什么结构合法不等于论证忠实？同伴如何指认具体前提？ |
| [02.3.1 · 论证图的设计依据](35-argument-design-rationale.md) | 从文本辩论到论证图，为什么要给推论单独分配 ID？ |
| [02.3.2 · 同伴论证理解](36-peer-understanding.md) | 怎样分辨读错对方和回答时混淆立场？ |
| [02.3.3 · 自主选择对话行为](37-dialogue-act-selection.md) | 理解对方后，应该反驳、认同，还是先澄清？ |
| [02.3.4 · 立场修订](38-belief-revision.md) | 如何区分澄清、收窄和撤回，并在整轮成功后更新立场？ |
| [02.3.5 · 动态终止](39-dynamic-termination.md) | 如何识别重复追问，何时把问题交还用户？ |
| [02.4.4.1 · 统一消息协议](42-unified-message-protocol.md) | 主持任务和同行发言怎样共用消息头，同时保留观点来源？ |
| [02.4.4.2 · 统一收件箱与消息路由](43-unified-inbox-routing.md) | 同一份消息记录如何按拓扑、收件人和轮次生成不同的 Inbox？ |
| [02.4.4.3 · Agent Context](44-agent-context.md) | 如何让主持任务跨步骤保留，同时避免它被记录为用户原话？ |
| [02.4.4.4 · 共享调度 Runtime](45-shared-orchestration-runtime.md) | 各拓扑如何共享轮次执行与失败处理，同时保留各自的决策？ |
| [02.10.5 · Decentralized walkthrough](multi-agent-architecture.md) | How does one peer inference lead to a response, a memory and a recoverable checkpoint? |

### Historical topology experiments

These lessons explain earlier schedules and the controls used for [matched comparisons](evaluation.md#topology-experiments). A new debate starts with two independent openings within the Decentralized schedule. There is no Chair in that exchange.

| 章节 | 自测 |
| --- | --- |
| [02.1.3 · 独立开场与调度](32-independent-openings.md) | 顺序执行时，怎样保证后发言者看不到前一份回答？ |
| [02.4 · 中心化辩论](40-centralized-debate.md) | 主持人如何选定争点，程序如何控制消息可见性？ |
| [02.4 · 从去中心化到中心化](41-from-decentralized-to-centralized.md) | 双方已经能互相回应，为什么还要引入 Chair？ |
| [专题 · Centralized 执行流程](46-debate-execution-walkthrough.md) | 一次提问如何经过配置、分发、发言和提交？ |
| [02.5 · Hybrid Debate 与同轮次对照](47-hybrid-debate.md) | 如何同时看到同行论证与主持任务？为什么两轮对照仍需单独比较成本？ |

## Symposion · Evaluation and replay

| 章节 | 自测 |
| --- | --- |
| [02.6.1 · Topology Evaluation](48-topology-evaluation.md) | 如何复跑四种拓扑，统计失败、修正和主持开销？ |
| [02.6.2.1 · Evaluation Dataset Builder](49-evaluation-dataset.md) | 如何还原每次发言的引文和可见讨论内容，保留盲评配对信息？ |
| [02.6.2.2 · Evaluation Rubric & Schema](50-evaluation-rubric.md) | 如何按任务选择评分维度、定义分值并检查证据引用？ |
| [02.6.2.3 · Blind LLM-as-Judge](51-blind-judge.md) | 如何隔离评分请求、续跑失败样本，并识别引用有效但归属错误的评分？ |
| [02.6.2.4 · Quality Improvement Analysis](52-quality-improvement.md) | 如何按同场同作者配对，比较自我质疑与三种交流结构的前后变化？ |
| [02.6.3.1 · Cost Analysis](53-topology-costs.md) | 如何区分成功场次平均用量与含失败的摊销成本，定位主持和第二轮开销？ |
| [02.6.3.2 · Fixed Opening & Evidence](54-fixed-opening-evidence.md) | 如何跨拓扑复用一对开场和各自的原文，同时隔离收件箱和盲评？ |
| [02.6.3.3 · Communication Ablation](55-communication-ablation.md) | 共享一次主持指派后，怎样分别比较全文可见性与自主选题？ |
| [02.6.3.4 · Equal Budget Evaluation](56-equal-budget.md) | 每场可用的 token 相同时，哪些辩论能交付，哪些成绩可以比较？ |
| [02.6.4 · 实验回放](evaluation.md#debate-replay-ui) | 怎样把已有实验的发言、成本和评分一起导出？ |

## Symposion · Debate memory and workspace

| Topic | Question |
| --- | --- |
| [02.7.1 · MAS memory](memory-evolution.md#remembering-a-debate) | Which records belong to each speaker, and who can see a shared issue? |
| [02.7.2 · Checkpoints](multi-agent-architecture.md#6-what-survives-a-failed-round) | What happens when only one speaker succeeds? |
| [02.7.3–4 · Memory updates and retrieval](memory-evolution.md#retrieving-debate-memories) | Which older records enter the next answer and why? |
| [02.7.5 · Memory evaluation](evaluation.md#debate-memory-retrieval) | How do we separate a missed record from a packing or attribution error? |
| [02.UI.1–2 · Runtime events](api.md) | Which events can arrive before a round commits? |
| [02.UI.3–8 · Live workspace](user-guide.md) | How can you inspect routes, evidence and costs for one session? |
| [02.UI.9 · Memory Inspector](user-guide.md#memory-inspector) | What changed between the context selected before the answer and the committed round? |

## Phase 01 memory lab

These notes preserve the original experiments. Run the named chat, extraction, E5 and routing commands in the separate [Agent Memory Lab checkout](agent-memory-lab.md#try-both-offline). Its `docs/` directory uses the same lesson filenames and links to the lab's source and tests. The lab's versions of lessons 24 and 26–28 also cover chat-specific tools. For current debate memory, see [02.7](#symposion--debate-memory-and-workspace).

| 章节 | 自测 |
| --- | --- |
| [01.4.3 · 持久化记忆](10-persistence.md) | 为什么恢复完整会话后仍可只发送最近三轮？ |
| [01.4.4.1 · 结构化哲学记忆与校验](11-structured-memory.md) | 为什么逐字引用也会记错用户的立场？ |
| [01.4.4.2 · LLM 记忆提取](12-memory-extraction.md) | 为什么一次工具调用可以返回零条记忆？ |
| [01.4.4.3 · 记忆持久化与会话集成](13-memory-persistence.md) | 为什么 Turn 和 Memory 分两次提交？ |
| [01.4.4.4.1 · 语义记忆检索](14-semantic-retrieval.md) | 为什么相似度 0.94 的记忆仍可能排在最后？ |
| [专题 · Agent Memory Retrieval 调研](memory-retrieval.md) | 谁决定何时检索？混合召回与混合访问有什么区别？ |
| [01.4.4.4.5 · Context Injection](15-context-injection.md) | 为什么一次检索可以支持一轮内的多次决策？ |
| [01.4.4.5.1 · Memory Evaluation 试验集](16-memory-evaluation.md) | 同一段历史，为什么问当前观点与观点变化需要不同的证据？ |
| [01.4.4.5.2 · Extraction Evaluation](17-extraction-evaluation.md) | 如何区分漏提、截断和观点标签错误？ |
| [01.4.4.5.3 · Memory Retrieval Evaluation](18-memory-retrieval-evaluation.md) | 为什么全部证据都找齐时 Precision@2 也只有 56.25%？ |
| [01.4.4.5.4 · End-to-End Memory Evaluation](19-memory-answers.md) | 找齐证据后，模型是否仍然会复述旧观点？ |
| [01.4.4.5.5 · 运行指标与成本分析](20-cost-analysis.md) | 为什么短窗口有时反而消耗更多 Token？ |
| [01.4.5.1–2 · 隐式路由与工具选择](21-agentic-routing.md) | 谁决定本轮要不要回忆、查原著或直接回答？ |
| [01.4.5.2.1 · Structured Retrieval Intent](22-structured-retrieval-intent.md) | 如何把“谁的观点、哪个时期”转换为检索约束？ |
| [01.4.5.2.2 · Routing Evaluation](23-routing-evaluation.md) | 如何区分选错工具、召回错误和回答失败？ |
| [01.4.5.2.4 · Multiple Tool Call Handling](25-hybrid-retrieval.md) | 同一步提出两种证据请求时，如何执行并计算预算？ |
| [01.6 · Single Agent 总结](29-single-agent-review.md) | 为什么一次比较用了四次模型决策、六个动作？如何判断任务完成了？ |

实验背景见[多 Agent 实验设计](mas-experiment.md)。暂缓事项见 [TODO](../TODO.md)。
