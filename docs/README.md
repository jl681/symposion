# Symposion documentation

[Symposion](../README.md) · [Quick start](../README.md#quick-start) · [Repository map](architecture/overview.md#repository-map) · [Python import changes](archive/python-imports.md) · [Test guide](../tests/README.md)

## Current system

Start with [one question, two philosophers and three rounds](architecture/multi-agent.md).
Trace Epicurus’s opening into Epictetus’s response, then [follow a single question](architecture/multi-agent.md#how-do-i-follow-one-question) across both speakers.

| What do you want to do? | Start here |
| --- | --- |
| Run a debate or review a saved session | [Model and corpus setup](guides/configuration.md) · [Workspace guide](guides/user-guide.md) · [CLI reference](guides/cli-reference.md) |
| Follow a question through the code | [Three-round exchange](architecture/multi-agent.md) · [One speaker's tools](architecture/single-agent.md) · [Offline checks](architecture/multi-agent.md#verify-the-flow) |
| Understand what each speaker can see | [Message routing](multi-agent/communication.md#inbox-routing) · [Debate memory](architecture/memory.md#remembering-a-debate) · [Memory Inspector](guides/user-guide.md#memory-inspector) |
| Connect a client or edit the UI | [API and events](guides/api.md) · [React workspace and HTML export](architecture/overview.md#live-workspace-and-offline-replay) |
| Compare experiments | [Historical schedules](#historical-topology-experiments) · [Evaluation guide](research/evaluation.md) · [Offline replay](research/evaluation.md#debate-replay-ui) |
| Study earlier chat memory experiments | [Memory design history](architecture/memory.md) · [Agent Memory Lab handoff](archive/agent-memory-lab.md) |

After [installing the CLI](guides/cli-reference.md#quick-start), these checks use bundled data and require no credentials. The first ranks Mill passages. The second checks what each participant can see in a debate using local test responses.

```sh
symposion search opinion
symposion evaluate memory-isolation
```

## Symposion 学习笔记

按主题阅读。合并后的章节在篇首列出原文件编号、课程编号和自测题，便于从 [项目计划](../plan.md) 找回旧课。使用 `--live` 前先看[模型配置](guides/configuration.md)。文中的 `runs/` 指本地实验产物，新检出的仓库不含这些结果。

| 原篇 | 主题 | 读完可以解释什么？ |
| --- | --- | --- |
| 00 | [实验设计](research/experiment-design.md) | 怎样单独改变通信方式，避免混入模型或材料的差异？ |
| 01、02、06 | [Agent Loop 与模型决策](single-agent/agent-loop.md) | 谁决定下一步，谁执行它？从[离线练习](single-agent/agent-loop.md#exercises)开始。 |
| 03–05、07 | [原著检索与评测](single-agent/knowledge-retrieval.md) | 如何把搜索候选变成有出处的引用？[练习](single-agent/knowledge-retrieval.md#exercises) |
| 专题 | [BM25 与 retrieval.py](single-agent/bm25.md) | 加入 infallible 后，为什么两个段落交换了排名？ |
| 08、09 | [多轮对话与历史窗口](single-agent/conversation.md) | 为什么追问能沿用历史，却需要重新读原著？[练习](single-agent/conversation.md#exercises) |
| 10–23、25、29 | [早期聊天记忆实验](#phase-01-memory-lab) | 提取、检索和回答分别可能错在哪里？ |
| 24、26–28 | [任务、工具与纠错](single-agent/tool-execution.md) | 什么时候可以合并动作，什么时候需要重新决策？ |
| 30–32 | [角色、语料与独立开场](multi-agent/agent-profile.md) | 两位哲学家可以共享哪些组件？ |
| 33、42–45 | [消息、收件箱与调度](multi-agent/communication.md) | 同一份公开记录如何变成不同的私有请求？ |
| 34、35 | [论证图](multi-agent/argumentation.md) | 怎样反驳一条推论，同时接受它引用的原文？ |
| 36–39 | [同行理解、回应与立场修订](multi-agent/deliberation.md) | 怎样区分理解、澄清、改口和讨论停滞？ |

## Symposion · Debate memory and workspace

| Topic | Question |
| --- | --- |
| [02.10.5 · Decentralized walkthrough](architecture/multi-agent.md) | How does one peer inference lead to a response, a memory and a recoverable checkpoint? |
| [02.7.1 · MAS memory](architecture/memory.md#remembering-a-debate) | Which records belong to each speaker, and who can see a shared issue? |
| [02.7.2 · Checkpoints](architecture/multi-agent.md#6-what-survives-a-failed-round) | What happens when only one speaker succeeds? |
| [02.7.3–4 · Memory updates and retrieval](architecture/memory.md#retrieving-debate-memories) | Which older records enter the next answer and why? |
| [02.7.5 · Memory evaluation](research/evaluation.md#debate-memory-retrieval) | How do we separate a missed record from a packing or attribution error? |
| [02.UI.1–2 · Runtime events](guides/api.md) | Which events can arrive before a round commits? |
| [02.UI.3–8 · Live workspace](guides/user-guide.md) | How can you inspect routes, evidence and costs for one session? |
| [02.UI.9 · Memory Inspector](guides/user-guide.md#memory-inspector) | What changed between the context selected before the answer and the committed round? |
| [02.11.1 · Question tracking](architecture/multi-agent.md#how-do-i-follow-one-question) | Who replied to a question, and how does the [Shared panel](guides/user-guide.md#shared-memory) distinguish a clarification from an answer? |

## Historical topology experiments

New debates use Decentralized exchange. Each speaker opens independently, then reads the peer’s published argument. The Chair appears in historical comparisons and saved sessions. See [evaluation and replay](research/evaluation.md) for commands and batch locations.

| 原篇 | 主题 | 研究问题 |
| --- | --- | --- |
| 40、41、47 | [通信拓扑](multi-agent/topologies.md) | 谁能看到完整发言？谁负责选择争点？ |
| 46 | [Centralized 执行回放](multi-agent/debate-walkthrough.md) | 一次提问如何经过配置、分发、发言和提交？ |
| 48–51 | [评测方法与盲评](research/evaluation-methodology.md) | 如何分别评价论证质量和回应质量？ |
| 52、53 | [质量与成本](research/quality-and-cost.md) | 哪些发言可以配对，失败消耗如何计入？ |
| 54–56 | [控制实验](research/controlled-experiments.md) | 固定开场、指派和总预算分别改变了什么？ |
| 02.6.4 | [实验回放](research/evaluation.md#debate-replay-ui) | 怎样把已有实验的发言、成本和评分一起导出？ |

## Phase 01 memory lab

当前 Mill 聊天保留进程内历史。命名聊天、结构化摘录、E5 与路由实验在独立的 Agent Memory Lab 运行。先看[项目边界与命令](archive/agent-memory-lab.md)，再查[旧课与原文快照](archive/agent-memory-lab.md#phase-01-experiments)或[复盘 R07](archive/agent-memory-lab.md#r07-walkthrough)。Lab 的 24、26–28 另含聊天专用工具。

谁决定何时检索？混合召回与混合访问有什么区别？[记忆检索调研](research/memory-retrieval.md)比较五种设计，当前辩论的实现见[读写与隔离](architecture/memory.md#remembering-a-debate)。

[Roadmap](../plan.md) · [Deferred work](../TODO.md)
