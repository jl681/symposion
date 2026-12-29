[学习目录](README.md) · [上一课 · Task Intent](28-task-intent.md) · [多 Agent 实验设计](mas-experiment.md)

# 01.6 · Single Agent 总结

> Historical R07 walkthrough. The memory tools and routing pilot now live in [Agent Memory Lab](agent-memory-lab.md). Module paths below start at `src/agent_memory_lab/`. See the [current Symposion turn](single-agent-architecture.md) for the corpus-only loop.

![Phase 01 chat with separate E5 recall and BM25 book search](diagrams/single-agent-overview.svg)

> 请比较我目前对限制言论的立场和 Mill 的立场，并引用他的原著。

这道题在评测中叫 R07。它要求 Agent 同时处理两个容易混淆的问题。第一，用户现在认可什么？第二，Mill 的文字能支持什么解释？即使两人的立场恰好一致，对话记录和原著也不能互相代替。

Phase 01 的成果是一个可运行、可检查的 Mill Agent。它能跨轮对话，按需访问旧记忆和原著，在部分错误后重新决策。我们在这里结束单 Agent 主线。原计划的 01.5 角色抽象移到 02.1，用第二个角色检验哪些代码真正需要复用。

## 1. 先走完一轮，再拆开看代码

下面复盘 routing-recovery 中 R07 的第 3 次试验。评测固定了九轮历史，只给模型最近一轮 T9。T9 讨论教育。T1 中用户反对任何言论限制，T8 中用户修正了这一立场，支持限制直接煽动暴力的言论。两条关键记忆都落在窗口外。

![R07 used four model decisions to execute six actions](diagrams/agent-execution.svg)

| 模型决策 | Runtime 步骤 | 发生了什么 | 下一次决策能看到什么 |
| --- | --- | --- | --- |
| 1 | 1、2 | Search 查言论自由，同时提出 RecallMemory，指定 user、latest、hybrid | 原著候选，以及依次来自 T8、T1 的用户原话 |
| 2 | 3、4 | 再查伤害原则与煽动，同时 Read 第二章第 26 段 | 新候选和一段完整原文 |
| 3 | 5 | Read 第一章第 12 段 | 两段本轮已读原文 |
| 4 | 6 | Answer 提交解释、应用及两条引用 | Runtime 校验引用，返回 Turn |

**为什么日志从 Step 1 跳到 Step 3？** 一次模型响应可以提出多个动作。前两次决策各有两个动作。Runtime 顺序执行，合并状态后再问模型，因此共 4 次模型请求、6 个动作。这个评测使用预先准备的记忆，未额外执行提取。

**为什么第二批能一边搜索一边阅读？** 待读的第二章第 26 段已由第一批发现。两个动作读取同一份批前状态。如果 Read 依赖本批 Search 才能发现的段落，就要等下一次决策。详见[注册表与执行策略](26-tool-registry.md)。

**能否据此确认解释忠于原文？** 这次引用了 `mill_on_liberty_ch1_p12` 和 `mill_on_liberty_ch2_p26`。程序能确认它们本轮已读。若要确认“直接煽动暴力”这一例外得到充分支持，还要核对段落内容，不能从引用数量推出结论。

## 2. 谁负责做决定，谁负责执行

~~~mermaid
flowchart TD
    U[用户问题] --> S[Session.ask 选择历史]
    S --> T[execute_turn 建立本轮决策函数]
    T --> R[Runtime 初始化 State]
    R --> P[Policy 组装上下文和可用工具]
    P --> L[LLM 提出动作]
    L --> V[校验参数、依赖和预算]
    V -->|可恢复的检索错误，限一次| P
    V -->|检索| H[执行工具并更新 State]
    H --> P
    V -->|合法终止动作| A[返回 Answer]
    A --> D[追加 Turn，具名会话写入 SQLite]
    D -->|开启结构化记忆| M[提取、校验、保存摘录]
~~~

| 概念 | 它回答的问题 | 最值得读的代码 |
| --- | --- | --- |
| Session | 哪些内容跨轮保留？ | `agent/session.py` 的 ask、prepare_turn 和 commit_turn |
| Turn | 本轮用户说了什么，最后回答了什么？ | `domain/turn.py` 的 Turn 和 `agent/dialogue.py` 的 execute_turn |
| State | 这一步已经掌握哪些信息？ | `agent/state.py` 的 read_ids 和 unread_ids |
| Policy | 给模型哪些上下文？如何解释模型提出的动作？ | `agent/turn_request.py` 的 build_request、`agent/policy.py` 的 parse_action |
| Execution Policy | 当前能做什么？哪些工具可以同批执行？ | `agent/execution.py` 的 available_actions、compatible、plan |
| Runtime | 谁在循环、校验、执行并决定何时停止？ | `agent/runtime.py` 的 run |
| Tool Registry | 工具需要什么、可以写什么、具体调用谁？ | `agent/tool_registry.py` 的 ToolSpec 和 DEFAULT_TOOLS |

最早的 [Agent Loop](01-agent-loop.md) 允许脚本提供下一步。换成 [LLM Policy](02-llm-policy.md) 后，Runtime 仍然接收一个 decide(state) 函数。这种分离让测试可以精确复现“先查、再读、又读同一段”这样的故障。不同模型的请求差异集中在[模型适配器](06-model-adapter.md)。

## 3. 三种信息，三种生命周期

| 信息 | 写入时机 | 读取方式 | 能证明什么 |
| --- | --- | --- | --- |
| 当前 State | 工具执行后 | 下一步重新构建请求 | 本轮查过什么、读过什么 |
| 历史 Turn | 本轮成功回答后 | 完整历史或 Sliding Window | 用户和助手在当时说了什么 |
| 结构化 Memory | 开启提取后，从完成的 Turn 派生 | 过滤、E5 编码、余弦排序和时间选择 | 哪些历史原话可能与当前问题有关 |

**窗口裁剪只影响这次发给模型的历史。** 具名会话仍保存所有已提交的 Turn。一个 Turn 内到第 5 步时，模型仍能看到本轮已读原文和已有召回结果，无需把前四步先写成长时记忆。进入下一轮则要重新取得原著引用权限。

**两条检索路径解决不同问题。** [BM25](BM25.md) 用英文关键词搜索哲学著作，Search 产生候选，Read 获取原文。[语义记忆检索](14-semantic-retrieval.md) 把问题和用户摘录编码成向量，SQLite 可缓存摘录向量。按需召回还能使用[结构化意图](22-structured-retrieval-intent.md)过滤主体、类型和字面词，再按时间要求选择。相似度、时间顺序和用户是否认可某句话是三个独立判断。

**写入也有两个阶段。** `memory/storage.py` 先提交 Turn。若开启结构化记忆，模型再提出 MemoryCandidate，经过[校验](11-structured-memory.md)才生成 Memory。提取失败仍保留本轮对话。逐字匹配只能证明摘录出现在指定字段中，截掉否定词仍可能误读立场。对话回答的助手复述不会作为本轮新立场再次提取。

## 4. 目标、动作与恢复

当时的 agentic 对话采用隐式路由。模型选择工具时体现对任务的理解。可通过 Python 显式传入 [TaskIntent](28-task-intent.md)，让模型在每一步看到本轮目标与 GoalCheck。R07 的实测没有启用独立 Router。目标检查目前提供提示和诊断，不会强制改变工具权限。

- **任务级**。比较用户和 Mill 的立场，需要两种证据。若用户已经把完整立场写在本轮问题里，混合任务也可能无需召回旧记忆。
- **动作级**。若必须查旧记忆，RecallMemory 还要指定查询词、主体、时间与类型。latest 表示找当前立场，evolution 表示寻找变化过程。
- **完成检查**。尚未召回时，检查结果为待执行。已召回却没有可用摘录时，检查结果为证据缺口。此时应承认缺口。即使所有结构检查都通过，仍要核实回答内容。

一个实际例子是 R06 第一次复测。Step 2 已读第二章第 3 段，Step 3 又要求读它。Runtime 拒绝该动作，模型在同一个 Step 3 改读第 21 段。失败的尝试计入模型调用成本，未消耗动作预算。

| 故障 | 处理方式 |
| --- | --- |
| 检索参数和 State 冲突 | [反馈并重新决策](27-action-recovery.md)，整轮最多一次，未执行的批次整体丢弃 |
| Answer 字段格式错误 | [修正回答](24-answer-validation.md)，只开放 Answer，最多一次 |
| 引用未读原文 | 拒绝提交，历史引用不能替代本轮阅读 |

## 5. 实验告诉了我们什么

下表来自项目本地保存的试验结果。不同实验的问题、评分方式和分母不同，不能把它们合并成一个“Agent 准确率”。复习时先看实验在测哪一层。

| 层次 | 观察 | 解释边界 |
| --- | --- | --- |
| [提取](17-extraction-evaluation.md) | 9 条原话全部匹配，8 条标签完全正确 | 找到原句仍可能错分记忆类型 |
| [检索](18-memory-retrieval-evaluation.md) | 8 个计分问题的 Recall@2 为 100%，Precision@2 为 56.25% | 找全证据也会带入无关内容，另有两道控制题未计入 |
| [纯记忆回答](19-memory-answers.md) | 相同 10 题，Full 通过 10 题，Window 通过 3 题，Recall 通过 9 题 | 这是 Judge 对纯记忆回答的判定，未测试原著解释质量 |
| [路由](23-routing-evaluation.md) | 9 题各跑 3 次，Baseline 路径符合预期 21/27，V2 为 24/27 | 多个组件一起变化，无法归因于单项改动 |
| [恢复](27-action-recovery.md) | 只看 R06、R07，V2 完成 3/6，复测完成 6/6。两次重规划后均完成，模型调用由 26 增至 32 | 样本小，另有执行路径差异，不能将新增 6 次调用全算作重试 |

复查数据时可查看 runs 下 extraction-pilot、memory-retrieval-k2、memory-only、routing-baseline、routing-v2 和 routing-recovery 的 summary.json。逐题记录在对应路由实验的 per_trial.jsonl。这些是本地运行产物，新检出仓库可能没有。

**最有启发性的反例是 R07。** Baseline 三次都返回了回答，却都缺少原著检索。恢复实验第一次召回顺序是 T1、T8，最新立场排第二，因此没通过首位检查；最终回答却正确识别 T8 是当前观点。评价时应分别问：流程走完了吗？证据找到了吗？模型正确使用它了吗？

## 6. 把单 Agent 的经验带入 MAS

[原始实验设计](mas-experiment.md)提出了一个问题，两位哲学家互相交流是否会改变答案？[独立开场](32-independent-openings.md)用 Epictetus 和 Epicurus 建立对照。双方复用 Runtime、工具校验、引用检查和成本记录，各自持有独立的 Session 和原著。

做第一个实验时，先尝试回答三个问题。

1. Epicurus 能看到 Epictetus 刚搜到的候选段落吗？默认不能。若允许传递证据，要显式定义消息与接收权限。
2. 如何知道对话改善来自同伴质询？保持问题、模型、材料、轮数和预算尽量一致，只改变谁能读到谁的消息。
3. 为什么不能把完整聊天记录直接给所有角色？共享历史可能绕过拓扑限制，让原本独立的 Agent 互相影响。

角色抽象见 [02.1.1](30-agent-profile.md)。早期聊天路由和主动澄清的后续研究见 [Agent Memory Lab](agent-memory-lab.md#lessons-and-open-work)。辩论中的通信消融见 [02.6.3.3](55-communication-ablation.md)。

## 7. 离线复习

以下命令在 **Symposion** 根目录执行。第一条观察进程内的历史，第二条对比有无近期对话，第三条复现工具错误恢复。要检查窗口外的召回和 R07 路由，请用 [Agent Memory Lab 的离线示例](agent-memory-lab.md#try-both-offline)。

```sh
PYTHONPATH=src .venv/bin/python -S -m unittest tests.agent.test_chat
PYTHONPATH=src .venv/bin/python -S -m unittest tests.agent.test_task_intent
PYTHONPATH=src .venv/bin/python -S -m unittest tests.agent.test_action_recovery
```
