# Symposion 项目计划

让不同哲学家依据各自原著提出论证、互相质疑，并引导用户继续思考。用同一组问题、角色和模型比较不同协作结构，观察论证质量和成本如何变化。

**Current milestone** [02.11 · Dialogue & Interaction Refinement](#0211--dialogue--interaction-refinement). Next is **02.11.5.3A.13 · P2 · Semantic Response Evaluation**. [P1.5](#2027-01-02--021153a12a-belief-revision-decoupling-experiment) leaves strict v5 in regular debates. Check whether replies address the peer and support any public change. See the [implementation sequence](TODO.md#0211--dialogue--interaction-refinement).

[02.10 · Architecture Consolidation](#0210--architecture-consolidation) is complete through [02.10.5 Architecture Documentation](#2026-12-29--02105-architecture-documentation). Start with the [three-round walkthrough](docs/architecture/multi-agent.md) or see the [completed sequence](TODO.md#0210--architecture-consolidation).

[02.9 · MAS Architecture Refactoring](#029--mas-architecture-refactoring) is complete through [02.9.9 Compatibility](#2026-12-29--0299-compatibility). See [Python import changes](docs/archive/python-imports.md) for script migrations.

02.8 Single Agent Memory Migration 已完成。[交接指南](docs/archive/agent-memory-lab.md)列出两边的命令、课程和数据边界。Symposion 保留单轮执行、进程内聊天、辩论记忆和工作台。命名聊天、结构化摘录、E5 和五项单人评测移至独立项目 `agent-memory-lab`。后续实验见 [TODO](TODO.md)。

02.UI.9 Memory Visualization 已完成。02.UI.9.1 [记忆配置](docs/guides/user-guide.md#memory-configuration)、02.UI.9.2 [记忆检查器](docs/guides/user-guide.md#memory-inspector)、02.UI.9.3 [共享记忆](docs/guides/user-guide.md#shared-memory)、02.UI.9.4 [检索追踪](docs/guides/user-guide.md#retrieval-trace)和 02.UI.9.5 [记忆演化](docs/guides/user-guide.md#memory-evolution)已覆盖配置、存储、使用与版本变化。02.6.4 回放、02.UI.1–8 实时工作台与 02.7 MAS Memory 已完成。[记忆评测](docs/research/evaluation.md#debate-memory-cost-and-effectiveness)补评后有 8/11 条有效评分，仅 2 组具备三种策略的完整评分，保留全历史默认值。P03 评分失败和扩大复测列入支线。02.6.2.5 人工校准可选。02.3.5.6 的语义验收转入 02.6.2。02.2 的固定三轮流程保留为对照组。勾选表示该条交付已完成。父项下仍有未完成的子项时保持未勾选。原有工程细节参见 [TODO.md](TODO.md)，教学材料参见 [docs/README.md](docs/README.md)。

## 主线

### 00 · 项目与实验设计

- [x] [00 · MAS 架构与实验问题](docs/research/experiment-design.md#research-questions) — 协作方式容易和模型、工具差异混在一起。学习单 Agent、独立、集中式、去中心化和混合结构，建立可控比较的思路。

### 01 · Single Agent

Phase 01 records the original experiments. Since [02.8](docs/archive/agent-memory-lab.md), run the persistence, extraction, semantic recall and chat routing exercises in Agent Memory Lab. Symposion retains the [turn loop and history window](docs/architecture/single-agent.md) and shared tool policies.

- [x] [01.1 · Action Loop](docs/single-agent/agent-loop.md#agent-loop) — 一次生成无法根据工具结果调整。用脚本串起 State、Policy、Action 和 Observation，由 Runtime 控制执行与终止。
- [x] [01.2 · LLM Policy](docs/single-agent/agent-loop.md#llm-policy) — 脚本只能走预设路径。让模型根据 State 选择动作，解析并校验调用后交给 Runtime。
- [x] **01.3 · 原著检索与评估** — 哲学观点需要可追溯的文本依据。
  - [x] [01.3.1 · Corpus 与 Passage](docs/single-agent/knowledge-retrieval.md#corpus-and-search) — 引用需要可定位的来源。为原著片段保存稳定 ID、章节和出处。
  - [x] [01.3.2 · Search、Read 与 BM25](docs/single-agent/knowledge-retrieval.md#corpus-and-search) — 模型需要先定位候选段落，再读取正文。用 BM25 排序，用 ID 精确读取。分词、评分和局限见 [BM25 专题](docs/single-agent/bm25.md)。
  - [x] [01.3.3 · Agentic Retrieval](docs/single-agent/knowledge-retrieval.md#agentic-retrieval) — 一次搜索可能不足。让模型按观察改写查询并选择段落，只允许引用本轮实际读过的 ID。
  - [x] [01.3.4 · 原著导入](docs/single-agent/knowledge-retrieval.md#ingestion) — 三条教学段落覆盖有限。导入 Mill 原著，记录来源、切分规则与校验值。
  - [x] [01.3.5 · Model Adapter](docs/single-agent/agent-loop.md#model-adapter) — Provider 的接口和配置不同。统一请求接口，在项目配置中加载独立的 DeepSeek 密钥及模型设置。
  - [x] [01.3.6 · Retrieval Evaluation](docs/single-agent/knowledge-retrieval.md#retrieval-evaluation) — 最终回答好坏难以定位到检索环节。单独评估排序、召回和失败样本，保留人工标注入口。
- [ ] **01.4 · 多轮对话、记忆和意图** — 后续问题会引用过去的立场，也可能需要切换证据来源。
  - [x] [01.4.1 · Turn 与 Session](docs/single-agent/conversation.md#multi-turn-conversation) — 单轮 State 无法支持追问。Session 保留历史，每个 Turn 重建行动状态和预算。
  - [x] [01.4.2 · Short-term Memory](docs/single-agent/conversation.md#history-window) — 全量历史随会话增长。用 Full History 和 Sliding Window 比较本轮可见的上下文。
  - [x] [01.4.3 · SQLite 会话持久化](docs/archive/agent-memory-lab.md#session-persistence) — 退出进程会失去历史。保存并恢复命名会话，重新选择要发送给模型的上下文。
  - [x] **01.4.4 · Structured Memory** — 对话原文保留事件经过，长期召回还需要知道谁说了什么、以何种态度说。
    - [x] [01.4.4.1 · Schema 与 Validator](docs/archive/agent-memory-lab.md#structured-memory) — 转述或假设容易被当作用户立场。区分 MemoryCandidate 和 Memory，校验出处、原文和字段。
    - [x] [01.4.4.2 · Extraction Policy](docs/archive/agent-memory-lab.md#extraction) — 并非每轮都有值得记忆的内容。让 LLM 从已完成的 Turn 提取观点、定义、异议或待解问题。
    - [x] [01.4.4.3 · Memory Persistence & Session Integration](docs/archive/agent-memory-lab.md#memory-persistence) — 候选摘录需要绑定原轮次。完成 Turn 后提取、校验并独立保存记忆，保留已成功的对话。
    - [x] **01.4.4.4 · Memory Retrieval & Context Injection** — 滑动窗口以外的观点仍可能是当前问题的证据。
      - [x] [01.4.4.4.1 · Semantic Retrieval](docs/archive/agent-memory-lab.md#semantic-retrieval) — 同一观点可有不同表述。用语义向量寻找旧摘录，另整理 [Memory Retrieval 调研](docs/research/memory-retrieval.md)。
      - [x] [Embedding Adapter](docs/archive/agent-memory-lab.md#semantic-retrieval) — Query 与摘录需处于同一向量空间。接入 multilingual-e5-small，区分 query 和 passage 输入。
      - [x] [Cosine Ranking](docs/archive/agent-memory-lab.md#semantic-retrieval) — 编码后仍要决定先读什么。计算余弦相似度，对窗口外候选取 Top-K。
      - [x] [Embedding Cache](docs/archive/agent-memory-lab.md#semantic-retrieval) — 重复编码旧摘录增加开销。用 SQLite 按摘录内容与模型版本复用向量。
      - [x] [01.4.4.4.5 · Context Injection](docs/archive/agent-memory-lab.md#context-injection) — 找到的摘录要进入模型请求。带上来源与轮次，在同一 Turn 的决策之间复用召回结果。
    - [x] **01.4.4.5 · Memory Evaluation** — 记忆出错可能发生在提取、检索或作答，分层比较才能定位。
      - [x] [01.4.4.5.1 · Benchmark Dataset](docs/archive/agent-memory-lab.md#memory-benchmark) — 普通追问难以覆盖立场变化和证据缺失。构造参考摘录、提问和负例。
      - [x] [01.4.4.5.2 · Extraction Evaluation](docs/archive/agent-memory-lab.md#extraction-evaluation) — 引文找对也可能打错标签。分别检查逐字匹配、标签、遗漏和多提。
      - [x] [01.4.4.5.3 · Memory Retrieval Evaluation](docs/archive/agent-memory-lab.md#retrieval-evaluation) — 提取误差和排名误差会叠加。分别用参考记忆和提取记忆测 Precision、Recall 与 MRR。
      - [x] [01.4.4.5.4 · End-to-End Memory Evaluation](docs/archive/agent-memory-lab.md#answer-evaluation) — 找齐证据后仍可能答错。对比 Full、Window、Recall，用 LLM-as-Judge 检查答案，区分执行失败和评分失败。
      - [x] [01.4.4.5.5 · Ablation Study & Cost Analysis](docs/archive/agent-memory-lab.md#memory-costs) — 上下文变短时调用次数仍可能增加。记录 token、缓存、调用与延迟，比较已有策略及其成本。
  - [ ] **01.4.5 · Intent Routing & Active Clarification** — 查原著、追问旧观点和比较双方立场需要不同的证据。已完成的能力随 Phase 01 交付，显式路由等后续工作列入支线。
    - [x] [01.4.5.1 · 隐式路由](docs/archive/agent-memory-lab.md#agentic-routing) — 纯对话问题也可能触发原著检索。通过工具描述让模型判断当前需要的证据来源。
    - [x] [01.4.5.2 · Task-aware Action Space](docs/archive/agent-memory-lab.md#agentic-routing) — 固定注入旧记忆会浪费上下文。允许模型按需召回，动态开放对话或原著动作。
      - [x] [01.4.5.2.1 · Structured Retrieval Intent](docs/archive/agent-memory-lab.md#retrieval-intent) — 相似度难区分谁的观点、最初还是当前。给召回增加主体、时间、类型、关键词和证据范围。
      - [x] [01.4.5.2.2 · Routing Evaluation](docs/archive/agent-memory-lab.md#routing-evaluation) — 选错路、证据错和回答失败需要分开统计。重复运行 R01–R09，记录行为、证据、完成率和成本。
      - [x] [01.4.5.2.3 · Output Validation & Self-Correction](docs/single-agent/tool-execution.md#answer-validation) — 无效字段或引用使一轮失败。复用已有证据，让模型在限定次数内修正最终动作。
      - [x] [01.4.5.2.4 · Multiple Tool Call Handling](docs/archive/agent-memory-lab.md#hybrid-retrieval) — 混合问题需要两类证据，同批工具也可能互相依赖。允许兼容动作组合执行，按动作扣减预算。
      - [x] [01.4.5.2.5 · Tool Registry & Generic Execution Policy](docs/single-agent/tool-execution.md#tool-registry) — 新增工具容易增加硬编码分支。用 ToolSpec 声明工具条件、状态写入和批处理能力。
      - [x] [01.4.5.2.6 · Action Validation & Recovery](docs/single-agent/tool-execution.md#action-recovery) — 重复读或读取未发现的段落会中止一轮。执行前拒绝非法动作，保持 State 并限次重新规划。
    - [x] [01.4.5.3.1 · Task Intent Schema & Goal Representation](docs/single-agent/tool-execution.md#task-intent) — 单步动作无法表示整轮目标。用 TaskIntent 表达证据需求，用 GoalCheck 检查已满足的条件与缺口。
- [x] [01.6 · Single Agent 总结](docs/archive/agent-memory-lab.md#r07-walkthrough) — 进入 MAS 前需要可复用的单 Agent 基线。复盘执行、状态、记忆、评估结果与遗留任务。原 01.5 角色抽象移至 02.1.1。

### 02 · Multi-Agent System

- [x] **02.1 · Independent Baseline** — 要衡量交流的作用，先建立各角色独立作答的基线。
  - [x] [02.1.1 · Agent Abstraction & Profile](docs/multi-agent/agent-profile.md#agent-profiles) — Mill 身份原先绑定在提示词与记忆中。抽象 Profile，复用 Runtime 并隔离角色的 Session、Corpus 和记忆。
  - [x] [02.1.2 · Philosopher Corpus Construction](docs/multi-agent/agent-profile.md#philosopher-corpora) — 新角色需要各自的原著依据。完成 Epictetus 与 Epicurus 两套语料，每套 20 节，已核对来源、节号和文件校验值。
  - [x] [02.1.3 · Independent Multi-Agent Execution](docs/multi-agent/agent-profile.md#independent-openings) — 手动运行多个角色难以核对过程。用确定性调度器分发同一问题、收集开场和成本，并完成 DeepSeek 试跑。
  - [x] **02.1.4 · Agent Isolation Verification** — 两份不同的回答无法证明上下文隔离。交换执行顺序，检查实际请求中的回答、检索、历史与引用边界。
- [x] **02.2 · Message Protocol & Communication** — 共享整份历史会让通信权限失去作用。
  - [x] **02.2.1 · 消息格式** — 质疑需要指向具体论证。定义发送者、接收者、轮次、消息类型、目标 ID 和引用 ID。
  - [x] **02.2.2 · Inbox 与可见性** — 同一轮的执行顺序可能影响先看到什么。用已完成轮次的快照计算私有 Inbox，对照实际模型请求验证权限。
  - [x] **02.2.3 · 公共辩论流程** — 各拓扑需要可比较的交互。固定独立开场、质疑、回应与修订的轮次和结束条件，记录可回放事件。
- [ ] **02.3 · Decentralized Debate** — 消息能送达，但预设的发言类型无法保证双方真正回应彼此。逐步让 Agent 自主决定如何交流。
  - [ ] **02.3.1 · Structured Argument Representation** — 长篇发言难以定位争点。为主张和前提分配 ID，关联原著证据、推论与适用限制。
    - [x] **离线实现与验证** — 轻量论证图、逐节点引用、确定性渲染、结构化协议模式与目标 ID 校验已实现；离线测试通过，02.2 baseline 请求与回放保持不变。见 [结构化论证](docs/multi-agent/argumentation.md#structured-arguments)。
    - [x] **校验与指标修复** — 拒绝仅问题节点有引用的图，限定质疑与回应的目标，精简结构化 Inbox，并记录首次通过与修正结果。
    - [x] **真实试跑** — DeepSeek 六次发言首次通过五次，修正一次后全部完成，回放通过。成本见下方变更记录。
    - [ ] **语义与下游验证** — 用 02.3.2 的固定样本检查归属、条件和推论，比较同一开场下的回应，见 [TODO.md](TODO.md)。
  - [ ] **02.3.2 · Peer Argument Understanding** — 容易把自己的推断当成对方的主张。复述对方的观点和理由，指向原消息中的具体论点，标明不确定之处。
    - [x] **私有复述与争点绑定** — 独立阅读最新公开论证，记录归属、理由、条件与疑点。验证私有边界、目标一致性与调用计量。见[学习文档](docs/multi-agent/deliberation.md#peer-understanding)。
    - [x] **阅读失败恢复** — 增加结束原因与调用数诊断，无效阅读输出最多重试一次，离线反例已通过。
    - [x] **推论编号** — 由程序分配新推论 ID，保留节点与已发布引用，离线验证通过。
    - [x] **单步构图修正** — 首次构图失败后限制重试结构，离线验证争点、证据和单次重试约束。
    - [x] **真实三轮试跑** — understanding-03 完成六次发言，四次阅读均通过结构校验，一次单步修正成功。
    - [ ] **语义对照** — 对照必要与充分条件，回放旧开场，分别检查原著解读、复述和回应是否对准同一理由。
  - [x] **02.3.3 · Dialogue Act Selection** — 固定要求反驳会忽略共识和歧义。由 Agent 根据理解选择质疑、澄清、认可、索要证据或修订，并说明理由和目标。
    - [x] **行为选择与执行** — 阅读后结合己方上次论证选择七种行为之一，私有理由与公开标签分开保存。离线验证见[学习文档](docs/multi-agent/deliberation.md#dialogue-acts)。
    - [x] **真实试跑** — acts-01 已复核选择、发言、追问与成本。跨题行为选择和修正保真度留给 02.6。
  - [x] **02.3.4 · Belief Revision** — 换种说法容易被误判为改变立场。对照前后主张，说明保留、收窄或撤回了哪个前提，以及哪条消息促成判断。
    - [x] **02.3.4.1 · Schema** — 局部节点编号会重复。用开场消息和节点生成稳定 ID，跟踪来源和有效状态。
    - [x] **02.3.4.2 · Initialization** — 转述可能混入己方立场。仅从己方开场非原文型主张和假设初始化。
    - [x] **02.3.4.3 · Policy** — 行为标签无法说明立场变化。阅读后独立选择保留、澄清、收窄、撤回或替换。
    - [x] **02.3.4.4 · Validation & Commit** — 提案可能未落实。核对公开节点，双方成功后才更新。
    - [x] **02.3.4.5 · History** — 记录私有提案、触发争点、提交快照与成本，见[学习文档](docs/multi-agent/deliberation.md#belief-revision)。
    - [x] **02.3.4.6 · Evaluation** — 离线覆盖五种操作与失败边界。beliefs-02 六条发言完成，已核对状态继承、语义和成本。
    - [x] **02.3.4.6.1 · 修订句修正** — 有变动句时使用单步构图重试，允许显式引用公开句，离线验证拒绝空前提。
  - [ ] **02.3.5 · Dynamic Termination** — 固定轮数可能过早结束或重复争论。区分共识、分歧已明确、无新增论据和预算耗尽，由 Orchestrator 执行上限，向用户留下一个聚焦未决问题的追问。
    - [x] **02.3.5.1 · 重复追问** — 若双方反复追问同一题设且没有新增理由，将问题交还用户。保留有新论据的追问。
    - [x] **02.3.5.2 · Schema** — 校验双方公开节点与推论引用，重复追问需有跨轮问题证据。
    - [x] **02.3.5.3 · Progress Evaluator** — 评估公开论证的增量与未决问题，记录评估失败。
    - [x] **02.3.5.4 · Policy** — 用轮数上限、最早检查轮次与连续判断约束停止。
    - [x] **02.3.5.5 · Orchestration** — 整轮提交后检查，支持第三轮后继续回应。
    - [ ] **02.3.5.6 · Evaluation** — 已完成日志、独立成本与离线测试。首次试跑仅验证失败处理，待复核有效判断与追问质量。见[教学文档](docs/multi-agent/deliberation.md#dynamic-termination)。
      - [x] **02.3.5.6.1 · 首次真实复核** — termination-01 验证评估无效时继续、成员失败时整轮不提交。
      - [x] **02.3.5.6.2 · 引用与重放** — 记录被拒绝的状态和引用，用已完成轮次重放评估，核对新论据与重复追问。
      - [x] **02.3.5.6.3 · 连续确认** — 首次请求用户输入后继续一轮，检查有无新理由及问题引用是否延续。
      - [x] **02.3.5.6.4 · 真实回放复核** — 三次评估两次校验通过，未触发停止。
      - [x] **02.3.5.6.5 · 判断一致性（离线）** — 区分新增理由与重述，核对双方是否在追问同一个条件。
      - [x] **02.3.5.6.6 · 真实回放对照** — V1 通过 2/3，V2 通过 1/3。两版均未触发语义停止。
      - [x] **02.3.5.6.7 · 引用与不确定性** — 限制可选 ID，区分 uncertain 与 new_arguments。
- [x] **02.4 · Centralized Debate** — 直接交换可能需要有人聚焦最重要的分歧。
  - [x] **02.4.1 · Chair / Supervisor** — 主持角色读取开场并分配有针对性的质疑。Orchestrator 继续负责轮次、权限和预算。
  - [x] **02.4.2 · 中心化转发** — 转述可能丢失前提。保存原消息 ID，检查成员只看到获准内容，并单独记录主持成本。
  - [x] **02.4.3 · 主持试跑** — 核对争点选择、条件保留、回应与成本，见[学习文档](docs/multi-agent/topologies.md#centralized-debate)。
  - [x] **02.4.4 · Communication & Orchestration Refactoring** — 在 Hybrid 前统一通信基础，保留各拓扑的可见性差异。
    - [x] [02.4.4.1 · Unified Message Protocol](docs/multi-agent/communication.md#message-envelope) — 同行发言与主持任务共享消息头，分别校验内容，保持旧 transcript 兼容。
    - [x] [02.4.4.2 · Unified Inbox & Message Routing](docs/multi-agent/communication.md#inbox-routing) — 统一投递入口，按拓扑、收件人和轮次筛选可见消息。
    - [x] [02.4.4.3 · Agent Context](docs/multi-agent/communication.md#agent-context) — 将原问题、轮次和可见消息分开传入，避免主持任务覆盖用户问题。
    - [x] [02.4.4.4 · Shared Orchestration Runtime](docs/multi-agent/communication.md#round-execution) — 提取重复的轮次调度和失败处理，保留各拓扑的决策策略。
- [x] [02.5 · Hybrid Debate](docs/multi-agent/topologies.md#hybrid-debate) — 主持引导和同行交流可能互补，也可能重复。
  - [x] **02.5.1 · 混合路由** — 同时交付同行完整开场与主持任务，按来源追踪每条信息，避免重复纳入上下文。
  - [x] **02.5.2 · 同轮次对照** — 额外思考本身就可能改善答案。给独立组同等机会做自我质疑，并保留各组的原始开场。
- [ ] **02.6 · Topology Evaluation** — 单次成功运行无法说明哪种结构更好。实验设计见 [MAS experiment](docs/research/experiment-design.md#original-proposal)。
  - [x] **02.6.1 · 题集与复跑** — 单题结论容易受题型影响。用文本解释、道德困境和现代应用三类问题，固定模型、角色、语料与轮次并重复运行。
    - [x] [02.6.1.1 · 同轮次批量运行](docs/research/evaluation-methodology.md#topology-pilot) — 用同一题集轮换四组顺序，记录每场配置、原始发言与成本，支持中断续跑。
    - [x] **02.6.1.2 · 分阶段统计** — 双方独立开场就可能失败。分别报告整场完成率、开场后的完成率和四组齐全的对照。
    - [x] **02.6.1.3 · 真实基线** — 复核 DeepSeek Flash 的 24 场记录，核对原始发言、缺失原因及修正分布。
  - [ ] **02.6.2 · 论证与提问质量** — 一致性不能代表论证改进。盲评文本支持、是否准确理解对方、回应是否推进争论，以及追问是否明确。
    - [x] [02.6.2.1 · Evaluation Dataset Builder](docs/research/evaluation-methodology.md#dataset-builder) — 从 transcript 重建每次成功发言、本轮引文原文和可见讨论内容。单独保留配对、来源及失败记录。
    - [x] [02.6.2.2 · Evaluation Rubric & Schema](docs/research/evaluation-methodology.md#evaluation-rubric) — 定义 0–2 分的原著支持、逻辑、提问、复述与回应标准。独立组单评自我质疑，标明不适用项。
    - [x] [02.6.2.3 · Blind LLM-as-Judge](docs/research/evaluation-methodology.md#blind-judge) — 隐去实验标签，分开评估单次发言与交互，要求评分理由和证据定位。
      - [x] **盲评运行与续跑** — 两份视图独立评分，校验按样本生成的 JSON 结构，保留失败成本。已核对 76 份发言和 34 份交互。
      - [x] **Hybrid 样例复核** — 分开评判节点命中、实际回应、保留限定条件和本轮引文支持。
    - [x] [02.6.2.4 · Quality Improvement Analysis](docs/research/quality-and-cost.md#quality-improvement) — 配对同场同作者的两轮共同指标，比较变化量与自我质疑基线，报告缺失和可比样本数。
      - [x] **结构修正与追问** — 复核 16 次问题节点误入推理与 1 次缺失追问。自我质疑的初次和修正请求均限制为空引用，已离线验证。
    - [ ] **02.6.2.5 · Human Calibration（可选）** — 抽查不同题型的评分和证据，复核 Judge 的偏差。优先检查双方同名节点的归属和分数集中现象。
  - [ ] **02.6.3 · 成本与消融** — 完成率和主持开销可能改变结论。比较相同轮次和相同总 token 预算，并固定开场、单独改变消息可见性。
    - [x] [02.6.3.1 · 分阶段成本](docs/research/quality-and-cost.md#cost-analysis) — 复用 24 场记录，拆分开场、主持、第二轮用量，分别报告全部尝试和完整对照。盲评单列。
    - [x] [02.6.3.2 · 固定开场与证据](docs/research/controlled-experiments.md#fixed-openings-and-evidence) — 每题每次共用一对开场，固定每位作者第二轮可见的原文段落。保留自主检索基线，单列开场失败。
      - [x] **输入选择** — 按原排期选同场第一对完整开场，仅取作者自己开场所引原文。缺组时停止，保留 6 次失败记录。
      - [x] **运行与核对** — 恢复各自私有历史，按当前拓扑重新投递。复用开场用量单列，同一开场只盲评一次。已用真实开场和模拟回答验证 24 场。
    - [x] [02.6.3.3 · 通信消融](docs/research/controlled-experiments.md#communication-ablation) — 同一指派下比较摘录与全文。同一全文下比较自主选题与主持指派。统一回应格式、追问要求和修正预算，保留独立自评基线。
      - [x] **固定输入真实复测** — 共用 6 份 Chair 指派，完成 23/24 场。分题核对 11 对可见性、12 对选题策略和单独运行各组的成本。
    - [x] [02.6.3.4 · 同预算复测](docs/research/controlled-experiments.md#equal-token-budget) — 按相同总 token 上限计入开场、Chair、重复上下文和重试。根据历史用量分布预先确定预算与超限策略，报告实际用量、预算耗尽、完成率与配对质量变化。
      - [x] **历史回放** — 按独立运行成本核对 24 场，在 40,000 tokens 主预算和 35,000、45,000 两档下比较完整场次及配对质量。
      - [x] **逐次计量与停止** — 每场独立扣除开场、主持和每次作者请求的输入与输出。用量未知或越界时停止，保留真实消耗。
      - [x] **真实复测与配对质量** — 24 场中 11 场在预算内完成，80 项盲评通过结构校验，按完整场次比较 22 份回应。
    - [x] **结构修正复测** — 48 次回应有 21 次初答需修正，20 次恢复。未见自评引用或问题节点误入推理报错。
    - [ ] **发言顺序与预算敏感性** — 12 次超限有 11 次落在后发言者。轮换两人顺序，并验证 45,000 tokens 下的覆盖率。
    - [ ] **修正诊断** — 保留两次尝试的追问数量，区分缺失和多余追问，检查未连接论题的节点和无效结论 ID。
    - [ ] **开场检索控制** — 记录查询词与命中段落，检查 T02 词形覆盖，并比较固定证据下的开场成功率。
- [x] **02.6.4 · 辩论回放 UI** — 用本地页面逐步查看执行顺序、可见上下文、论证、预算与盲评，按题次比较四种拓扑。
- [x] **02.6.5 · Architecture Cleanup** — P0 prepared the runtime for 02.7. P1 and P2 concluded in 02.9.
  - [x] **P0 · Before MAS Memory**
    - [x] **02.6.5.1 · Test fixtures and suites** — Remove imports between test modules and split broad suites by behavior. Preserve all test bodies and discovery.
    - [x] **02.6.5.2 · Dependency direction** — Isolate shared models and keep debate-specific decisions in MAS so single-agent execution can evolve independently.
    - [x] **02.6.5.3 · Turn execution** — Separate request construction, debate constraints and recovery from dialogue execution. Verify request parity and retry limits.
    - [x] **02.6.5.4 · Commit boundaries** — Define what survives partial rounds. Verify private turn and public round consistency after a speaker fails.
    - [x] **02.6.5.5 · Memory organization** — Group reusable history, extraction, retrieval and storage while preserving existing sessions and cache behavior.
  - [x] **P1–P2 · Module boundaries** — [02.9](#029--mas-architecture-refactoring) completed 02.6.5.6–10. The [original mapping](#2026-12-29--029-mas-architecture-refactoring) preserves the earlier IDs.
- [x] **02.UI · Live Debate Workspace** — Inspect live debates and saved rounds alongside offline evaluation replay.
  - [x] **02.UI.1 · Runtime Event Protocol** — [Observe](docs/guides/api.md#runtime-events) all four topologies with versioned metadata. Publish routing references after commit and omit private content.
  - [x] **02.UI.2 · FastAPI & Live Event Streaming** — [Serve](docs/guides/api.md#local-debate-api-and-live-streaming) local sessions, committed snapshots and resumable SSE. Verify concurrent readers and owner isolation.
  - [x] **02.UI.3 · Frontend Foundation & Layout** — [Browse](docs/guides/user-guide.md#browser-workspace) saved sessions, inspect committed arguments and sources, and navigate rounds on desktop and mobile.
  - [x] **02.UI.4 · Live Debate & Session Management** — [Launch, watch and resume](docs/guides/user-guide.md#browser-workspace) sessions with explicit live consent and committed round snapshots.
  - [x] **02.UI.5 · Agent Inspector** — [Inspect](docs/guides/user-guide.md#agent-inspector) live tools, committed actions and verified citations by speaker and round. Gate private diagnostics separately.
  - [x] **02.UI.6 · Interactive Topology Visualization** — [Explore](docs/guides/user-guide.md#interactive-topology) committed deliveries by round and participant. Trace chair assignments and peer responses back to their sources.
  - [x] **02.UI.7 · Argument Graph & Belief Evolution** — [Trace](docs/guides/user-guide.md#argument-graph-and-belief-evolution) structured claims, warrants and citations. Reveal private commitments through a selected round with separate consent.
  - [x] **02.UI.8 · Metrics & Execution Timeline** — Compare [committed usage](docs/guides/user-guide.md#metrics-and-execution-timeline) across rounds and inspect timing, retries and failures in the latest run.
  - [x] **02.UI.9 · Memory Visualization** — Let a presenter follow a speaker's memory from configuration to evidence use in the existing workspace.
    - [x] **02.UI.9.1 · Memory Configuration** — [Choose a mode](docs/guides/user-guide.md#memory-configuration) at launch and explain which earlier rounds are eligible. Show the saved mode in the Inspector and on resume. Keep private limits and retrieved records out of public summaries.
    - [x] **02.UI.9.2 · Memory Inspector** — A belief timeline omits peer readings. [Inspect](docs/guides/user-guide.md#memory-inspector) one owner's active claims and interpretations through a committed round after separate confirmation. Open each public source or focus in Arguments.
    - [x] **02.UI.9.3 · Shared Memory** — [Inspect](docs/guides/user-guide.md#shared-memory) agreements and published questions visible to a speaker or Chair through a committed round. Trace every endorsement and question to its public argument.
    - [x] **02.UI.9.4 · Retrieval Trace** — A saved mode cannot tell us what entered a request. [Inspect](docs/guides/user-guide.md#retrieval-trace) candidate ranks, exclusions, budget and optional memory for a committed answer. Label scripted previews and missing traces explicitly.
    - [x] **02.UI.9.5 · Memory Evolution** — [Trace](docs/guides/user-guide.md#memory-evolution) retained, revised and withdrawn claims across committed rounds. Preserve source and trigger links and respect the selected round on replay.

- [x] **02.7 · MAS Memory** — 支持用户返回讨论，同时保持新实验默认相互独立。
  - [x] **02.7.1 · 记忆归属与权限** — 区分个人历史、对同行的理解、私有立场、讨论共识与争点、用户观点。定义作者、可见范围、更新者和生命周期。
  - [x] **02.7.2 · SQLite 持久化与恢复** — 复用 Phase 01 存储能力，按用户、讨论和 Agent 隔离私有历史、结构化记忆及向量缓存。显式续接时恢复各自的会话和已提交轮次。
    - [x] **02.7.2.1 · SQLite Schema & Debate Store** — Create, list and load named debates per user. Preserve participant order and constrain round, message, memory and vector ownership.
    - [x] **02.7.2.2 · State Serialization** — Round-trip structured answers, messages, private state and coordination decisions.
    - [x] **02.7.2.3 · Atomic Round Checkpoint** — Commit private and public records together. Reject stale writers and roll back partial rounds.
    - [x] **02.7.2.4 · Runtime Restoration** — Validate profiles and corpora, restore committed histories and decisions, and rebuild inboxes.
    - [x] **02.7.2.5 · CLI Resume & Integration Tests** — Support explicit creation, listing and resume. Verify process restart and fresh-run isolation.
  - [x] **02.7.3 · 提取与更新** — 保留发言人、来源消息与轮次。区分转述、认可、修订和撤回，避免把私人判断或失败轮次写成共享结论。
    - [x] **02.7.3.1 · Memory Schema & Provenance** — [Memory records](src/symposion/mas/memory/records.py) reuse Ownership. Resolve the speaker, publication round and local argument references against committed messages after checking access.
    - [x] **02.7.3.2 · Private Memory Extraction** — [Derive](src/symposion/mas/memory/private.py) active commitments and private peer readings from structured turns without extra model calls. Install them on successful commit and rebuild them on resume.
    - [x] **02.7.3.3 · Memory Versioning & Updates** — [Trace](docs/architecture/memory.md#how-can-i-tell-which-version-of-a-belief-is-current) one belief across revisions, peer triggers and withdrawals. Keep the active view separate from the owner's full version history.
    - [x] **02.7.3.4 · Shared Memory & Agreement Validation** — [Track](docs/architecture/memory.md#when-does-a-shared-issue-become-an-agreement) each public question and record a claim only when every speaker explicitly endorses its exact wording in one committed round. Require visibility of every source.
    - [x] **02.7.3.5 · Transactional Memory Integration** — [Commit](src/symposion/mas/persistence/checkpoint.py) new memories alongside their turns and messages. Verify stored records against the evidence before restoring private and shared views.
  - [x] **02.7.4 · 检索与上下文注入** — 先按身份、拓扑和消息可见性筛选，再检索排序。通过 AgentContext 提供获准内容，防止召回绕过 Inbox。
    - [x] **02.7.4.1 · Retrieval Scope & Query** — Build a speaker's query from the debate question, stage and visible focus or assignment. Check the user, debate, committed round, ownership and every source before ranking. Include authorized records rebuilt from older checkpoints.
    - [x] **02.7.4.2 · Memory Selection & Ranking** — [Separate active beliefs from ranked history](docs/architecture/memory.md#which-memories-get-selected). Prefer exact message and node links, then topical overlap and recency. Preserve qualifications and source rounds. Skip duplicates and allow zero hits.
    - [x] **02.7.4.3 · Context Budget & Injection** — [Window the speaker's request](docs/architecture/memory.md#what-fits-in-the-answer-context) on demand. Preserve the current target, assignment, revision and corpus evidence. Add whole, attributed memories within a separate character budget.
    - [x] **02.7.4.4 · Runtime Integration & Regression Tests** — Keep full history as the default. Apply [window or recall settings](docs/guides/cli-reference.md#debate-memory) to speaker answers, restore saved limits and [compare requests](tests/mas/memory/test_debate_context.py) across all four topologies.
  - [x] **02.7.5 · 隔离与效果评测** — 对照全新运行和显式续接，检查重启恢复、跨用户与跨角色泄漏、观点归属、回答连续性及额外成本。
    - [x] **02.7.5.1 · Memory Isolation Evaluation** — [Trace unique markers](docs/guides/cli-reference.md#memory-isolation-evaluation) through candidates, ranking, model requests and public output. Require authorized controls and zero unauthorized observations across identities, topologies, failed rounds and restarts.
    - [x] **02.7.5.2 · Retrieval Dataset & Evaluation** — [Compare ranked and packed evidence](docs/research/evaluation.md#debate-memory-retrieval) on 16 labeled probes. Check belief versions, reader and source attribution, no-hit controls and losses from extraction through packing.
    - [x] **02.7.5.3 · Fixed Debate Prefix & Ablation** — [Freeze the pre-answer state](docs/research/evaluation.md#fixed-debate-prefix-and-memory-ablation) and compare full history, window only and the same window with recall. Preserve all 12 trials, including one failed correction.
    - [x] **02.7.5.4 · Memory-aware Blind Judge** — [Hide strategy labels](docs/research/evaluation.md#memory-aware-blind-judge) and assess continuity, attribution, revision, engagement, memory relevance and grounding on anchored 0–2 scales. Assign N/A locally and track rejected grades separately.
    - [x] **02.7.5.5 · Cost & Effectiveness Analysis** — [Compare paired grades and costs](docs/research/evaluation.md#debate-memory-cost-and-effectiveness) by speaker turn and repetition. Include failed generations, corrections, latency and cache usage. Separate judge costs and empty-recall controls.

- [x] **02.8 · Single Agent Memory Migration** — Focus Symposion on debate memory while preserving the single-agent experiments for independent use.
  - [x] **02.8.1 · Baseline tag** — Verified the annotated local Git tag `pre-single-agent-memory-split` at `91e8ff1`. Local session databases stay outside Git.
  - [x] **02.8.2 · Standalone project** — [Verified](#2026-12-29--0282-standalone-project) the sibling project `agent-memory-lab` with structured excerpts, validation, extraction, recall intent, optional E5 retrieval, vector cache, SQLite storage, pilots, five evaluation commands, tests and lessons.
  - [x] **02.8.3 · Agent runtime** — [Verified](#2026-12-29--0283-agent-runtime) per-speaker sessions, history selection, turn preparation and commit, and corpus tools without single-agent memory imports. MAS still supplies debate memory through its own context.
  - [x] **02.8.4 · CLI and dependency cleanup** — [Verified](#2026-12-29--0284-cli-and-dependency-cleanup) CLI startup without chat memory imports. Removed the migrated flags, five evaluation targets, chat packages, compatibility exports, pilots and semantic extra. Kept in-process chat, debate memory, MAS evaluations and SQLite files.
  - [x] **02.8.5 · Regression checks** — [Verified](#2026-12-29--0285-regression-checks) all four topologies against the tag, including isolation, retrieval, version changes, rollback, cross-version resume and four Memory Inspector views.
  - [x] **02.8.6 · Documentation and handoff** — [Mapped](docs/archive/agent-memory-lab.md) Phase 01 lessons, commands, data and open experiments to their owners. [Verified](#2026-12-29--0286-documentation-and-handoff) local links, CLI examples and offline replays.

### 02.9 · MAS Architecture Refactoring

- [x] **02.9 · MAS Architecture Refactoring** — Keep one application with explicit boundaries between debate rules, adapters, experiments and presentation.
  - [x] **P0 · 02.9.1 · Unified Debate Configuration** — CLI, web and saved sessions used to check different subsets of debate rules. They now resolve one [DebateConfig](src/symposion/mas/config.py) before dispatch.
    - [x] Share topology, speaker, capability, termination and memory rules. Preserve CLI prerequisites and web shortcuts.
    - [x] Use the same configuration for execution and saved sessions. Preserve legacy full history, explicit live consent and completed replay.
    - [x] [Compare equivalent inputs](tests/mas/test_debate_config.py) across entry points and reject invalid combinations before starting a run.
  - [x] **P1 · Package boundaries**
    - [x] **02.9.2 · MAS Package Organization** — Split the flat package into [five subsystems](docs/architecture/overview.md#mas-package-guide) around the shared round runtime.
      - [x] Group schedules under topology, message delivery under communication and private decisions and progress checks under deliberation.
      - [x] Separate memory rules from round persistence. Compare committed records, visibility and restored speaker views with the pre-move baseline.
      - [x] Update callers and lesson links. Verify legacy paths during the move and [supported exports](tests/mas/test_mas_packages.py) after the 02.9.9 review.
    - [x] **02.9.3 · Evaluation** (02.6.5.7) — [Group experiments by domain](docs/research/evaluation.md#evaluation-package-guide) so debate memory can run without importing topology experiments.
      - [x] Separate topology, debate memory and corpus retrieval. Keep the termination replay and command registry at the package root.
      - [x] Share grading, evidence checks, saved attempts, fingerprints, usage and ranking metrics. Keep experiment-specific scores, prompts and retries local.
      - [x] [Test dependency boundaries and fingerprints](tests/evaluation/test_evaluation_packages.py). Compare existing reports, judge inputs and offline HTML against the pre-move baseline.
    - [x] **02.9.4 · Tools** (02.6.5.6) — [Group speaker tools by capability](docs/architecture/overview.md#speaker-tools) while keeping the execution policy shared.
      - [x] Place schemas, validation, handlers and custom decoders with search, read, prose answer and structured answer. Keep the single-passage format and graph repair local to their tools.
      - [x] Build ordinary and correction requests through `ToolSpec.schema`. Preserve registration order and speaker-specific registries. [02.9.9](docs/archive/python-imports.md#speaker-and-debate) retired the temporary `agent.tool_registry` path.
      - [x] [Verify](tests/agent/test_tool_registry.py) custom registration, request isolation, batch order, rejected actions and bounded retries. Compare scripted turns, resume and evaluation outputs with the pre-move baseline.
    - [x] **02.9.5 · CLI and demo removal** (02.6.5.8) — [Separate command adapters](docs/architecture/overview.md#command-adapters) and require a model for new replies.
      - [x] Load only the selected [command](src/symposion/cli/__init__.py) or [evaluation target](src/symposion/cli/evaluate.py). Test help and installed entry points.
      - [x] Remove scripted speaker and Chair decisions, static browser conversations and preview launch options. Keep model-backed policy, chat, debate and [peer reading](examples/peer_understanding.py).
      - [x] [Check explicit approval](tests/cli/test_cli.py) for model use, [completed replay and interrupted resume](tests/cli/test_debate_sessions.py), archived read-only sessions and [API permissions](tests/web/test_workspace.py). Compare offline evaluation outputs and update affected lessons.
  - [x] **P2 · Navigation and maintenance**
    - [x] **02.9.6 · Frontend and replay** (02.6.5.9) — [Group workspace features](docs/architecture/overview.md#live-workspace-and-offline-replay) and isolate [offline HTML replay](docs/research/evaluation.md#debate-replay-ui).
      - [x] Separate [session selection](frontend/src/app/useSessions.ts) from [debate events](frontend/src/debate/useDebate.ts). Keep each view with its styles and supporting logic.
      - [x] Split the [export command](src/symposion/cli/ui.py), [batch loader](src/symposion/replay/loader.py) and [renderer](src/symposion/replay/renderer.py). Reuse topology validation. [02.9.9](docs/archive/python-imports.md#evaluation-and-replay) retired the temporary `evaluation.viewer` path.
      - [x] Build the workspace, check [session selection](frontend/tests/sessions.test.mjs) and [replay exports](tests/replay/test_replay.py), and compare recorded HTML from source and an installed wheel.
    - [x] **02.9.7 · Tests** — [Group suites by subsystem](tests/README.md) and preserve test discovery.
      - [x] Follow the [MAS](tests/mas/) and [evaluation](tests/evaluation/) package boundaries. Update lesson links and focused test commands.
      - [x] Split the [web suite](tests/web/) by behavior and share the [temporary HTTP server](tests/fixtures/live_api.py). Keep buffer tests independent of optional UI dependencies.
      - [x] Compare discovered methods, bodies and skip conditions with the pre-move inventory. Run the full suite and focused checks with and without UI dependencies.
    - [x] **02.9.8 · Documentation** (02.6.5.10) — Refresh paths and distinguish current architecture from historical lessons. Check local links and examples.
      - [x] Organize the [guide index](docs/README.md#current-system) by task. Preserve lesson numbers and point earlier chat memory experiments to [Agent Memory Lab](docs/archive/agent-memory-lab.md).
      - [x] Trace a request through the [current packages](docs/architecture/overview.md#repository-map). Distinguish [saved sessions](docs/architecture/overview.md#where-the-data-lives) from [recorded experiment batches](docs/research/evaluation.md#recorded-batches-and-new-runs).
      - [x] Check local links, CLI examples and selected offline workflows. Verify debate and resume examples with a local model fixture.
    - [x] **02.9.9 · Compatibility** — Audit forwarding modules and callers. Verify supported imports before retiring any old path.
      - [x] [Map previous imports](docs/archive/python-imports.md) and migrate runtime, example and test callers to their defining packages. Retain explicit shared type and tool schema exports.
      - [x] Retire temporary module redirects and prevent [offline scorers](tests/evaluation/test_evaluation_packages.py) from importing debate schedules.
      - [x] Check [CLI discovery](tests/cli/test_cli.py), package exports, offline results and [session recovery](tests/cli/test_debate_sessions.py) from source and installed wheels.

### 02.10 · Architecture Consolidation

- [x] **02.10 · Architecture Consolidation** — Give new debates one predictable path for studying how agents respond to each other and remember earlier arguments.
  - [x] **02.10.1 · Primary Debate Architecture** — [Share one default](src/symposion/mas/config.py) across the terminal and workspace for new debates.
    - [x] Use two Decentralized speakers, structured arguments, private peer readings, belief revision and dialogue act selection. Keep the Python runtime responsible for delivery and atomic round commits.
    - [x] Start with an opening and two response rounds using full history. Allow optional recall and dynamic termination. Preserve matched rounds and saved configurations. Explicit topology selection for new debates ended in 02.10.3.
    - [x] [Verify](tests/mas/test_debate_config.py) equivalent CLI, API and browser defaults, peer decisions and committed memory, third-round recall, model consent and replay.
  - [x] **02.10.2 · Experimental Topology Isolation** — Keep Independent, Centralized and Hybrid available as controls. Separate experiment dispatch from the primary path and verify existing datasets and replays.
    - [x] Route [direct peer debates](src/symposion/mas/runner.py) to their schedule and [share control dispatch](src/symposion/mas/topology/experiments.py) between historical sessions and matched evaluations.
    - [x] Decouple [saved Chair assignments](src/symposion/mas/communication/messages.py) from Chair execution. Keep SQLite, transcript formats, delivery rules and memory access unchanged.
    - [x] [Check imports](tests/mas/test_mas_packages.py) in fresh processes, recover older sessions and compare saved datasets, reports and offline replays.
  - [x] **02.10.3 · CLI & Configuration Simplification** — Fix new CLI, API and workspace debates to Decentralized. Keep the other three schedules available for evaluation and existing sessions.
    - [x] Remove the topology selector from the [CLI](src/symposion/cli/debate.py), [request schema](src/symposion/web/api.py) and [launch form](frontend/src/debate/LaunchDialog.tsx) (moved from 02.10.4). Reject obsolete inputs before generation.
    - [x] Group [session, memory, round, output and advanced options](docs/guides/cli-reference.md#debate-options). Keep a three-round default and allow explicit opt-outs without changing saved debates.
    - [x] Check the launch form, help, invalid requests, [old session recovery](tests/cli/test_debate_sessions.py), transcript export and matched evaluation.
  - [x] **02.10.4 · UI Simplification** — Put the question and speakers first in the [workspace](docs/guides/user-guide.md#browser-workspace). Selector removal was completed in 02.10.3.
    - [x] [Suggest a session name](frontend/src/shared/labels.ts) from the question, number duplicates in the library and allow a manual override.
    - [x] Collapse model, deliberation and memory controls in the [launch form](frontend/src/debate/LaunchDialog.tsx). Keep the round range, memory mode and paid usage confirmation visible.
    - [x] Check default and customized launches, narrow screens and resume from a saved experimental session.
  - [x] **02.10.5 · Architecture Documentation** — Trace one direct exchange through messages, decisions, memory and recovery. Keep the historical topology lessons linked as experiments.
    - [x] Follow [one recorded Decentralized exchange](docs/architecture/multi-agent.md) across three rounds and distinguish private decisions from published arguments.
    - [x] Connect the example to the [current launch path](docs/architecture/overview.md#repository-map), memory policies, checkpoint and [recovery tests](docs/architecture/multi-agent.md#verify-the-flow).
    - [x] Separate [historical comparisons](docs/README.md#historical-topology-experiments) from the default reading path and check diagrams and links.

### 02.11 · Dialogue & Interaction Refinement

- [ ] **02.11 · Dialogue & Interaction Refinement** — Improve the two-speaker exchange before adding guests. Make it possible to follow one question through the discussion.
  - [x] **02.11.1 · Question & Response Tracking** — Reuse public messages and graph references. Keep a single focus on the preceding peer message in this phase.
    - [x] **02.11.1.1 · Question Representation** — Distinguish the [intended respondent](docs/architecture/multi-agent.md#who-should-answer-a-question) from message recipients. Record a peer ID, `user` or `all` per question. Preserve untracked historical questions.
      - [x] Validate the role and audience in the normal and correction paths without a separate model call.
      - [x] Verify public display, delivery, JSONL export, SQLite recovery and historical replay.
      - [x] Exclude explicit peer and open questions from user clarification evidence and the round-limit prompt.
    - [x] **02.11.1.2 · Question-aware Peer Understanding** — Let a reader choose one focus in the latest peer message. Prefer relevant direct questions while keeping premises, assumptions, inferences and open questions available.
      - [x] Filter by delivery and question audience. Exclude user prompts, other speakers' questions and unaddressed historical questions.
      - [x] Preserve the same message and focus through answer correction, publication, private memory, SQLite recovery and evaluation replay.
    - [x] **02.11.1.3 · Question-aware Dialogue Act** — [Choose how to respond](docs/architecture/multi-agent.md#how-can-the-other-speaker-respond) based on the selected peer focus.
      - [x] Offer `answer_question`, `clarify` and `defer` for a question. Preserve the existing acts for claims and inferences.
      - [x] Allow an answer or deferral to stand alone. Direct clarification back to the questioner. Preserve the act and target through correction, publication, resume and evaluation.
      - [x] Assess progress without a follow-up and exclude unsupported requests for user input.
    - [x] **02.11.1.4 · Question Response Tracking** — [Follow a question](docs/architecture/multi-agent.md#how-do-i-follow-one-question) from its source message and local ID to every visible public response.
      - [x] Separate new questions from replies, preserve optional act labels and exclude private plans and failed rounds.
      - [x] Reconstruct the same links in the runtime and saved session API without a separate store. Check historical prefixes, rollback and resume.
    - [x] **02.11.1.5 · Question State & Validation** — Show `unanswered`, `responded` and `answered` with authors and [links to the original arguments](docs/guides/user-guide.md#shared-memory).
      - [x] Derive status from explicit replies visible to the selected reader through the selected round. Keep follow-ups and identical questions separate.
      - [x] Verify access, failed rounds, SQLite recovery, JSONL replay and unlabelled historical questions. An answer act alone cannot establish resolution.
  - [x] **02.11.2 · Explicit Target Selection** — Choose an eligible peer message independently of delivery order. [Measure selection quality](docs/research/evaluation.md#message-selection-pilot) separately from routing validity.
    - [x] **02.11.2.1 · Target Representation & Eligibility** — [List eligible messages](src/symposion/mas/deliberation/targets.py) from the speaker's committed direct inbox. Show their authors, theses and eligible questions with reader-specific status. Resolve an explicit message ID against that snapshot. Leave graph focus to Peer Understanding.
    - [x] **02.11.2.2 · LLM-based Target Selection** — [Select a message](src/symposion/mas/deliberation/targets.py) before choosing a focus. Skip openings and take a single eligible message without calling the model.
      - [x] Offer compact public summaries, reader-specific question status and the speaker's own public position and replies. Let the model choose by ID without a fixed priority.
      - [x] Validate one ID and a private reason. Meter calls and the single allowed correction independently. Verify the handoff to Peer Understanding offline.
    - [x] **02.11.2.3 · Target-aware Runtime & Memory** — [Bind the selected message](docs/architecture/multi-agent.md#which-message-gets-a-response) to each speaker's turn without changing delivery order or the two-speaker schedule.
      - [x] Carry its ID through reading, revision, dialogue act, retrieval, answer correction, publication and question tracking.
      - [x] Keep the graph once outside the window, skip duplicate issues in Recall and use the same focus in frozen requests and blind grading.
      - [x] Recover the public target link on resume. Preserve previous-round routing for sessions without explicit selection.
    - [x] **02.11.2.4 · Persistence & Inspector** — [Inspect the source](docs/guides/user-guide.md#agent-inspector) of a committed reply and recover the speaker's private choice.
      - [x] Save the selection and its reason with the private turn. Verify inbox eligibility, reading and publication on replay without calling the model.
      - [x] Link to the public argument by message and local ID. Reveal the reason only in confirmed diagnostics for the selected contribution. Preserve earlier turns without a recorded reason.
    - [x] **02.11.2.5 · Validation & Regression** — Verify cross-round replies and compare [live target selection](docs/guides/cli-reference.md#target-selection-evaluation) with the previous-round rule.
      - [x] Fail the third commit, resume with a one-round window and answer round 1's `q1` while round 2's `q1` stays unanswered. Recheck access, usage, SQLite, JSONL and frozen prefixes.
      - [x] Recover the original ablation manifest and preserve resumability for intermediate previews that stored a null question addressee.
      - [x] Compare both presentation orders on eight probes. Record order agreement, topical matches, failures, corrections and selection cost.
  - [x] **02.11.3 · Discussion State** — Track unresolved issues, clarifications and persistent disagreement. Require evidence before declaring a question resolved.
    - [x] **02.11.3.1 · Public discussion state** — Derive question resolution, clarification links and repeated objections from the reader's committed messages. Keep response coverage independent.
    - [x] **02.11.3.2 · Answer acceptance** — Let the original questioner explicitly accept an answer. Give the existing selection and deliberation steps the relevant public state without adding a model call.
    - [x] **02.11.3.3 · Inspection & regression** — Trace the evidence in Shared memory. Verify reader isolation, failed rounds, recovery, historical replay and unchanged stop policy.
  - [x] **02.11.4 · Act-aware Response Generation** — Vary response format and retrieval by act while retaining citation checks for textual claims.
    - [x] **02.11.4.1 · Evidence policy** — Separate conversational moves from claims requiring a fresh reading. Pin the rules for new sessions.
    - [x] **02.11.4.2 · Response generation** — Give clarification, evidence requests, deferral and acceptance a short answer format. Keep targets, repair and public graph links intact.
    - [x] **02.11.4.3 · Replay & validation** — Check memory, recovery, source display and frozen evaluations with both kinds of reply.
  - [ ] **02.11.5 · Dialogue Quality Regression** — Compare identical openings for response coverage, direct answers, repetition, relevance and cost. Assess semantic quality separately from reference validity.
    - [x] **02.11.5.1 · Evaluation Dataset & Scenario Builder** — [Verified offline](docs/research/evaluation.md#dialogue-regression-dataset) with eight fixed scenarios, twelve target histories and separate references. Six opening pairs are scheduled across three topics and three policies.
    - [x] **02.11.5.2 · Deterministic Dialogue Metrics** — [Verified offline](docs/research/evaluation.md#deterministic-dialogue-metrics) with separate response and review opportunities, final resolution, repeated links and wording, disagreements, failed attempts, corrections, actions, calls, tokens and latency.
    - [x] **02.11.5.3 · Matched Opening & Controlled Ablation** — [Ran all 18 trials](docs/research/evaluation.md#matched-openings-and-controlled-ablation) across six shared opening pairs. A and B each completed one debate on different openings. C completed none. Saved 24 choices, 21 target continuations and 14 fixed-act attempts.
      - [x] Retain failed openings and charge each additional attempt. Both blocked pairs succeeded on the first retry. Keep every later failure.
    - [ ] **02.11.5.3A · Structured Response Reliability** — Reduce the bookkeeping required of speakers while preserving their control of arguments, evidence and commitments.
      - [x] **02.11.5.3A.1 · Failure Diagnostics & Regression Fixtures** — [Verified offline](docs/research/evaluation.md#structured-response-reliability) on all 44 response turns and 16 original opening turns. Reproduced first failures, corrections, terminal failures and withheld replies with synthetic inputs.
      - [x] **02.11.5.3A.2 · Runtime-owned Field Binding** — [Verified offline](#2027-01-01--021153a2-runtime-owned-field-binding) that direct replies reuse the selected peer focus and resolve an explicit public revision on the first attempt and on correction. Reject conflicting links and invalid references.
      - [x] **02.11.5.3A.3 · Argument Draft & Builder** — [Verified offline](#2027-01-01--021153a3-argument-draft-and-builder) that the runtime assigns local IDs and builds a validated graph from cited claims and explicit dependencies. Both submission and correction support multi-step arguments.
      - [x] **02.11.5.3A.4 · Question & Endorsement Schema** — [Verified offline](#2027-01-01--021153a4-question-and-endorsement-schema) that questions have separate audiences and each explicit endorsement maps to an eligible public claim, including after correction and restoration.
      - [x] **02.11.5.3A.5 · Targeted Recovery** — [Verified offline](#2027-01-01--021153a5-targeted-recovery) that one restricted retry preserves unaffected fields, revalidates the complete answer and records the repair scope and error transition.
      - [x] **02.11.5.3A.6 · Retrieval Recovery** — [Verified offline](#2027-01-01--021153a6-retrieval-recovery) that repeated retrieval after one replan can end with a validated answer from current readings or an explicit decline. Record extra calls and round commits separately.
      - [x] **02.11.5.3A.7 · Reliability Regression** — [Retested all 18 debates](#2027-01-02--021153a7-reliability-regression) with the original openings. All stopped in round two. Only 5 of 36 replies validated and none were published.
      - [x] **02.11.5.3A.8 · Endorsement Eligibility & Repair** — [Verified offline and retested](#2027-01-02--021153a8-endorsement-eligibility-and-repair). Source reports omit endorsement. One retry can correct multiple decisions. Valid second-round replies rose from 5 to 20 of 36, with 6 published.
      - [x] **02.11.5.3A.9 · First-pass Draft Reliability** — [Compared 9 fixed pairs](docs/research/evaluation.md#first-pass-draft-reliability) and counted decision and graph faults before correction. Both formats passed 5/9 initially. Keep v5, which reached 8/9 after correction.
      - [ ] **02.11.5.3A.10 · Representative Draft Controls** — Defer the [worked-example comparison](#2027-01-02--021153a9-first-pass-draft-reliability). Move joint repair to P0 and reuse the representative cases in P1–P2. Keep a prompt-only intervention separate.
      - [x] **02.11.5.3A.11 · P0 · Single-correction scope** — [Verified offline](#2027-01-02--021153a11-single-correction-scope). Reopen the claim draft when both decisions and graph structure fail. Keep narrow patches for isolated errors and the same strict publication checks.
      - [x] **02.11.5.3A.12 · P1 · Relaxed Argument Graph** — [Compared 50 fixed pairs](docs/research/evaluation.md#relaxed-argument-graph). Keep strict v5 after 30 valid answers against 16. Restrict thesis-free moves, independent observations and unknown decisions to the evaluation path.
      - [x] **02.11.5.3A.12A · P1.5 · Belief Revision Decoupling Experiment** — [Compared 30 proposed changes](docs/research/evaluation.md#belief-revision-decoupling). Keep strict v5 after 19 valid embedded answers and 17 with separate statements.
        - [x] Verify the frozen tasks, public wording, author, trigger and citations. Reject stale or mismatched proposals and leave debate state unchanged.
        - [x] Compare paired reliability, structural consistency and cost. Replay both arms offline and reserve semantic support for P2.
      - [ ] **02.11.5.3A.13 · P2 · Semantic Response Evaluation** — Reuse 02.11.5.4 to assess engagement, attribution and support for any change and its conditions. Grade the 11 jointly valid P1 pairs and 13 jointly valid P1.5 pairs separately. Add controls with irrelevant answers and changes to a single premise. Report missing counterparts, structural validity and cost separately.
      - [ ] **02.11.5.3A.14 · P3 · Independent Extraction** — Conditional comparison only if P1–P2 leave unresolved failures. Measure extraction fidelity, unsupported commitments, latency and cost against the same speaker tasks before considering adoption.
    - [ ] **02.11.5.4 · Dialogue Quality Rubric & Blind Judge** — Grade single replies and whole discussions separately. Use 0–2 anchors, N/A for inapplicable dimensions and public evidence references. Hide policy, model, private reasoning and usage.
    - [ ] **02.11.5.5 · Quality, Cost & Regression Analysis** — Pair B–A, C–B and C–A by opening. Report missing trials, quality, failures and cost per effective response. Check whether exchanges resolve, narrow or expose a disagreement without rewarding agreement itself.

#### Proposed expansion after 02.11

- [ ] **02.12 · Agent Registry & Extensibility** — Register guest profiles, corpora and presentation metadata together.
- [ ] **02.13 · Topic & Participant Selection** — Match a debate question to guest expertise and contrasting perspectives.
- [ ] **02.14 · N-Agent Communication** — Extend delivery, target choice and recovery to three or more participants.
- [ ] **02.15 · Dynamic Turn-taking** — Separate the roster from speakers taking the floor and allow silence.
- [ ] **02.16 · Autonomous Termination** — Compare participant decisions with fixed limits and the existing progress assessor.

#### Deferred infrastructure

- [ ] **[Context Budget Manager](TODO.md#deferred--context-budget-manager)** — Extend 02.7.4.3 with model-specific input limits and an output reserve across deliberation, answers and progress checks. Protect the selected target and required evidence when trimming optional history. Track this separately from 02.11.2.

## 支线

### 原著检索与开场质量

- [ ] **人工标注** — Silver 标注的相关性需要核验。复核 Mill 试验集的 100 对查询与段落，优先 Q08、Q10，导出 qrels 后比较人工和 Silver 结果。
- [ ] **开场搜索与论证** — 首次辩论漏读 Epictetus §10 和 Epicurus §5。把它们做成查询改写回归用例，检查回答是否越过引文支持、是否提出明确问题。

### 记忆设计与评估

- [ ] **MAS retrieval follow-up to 02.7.5.2** — Compare semantic candidate generation within the authorized scope against lexical overlap. Check paraphrases (D09), ambiguous words (D10) and long distractors (D13, D15) on additional held-out examples. Keep the fixed baseline for 02.7.5.3.
- [ ] **Revision correction follow-up to 02.7.5.3** — Reproduce the P01 full failure in an isolated fixture. Check exact statement insertion and the `$revision` repair path without changing the frozen trial or loosening validation.
- [x] **Judge evidence follow-up to 02.7.5.4** — Four paired-format requests recovered P04 full. Preserve all earlier attempts and seven grades. P03 remains ungraded.
- [ ] **Judge diagnostics after 02.7.5.4** — Distinguish missing slots and invalid current or older references in offline tests. Store a reason code without raw model output. Keep P03 failures visible.
- [ ] **Replication after 02.7.5.5** — Add distinct questions, repeated speaker turns and a uniform judge format. Compare first-call usage with correction costs. Review P04 attribution and evidence support separately before changing the memory default.

The [Phase 01 chat backlog](TODO.md#phase-01-chat-experiments-transferred-to-agent-memory-lab) moved to `agent-memory-lab/TODO.md` in 02.8.2–6. It covers ownership, extraction, semantic validation, ranking, stale positions, context noise, ablations, grading reliability and live routing controls. The [shared tool follow-up](TODO.md#shared-tool-reliability) stays here.

### 路由与主动澄清

- [ ] **01.4.5.3.2 · Explicit Router** — 隐式工具选择有时会选错证据范围。结合集中式协调任务，测试先形成 TaskIntent 再选择动作。
- [ ] **01.4.5.3.3 · Task Constraints** — 有目标描述仍可能漏掉必要证据。验证任务级约束，定义证据缺失时的报告方式。
- [ ] **01.4.5.4 · Routing Ablation** — 独立路由会增加模型调用。固定历史、工具和预算，比较隐式与显式路由的准确率、完成率、成本和回答质量。
- [ ] **01.4.5.5 · Active Clarification** — 歧义会改变目标，频繁追问又会打断对话。比较澄清判定和直接作答，验证用户回复后能否恢复原任务。

### 工程与扩展

- [ ] **示例和入口整理** — 教学脚本和核心逻辑曾互相依赖。复核示例迁移、Session 与 CLI 职责及文档链接，确保离线演示和真实入口都可用。
- [ ] **框架对照** — 原生实现跑通后，用同一协议对照 LangGraph 的图执行和 OpenAI Agents SDK 的委派与追踪，核验消息可见性及成本。参见 [实现参考](docs/research/experiment-design.md#reading-path)。
- [ ] **扩展角色与题目** — 两位角色只能验证最小通信结构。后续引入更多哲学家，重访 Kant、Mill 与 Aristotle 的承诺和伤害议题，并用至少四位角色测试稀疏通信。

## 计划变更记录

发现问题并决定调整计划时，同步更新主线、任务勾选和相关待办，再按日期追加记录。保留旧记录，任务改号时注明去向。

### 2026-12-22 · 02.3 从固定质疑转向自主选择对话行为

- **观察** — 用户提供的 DeepSeek 运行记录 `runs/debate-04.jsonl` 显示 6 次发言全部完成。第二轮双方主要重述己方立场，第三轮才明确回应对方。单次运行无法确定原因。
- **原计划与调整** — 原 02.3.1「同行质疑与回应」拆到新 02.3.1–3，先定位论点、理解对方，再选择交流行为。原 02.3.2「修订与用户提问」移至 02.3.4–5。保留 02.2 的 Opening → Objection → Reply 作为基线。
- **验证方式** — 固定问题、角色、模型、语料与开场，对比两种策略。用 02.6.2 盲评复述是否准确、回应是否针对具体前提、修订是否有依据，用 02.6.3 比较成本。自主交流尚未实现。

### 2026-12-22 · 02.3.1 结构化论证表示调研

- **证据** — 当前 `DebateMessage` 只有自由文本 `body` 与聚合 `passage_ids`，无法指认对方某个前提；`Answer` 也必须先读完才能引用，但引用没有绑定到具体主张。项目经验表明结构校验能暴露出处错误，却不能让逐字匹配等同于语义忠实。外部调研中，[AIF/IAT](https://www.arg.tech/f/IAT_guidelines_and_tutorials-2023-10.pdf) 区分发言与命题内容，以及 inference、conflict、rephrase 关系；Toulmin 区分 claim、grounds、warrant、qualifier、rebuttal；[IBIS](https://en.wikipedia.org/wiki/Issue-based_information_system) 用问题—立场—论证组织争议；[GroundWork](https://arxiv.org/html/2611.09840) 用类型化论证图并让模型只提交候选、由程序接受。结构化抽取研究同时提示 schema 过宽会降低有效率，JSON 合法也不代表内容忠实。
- **原计划** — 02.3.1 只规定为主张和前提分配 ID 并关联证据、推论与限制，尚未决定采用何种图结构、由哪一步生成、如何校验以及如何兼容 02.2 baseline。
- **决定（提案，尚未实现或验证）** — 保留 02.2 固定轮次协议不变，另设结构化协议模式。论证用轻量有向图表示：节点含稳定局部 ID、role（thesis / premise / assumption / question）、basis（textual / interpretation / application）、单句命题与逐节点 citations；推论边含稳定 ID、premises、conclusion 与非空 warrant，便于后续按节点或推论定位质疑。模型在终结动作中直接生成结构化论证；程序校验 ID 唯一、无悬空或环、引用均来自本轮已读，校验后由结构确定性渲染公共消息 `body`，避免正文夹带未声明主张。若 schema 导致无效输出过高，再比较后置提取；完整 Toulmin/AIF 本体、逐字引文和更多关系留待后续。
- **受影响功能 ID** — 02.3.1（补充方案约束）；依赖定位能力的 02.3.2–02.3.4；02.3.5 复用结构与未决问题；02.2 固定轮次 baseline 保持不变。
- **验证标准** — 离线纯函数测试覆盖序列化与渲染回环，以及重复或悬空 ID、环、缺 thesis、未读或缺失引用、textual 节点无引用等拒绝路径；模拟客户端验证结构化模式请求、私有边界与旧 JSONL 回放，baseline 测试不变。首轮真实试跑记录首次结构有效率、修正次数、输出 token 与延迟；语义忠实度单独评估，不以结构合法替代。

### 2026-12-22 · 02.3.1 结构化论证的判定标准补充

- **证据** — schema 合法、引用存在或 JSON 解析成功都不能证明输出是论证结构；结构化抽取研究指出 validity–fidelity gap，且声明结构旁的正文可能夹带未声明主张。若同伴无法引用节点 ID，或任务不依赖结构仍能完成，表示只是装饰。
- **原计划** — 上一节规定了轻量类型化论证图与确定性校验，并把语义忠实度列为单独评估，但验收标准尚未区分结构合法、语义忠实和下游可用性。
- **决定（提案，尚未实现或验证）** — 02.3.1 的产物必须是唯一内容来源：结构化模式不再并排保留自由正文，公共消息由节点与推论确定性渲染；所有引用绑定到节点，节点与推论 ID 可被后续消息定位。验收分开报告三项：结构合法率；论证语义忠实度（角色、前提与结论关系、warrant、逐节点引文支撑）；下游可用性（同伴能否按 ID 准确定位并回应，行为是否随结构变化）。结构错误由程序拒绝；语义与下游指标先用少量固定样本评测，不以结构通过替代。若同伴无法稳定使用结构，或相对固定文本 baseline 无可观察差异，应视为 02.3.1 方案未达成。
- **受影响功能 ID** — 02.3.1；02.3.2–02.3.4 的验证依赖同一组语义与定位测试。
- **验证标准** — 离线测试确保公共 `body` 仅由结构渲染且无未声明引用；模拟同伴按节点 ID 指定目标、程序拒绝无效目标；首轮真实试跑分别报告结构合法率、语义抽查结果与目标命中及针对性指标，并与固定文本 baseline 比较。语义人工复核仍可选，不阻塞先完成结构实现。

### 2026-12-22 · 02.3.1 结构化论证表示离线实现

- **证据** — 已新增 `mas/argument.py` 的轻量有向图与校验器；`StructuredAnswer` 将结构作为唯一内容来源，`DebateMessage` 强制正文等于确定性渲染且引用等于节点引用并集；结构化 `answer` 工具 schema、`target_refs` 定位、一次修正、私有请求边界和 JSONL 回放均有离线测试。新增测试后全套 203 项测试通过，原有 02.2 文本 baseline 测试与旧消息字段解析保持不变。尚未进行真实模型试跑、语义忠实度评估或下游使用观察。
- **原计划** — 前两条记录为设计提案，尚未实现；本任务按提案实现轻量图，保留 02.2 固定轮次 baseline 并另设结构化协议模式。
- **决定（已实现并离线验证，真实验证未完成）** — 采用 `--structured-arguments` 启用结构化模式；节点含 `role`/`basis`/逐节点引用，推论含前提、结论与 warrant；局部 ID 使用字母加数字以避免与原著 ID 混淆；结构化消息以 `target_refs` 指向目标消息中的节点或推论，程序校验目标存在且可见；新 transcript 写入 `protocol` 与 `argument_schema_version`。语义忠实度、下游使用与真实成本仍为待验证项，不因结构合法而视为已达成。
- **受影响功能 ID** — 02.3.1（离线实现完成，真实验证待做）；02.3.2–02.3.4 可复用节点/推论 ID 与目标校验；02.3.5 可复用结构与问题节点；02.2 baseline 保持不变。
- **验证标准** — 已满足：结构不变量、渲染唯一来源、重复/悬空/环/缺 thesis/未读或缺失引用等拒绝路径、模拟同伴按节点 ID 指定与无效目标拒绝、旧 JSONL 兼容、baseline 回归。待满足：首轮真实试跑的结构合法率、修正次数、输出 token 与延迟，以及语义忠实度和下游使用评估（已同步至 TODO.md）。

### 2026-12-23 · 02.3.1 收紧固定轮次的结构校验

- **证据与原计划** — 原先只要求聚合引用非空、目标 ID 存在。Mock 反例中只有追问带引用，双方只回应 q1，六条消息仍能通过。请求还同时携带图和渲染正文，最终成功会掩盖重试。
- **决定** — 02.3.1 要求非问题节点至少有一处引用，固定质疑和回应仅指向前提、假设或推论。结构化请求只传图与消息元数据，完整正文保留在 transcript。02.3.3 再按自主对话行为定义目标范围。
- **验证** — 离线测试覆盖非法目标、引用反例、修正成功与失败、请求去重及回放。真实通过率、成本差异和语义质量仍待验证。

### 2026-12-23 · 02.3.1 首轮真实试跑与 02.3.2 验收重点

- **证据** — 同题同模型，文本 debate-04 与结构化 structured-01 的调用分别为 34 / 37 次，输入 92,335 / 154,907 tokens，输出 6,776 / 8,321 tokens，发言耗时合计 49.86 / 55.54 秒。开场和检索轨迹不同，不能单独归因于协议。
- **原计划与决定** — 原计划按 ID 复述对方。四条回复的目标引用均合法，但 2-epicurus 的 a1 将对方的可控性区分归入己方。02.3.2 增加归属和条件保留检查，02.3.1 的语义验证留待联测。
- **验证方式** — 固定对方开场，改变一个前提，检查复述能否正确标明说话者、保留限定条件，并随该前提变化。单独检查从快乐上限推到幸福必要条件时是否标明额外假设。

### 2026-12-23 · 02.3.2 单独观察阅读与回答

- **证据与原计划** — 2-epicurus/a1 混淆立场，原先只能从最终论证推测模型怎样理解对方。
- **决定** — 02.3.2 增加可选的独立阅读请求，固定一个目标并复用同一份私有复述。保留 02.2 与 02.3.1 两种对照。完整三轮多四次调用，02.3.3 的发言选择仍未实现。
- **验证** — 离线验证消息隔离、请求差异和校验失败路径。真实语义验收分别比较原图、复述和回复，记录条件方向、说话者归属与分项成本。

### 2026-12-23 · 02.3.2 阅读请求的诊断和恢复

- **证据** — 真实回放 1-epictetus 报 Expected one complete read_peer call。旧日志无法区分结束原因异常与调用数量异常。
- **调整** — 原先一次无效输出就终止。现在明确每张图只选一个焦点，输出不合法时保留原图重试一次。单次阅读最多两次请求，正常路径成本不变。
- **验证** — 离线覆盖多调用、空调用、截断、无效目标及网络失败。真实回放结果待确认。

### 2026-12-23 · 02.3.1 推论编号与 02.3.2 开场失败

- **证据** — understanding-01 中 Epictetus 首次提交 ID 重复，重试时推论 ID 格式错误。未进入同伴阅读，首次冲突类型未知。
- **变更** — 原先模型同时命名节点和推论。现在只让模型命名节点，程序为新推论顺序编号并跳过已占用 ID。重复节点仍拒绝，旧消息不重新编号。
- **验证** — 离线覆盖 ID 冲突、非法格式、重复节点和旧回放。真实重跑需确认双方完成开场，并检查四次同伴阅读。

### 2026-12-23 · 02.3.1 构图修正与 02.3.2 质疑中断

- **证据** — understanding-02 双方完成开场。Epicurus 质疑首次缺 textual 引用，重试出现自引用，未进入回应轮。
- **调整** — 原方案重试时重新生成完整图。现保留首次多步推理，仅在构图失败时让模型重新提交一步论证，由程序连接共同前提与结论。保留原有一次重试上限和阅读焦点。
- **验证** — 模拟漏引后恢复和自引用后未读证据拒绝。真实验证仍需观察六条消息是否完成，以及简化后是否丢失必要限定。

### 2026-12-23 · 02.3.2 阅读准确与回应准确分开检查

- **证据** — understanding-03 中四次阅读与公开目标 ID 均一致，但 3-epicurus 读的是 p3，公开论证主要回应 p5。2-epicurus/p2 把《主要准则》§5 的双向关系读成单向，下一轮又被同伴准确复述。
- **调整** — 原先主要关注归属和限定条件。02.3.2 与 02.6.2 分开记录原著是否支持发言、复述是否忠实、回答是否处理选定理由。允许用相关节点补充，但须说明与焦点的联系。
- **验证** — 用上述两例和固定条件对照检查三项，不将 ID 一致率作为语义得分。此次 42 次调用，输入 192,018、输出 10,705 tokens，发言耗时合计 80.62 秒。四次阅读直接消耗 6,873 / 1,439 tokens，已计入总量。

### 2026-12-23 · 02.3.3 将交流行为与轮次分开

- **观察与原计划** — understanding-03 中阅读者能区分「文本不足」与「必定不幸福」，但第二轮仍预设质疑。原计划未规定行为选择发生在哪一步。
- **决定** — 02.3.3 可选模式在 02.3.2 的阅读之后独立选择行为，沿用一个焦点和三轮预算。公开行为标签，单独记录理由、目标与成本。原模式继续保留。02.3.4 负责跟踪修订，02.3.5 负责终止策略。
- **验证** — 模拟同轮不同选择、非法选择重试和消息回放。真实验证分别看阅读、选择、执行，检查问题是否得到回答。仅有合法标签不代表交流有效。

### 2026-12-23 · 02.3.3 首次真实选择与 02.6.2 评测补充

- **证据** — acts-01 六条消息完成，四次均选 distinguish 和各自目标的 a1，四次构图修正全部恢复。2-epictetus 的阅读理由把非极端读成极端，限定字段却正确。3-epicurus 在追问节点中回应了对方的问题。
- **调整** — 先前只检查行为标签和正文。02.6.2 同时核对复述字段间的一致性、回答是否落实目标、修正是否保留限定。单题不足以判断行为偏好；02.3.4 不把概念区分自动视为立场变化。
- **验证** — 用不同争点和固定开场复跑。此次共 46 次调用，输入 168,541、输出 12,123 tokens，合计 79.80 秒。选择本身包含在总量内，四次共 9,377 / 811 tokens，6.61 秒。

### 2026-12-23 · 02.3.4 将修订提案与整轮提交分开

- **证据** — acts-01 四次选择 distinguish，单看行为无法区分重述和实质变化。
- **原计划与决定** — 原 02.3.4 的前后对照拆到 02.3.4.1–6。保留 02.3.3 基线，新增可选私有提案，每次最多一条。变动须有公开节点，双方成功才提交。02.6.2 跟进归属和依赖关系。
- **验证** — 离线测试覆盖五种操作、错误 ID、修正、整轮失败和状态隔离。真实运行检查触发焦点、条件变化、下一轮快照和调用成本。合法结构不能证明语义正确。

### 2026-12-23 · 02.3.4.4 / 02.3.4.6 修订句与构图联合修正

- **证据** — beliefs-01 第三轮爱比克泰德未准确复现修订句，完整构图重试又产生空前提。双方第三轮快照均未提交。
- **原计划与决定** — 原先只有 InvalidGraph 触发单步修正。02.3.4.6.1 将其扩展到存在非空修订句的回答修正，允许用 `$revision` 显式引用公开句，仍只重试一次。
- **验证** — 离线检查展开后的原句、前提、公开焦点及失败回滚。待 beliefs-02 复跑，确认六条消息与提交快照，逐条检查修订是否保留原意。

### 2026-12-23 · 02.3.4.6 复跑与 02.3.5.1 重复追问

- **证据** — beliefs-02 六次发言均经一次修正后提交。四次响应的前态与上轮快照一致，焦点匹配。两次 clarify 和两次 retain，四次都追问身体疼痛与心理恐惧的区分。
- **原计划与决定** — 02.3.5 原计划识别无新增论据。新增 02.3.5.1，区分需要用户补充的题设与仍有新理由的争论。02.6.2 追踪澄清引入新判断和首次构图失败。终止逻辑尚未实现。
- **验证** — 对照重复问题且无新理由、重复问题但有新证据两类样例。前者交还用户，后者允许在预算内继续。重复措辞本身不足以终止。

### 2026-12-23 · 02.3.5.1–6 动态终止与轮次预算

- **证据** — beliefs-02 的四个追问可定位到连续两轮的 q1。原消息模型只接受第 2、3 轮 response，无法观察更长讨论。
- **原计划与决定** — 将 02.3.5 的终止条件细化为公开进展评估与程序决策。默认第 2 轮起评估，第 5 轮硬停止。新增理由优先继续，稳定分歧或停滞需连续两轮。预算与失败优先。时间与 token 上限列入 TODO。
- **验证** — 离线覆盖早停、延长、错误引用、失败、连续判断和预算。用 beliefs-02 手工指定追问引用通过校验。待真实模型验证状态判断与追问质量。

### 2026-12-23 · 02.3.5.6 首次真实评估失败

- **证据** — termination-01 第二轮 needs_user_input 引用校验失败，日志未保留具体引用。第三轮 Epicurus 重复检索失败，双方快照均未提交。
- **原计划与调整** — 原计划用完整辩论验收停止判断。新增 02.3.5.6.2，先用已提交的公开消息独立检查评估器。02.6.2 复核 Epicurus 的 retain 与公开结论是否一致。
- **验证** — 重放应能定位缺失引用，新反例出现时继续。完整运行另行验证有效评估及最终停止原因。

### 2026-12-23 · 02.3.5.6.2–3 评估回放与连续确认

- **证据** — termination-01 第二轮丢失了被拒绝的引用，第三轮虽未提交，爱比克泰德的草稿已提出判断能力受损这一边界情形。
- **原计划与决定** — 原先一次有效的 needs_user_input 即停止。现要求连续两次无新论据且共享上轮问题引用。保存拒绝详情，支持离线复核与独立在线评估。
- **验证** — 旧日志回放跳过第三轮，模拟请求验证缺失引用、不同问题、新论据及延迟停止。真实模型的连续判断与成本待复测。

### 2026-12-23 · 02.3.5.6.4–5 真实回放

- **证据** — replay-01 缺少 2-epictetus/q1，原问题涉及幸福的评价标准。replay-02 第二轮理由称无新增论证却列两项，第三轮仍待确认。
- **原计划与决定** — 原计划通过引用和连续标签验收。增补同一争点与字段一致性检查，保留连续确认规则。
- **验证** — 对照不同追问、纯重述和新增反例，复核首次有效确认与实际停止轮次。

### 2026-12-23 · 02.3.5.6.5 进展分类

- **证据** — replay-02 第二轮将澄清写入新增论据，replay-01 将相关但不同的问题视为同一歧义。
- **原计划与决定** — 由自由文本列表和模型状态改为双方关系、逐条变化与专用问题引用。程序推导状态并执行连续确认。保留旧记录回放语义。
- **验证** — 离线覆盖八种分类、当前轮引用及新旧记录。02.3.5.6 待使用同一批公开消息复测模型分类和实际停止。

### 2026-12-23 · 02.3.5.6.6 对照结果

- **证据** — replay-03 缺早期问题引用，replay-04 第二轮拼错作者 ID，第三轮 uncertain 触发继续。三次调用累计耗时从 7.89 秒增至 15.02 秒。
- **原计划与决定** — 原计划验证分类和停止，现将引用有效性与不确定项处理加入 02.6.2 评测。02.3.5.6 语义停止仍待验证。
- **验证** — 配对多次运行，分别统计有效率、误停、漏停和耗时，复核显式反驳是否增加新理由。

### 2026-12-23 · 02.3.5 收尾与 02.4 主持选择

- **证据** — replay-04 出现拼错的作者 ID，uncertain 被记录为新增论据。原计划继续调试语义终止。
- **调整** — 02.3.5.6.7 加入动态引用枚举和独立的不确定原因。剩余验收移至 02.6.2 与 02.6.3。02.4.1–2 先以两个独立开场、一次主持分配、两次定向回应验证中心化通信。
- **验证** — 离线检查枚举、混合分类策略、主持可见范围、非法任务阻断和独立计费。02.4.3 真实检查任务与回应是否对齐。

### 2026-12-23 · 02.4.3 首次真实主持试跑

- **证据** — centralized-01 四次发言完成，三次经修正恢复。两个转发片段均与来源节点逐字一致。主持一次调用，输入 2564、输出 188 tokens。
- **原计划与决定** — 原计划核对任务对齐。2-epicurus/p3 排除了自己拟作反例的情形，02.6.2 增加反例有效性检查。02.5 继续按计划推进。
- **验证** — 分别检查转发保真度、是否执行指定任务、反例能否满足目标前提且推翻结论。单次运行不作拓扑优劣判断。

### 2026-12-23 · 02.4.4 在混合路由前统一通信

- **证据** — decentralized 使用 DebateMessage 和 Inbox，centralized 将 Assignment 拼入问题。直接混合会让同一轮有两套收件与上下文构造规则。
- **原计划与决定** — 02.4.3 后原定直接进入 02.5。先增加 02.4.4.1–4，按协议、投递、上下文和调度分步实施。02.5.1 保留混合投递与去重，02.5.2 仍负责同轮次对照。
- **验证** — 依次验证消息类型与旧记录兼容、轮次与收件人隔离、原问题和私有信息边界、各拓扑的调度与失败回归。Hybrid 行为留在 02.5 验证。
- **02.4.4.1 结果** — 243 个离线测试通过，旧记录中 24 条发言可解码，centralized-01 两项任务与来源节点逐字相符。尚未统一 Inbox。
- **02.4.4.2 结果** — 两种拓扑共用 build_inbox。249 个离线测试通过，四份去中心化记录的 24 个 Inbox 与历史 ID 一致，centralized-01 可重建主持与两位成员各自的收件范围。主持任务仍拼入问题，按原计划在 02.4.4.3 分离。
- **02.4.4.3 结果** — 三种拓扑按发言构造 AgentContext。主持任务在重试中保留，Turn.question 保存原问题。253 个离线测试及三种脚本演示通过，尚未复测真实模型。
- **02.4.4.4 结果** — 三种拓扑共用 run_round。257 个离线测试通过，独立、中心化、固定三轮及动态终止脚本均完成。失败轮保留审计记录，阻止发布和继续调度。02.5.1 仍负责混合路由。

### 2026-12-23 · 02.7 MAS Memory 排在拓扑评测之后

- **证据** — debate 为每位哲学家新建内存 Session。JSONL 保存运行记录，后续讨论不会自动恢复。若跨实验复用记忆，先前发言可能影响拓扑对照。
- **原计划与决定** — 原支线「多角色持久化隔离」并入 02.7.1–2，检索边界和隔离验证由 02.7.4–5 覆盖。按用户要求，先完成 02.5 和 02.6，再启动 02.7.1–5。当前主线仍为 02.5.1。
- **验证** — 重启后仅显式续接恢复获准记录，新实验不带入旧讨论。检查模型请求无越权内容，已撤回立场不会被当作当前观点，并与无持久化基线比较质量和成本。

### 2026-12-23 · 02.5 两轮混合通信和对照

- **证据** — Chair 可选 thesis，普通同行质疑只允许 premise、assumption 和 inference。直接沿用同行校验会拒绝合法的主持任务。不同拓扑默认发言轮数也不一致。
- **原计划与决定** — 02.5.1 将原计划的直接质疑具体化为直接送达完整同行开场，第二轮回应指定争点。Hybrid 单独校验指定节点。02.5.2 用 --matched-rounds 固定每人两轮，独立组私下自评。保留各组自己的原始开场，固定相同开场的对照仍在 02.6.3。
- **验证** — 离线核对收件隔离、摘录去重、错引修正、篡改阻断、反序名单及四组两轮记录。02.6.1–2 真实复跑将核对任务是否在语义上得到回应，02.6.3 比较额外调用和成本。

### 2026-12-23 · 02.5 Hybrid 首次真实试跑与 02.6.2 评分

- **证据** — hybrid-01 中两次指派的摘录和回应引用均匹配。爱比克泰德收到对方 p1，却转向检查自身前提。伊壁鸠鲁回应了对方 t1 的适用范围，但论述快乐上限时仅引用讨论疼痛时长的 s4。四次发言两次首次通过，两次修正成功。含 Chair 共 23 次调用，输入 69,281、输出 5,612 tokens。
- **原计划与决定** — 02.5.1 的节点校验保留。将 02.6.2 原有盲评细化，单独记录实际回应与本轮证据支持，02.6.1 复跑和 02.6.3 消融仍待完成。
- **验证标准** — 评分时指出对方原命题、回应中的对应句和保留的条件，逐项核对本轮引文。上述两例应分别识别出目标偏移和证据缺口。

### 2026-12-23 · 02.6.1 真实基线与开场失败

- **证据** — topology-01 的 24 场中有 16 场完成。T02 有 6 场在 Epicurus 开场检索时停止。Independent 另有两场自我质疑在修正后仍输出非空 target_refs。详见[基线记录](docs/research/evaluation-methodology.md#topology-pilot)。
- **原计划与决定** — 原 02.6.1 按题目复跑，细分为批量运行、分阶段统计、真实基线。加入双方开场成功后的完成率，保留全部失败。02.6.2 单列结构修正和追问缺失。02.6.3 加入开场检索控制，避免把检索失败归因于后续通信。
- **验证标准** — 24 份原始记录重算与运行汇总一致，76 份成功论证均可解析、引文 ID 可在对应语料中定位。02.6.2 盲评须报告各组缺失及可比样本数。02.6.3 固定输入后复测 T02，分别检查开场与交流阶段。

### 2026-12-23 · 02.6.2 盲评数据与评分流程

- **证据** — topology-01 有 76 份成功发言，含 34 份第二轮回应。集中式作者只收到摘录，独立组没有同行输入，直接给 Judge 完整记录会暴露组别并混入作者看不到的材料。
- **原计划与决定** — 将原 02.6.2 拆为 02.6.2.1–5，先离线生成样本，再定义标准、盲评、分析变化及可选人工校准。Hybrid 样例复核移至 .3，结构修正与追问移至 .4。
- **验证标准** — 按 96 个计划发言位置核对成功、失败和未启动。逐条验证引用和上下文边界。评分与分析阶段须能从匿名样本追溯到原发言，并按任务区分适用指标。
- **02.6.2.1 验证结果** — 76 份发言、34 份配对交互、8 次失败和 12 次未启动。逐项核对 166 处引用与四组可见内容，重复构建的四份文件逐字节一致。

### 2026-12-23 · 02.6.2.2 评分标准与可见证据

- **证据** — 76 份发言中有 1 份缺少问题节点。34 份交互中有 8 份自我质疑，另有 26 份同行回应。不同论证可复用相同节点 ID。
- **原计划与决定** — 将 02.6.2.2 的 0–2 分标准具体化为按样本生成的工具定义。缺失问题由程序判 0 分，不适用项省略。证据 ID 区分当前发言、本人开场、同行目标与原文。02.6.2.3–4 用视图和样本 ID 联合定位评分。
- **验证标准与结果** — 在 topology-dataset-02 的 110 条输入上生成工具并离线校验模拟分值。共 287 项待模型评分、1 项固定分。拒绝不适用维度、缺少依据和越界引用。真实模型调用与评分有效性分别留给 02.6.2.3 和 02.6.2.5。

### 2026-12-23 · 02.6.2.3 盲评输出格式与归属检查

- **证据** — 工具试跑 5 条中 4 条未通过单次调用检查。诊断重试把三项评分拆成三个调用，并给提问质量附加原文引用。正式批次中，Judge 将 current.a2 的限定误归给 peer.a2，两条引用均存在。
- **原计划与决定** — 02.6.2.3 原计划强制调用 grade，现将 02.6.2.2 的参数 schema 用于单个 JSON 回复并保留本地校验。续跑只补失败或未完成项。Hybrid 样例复核保留原始分数，归属误判纳入 02.6.2.5。02.6.2.4 仅使用正式批次。
- **验证标准与结果** — topology-judge-02 首轮 106 条通过，4 条重试恢复，合计 116 次调用。逐条对照私有索引，110 个视图与样本 ID 组合各有唯一有效评分，共 287 项模型分和 1 项固定分。完整续跑未重复调用。检查 hybrid-01 的目标偏移、限定与原文缺口，详见[盲评记录](docs/research/evaluation-methodology.md#blind-judge)。

### 2026-12-23 · 02.6.2.4 配对分析与样本覆盖

- **证据** — 48 个作者配对中有 34 个可用，仅 3 个题号与重复编号组合四组齐全。T02 没有完整对照。Hybrid 的原著支持平均变化在完整对照中为 0，在全部有效配对中为 −0.20。Centralized 两次提问 0 分分别来自 Judge 评分和缺失节点。
- **原计划与决定** — 02.6.2.4 原计划按作者比较前后变化，现同时报告全部可用配对与四组完整对照，仅在后者计算相对 Independent 的变化。分开统计满分起点、升平降和交互质量。自我质疑空引用与问题节点提示的真实效果留给 02.6.3 新批次。
- **验证标准与结果** — 从原始索引与有效评分独立重算 34 对，三项变化与升平降计数一致。复核 24 份 transcript，历史失败和未启动记录保留。离线测试覆盖缺失、错配、重复评分及修正请求。详见[配对结果](docs/research/quality-and-cost.md#quality-improvement)。

### 2026-12-23 · 02.6.3 成本与消融设计

- **证据** — topology-01 的 3 组完整对照中，Hybrid 与 Centralized 每场平均总用量约为 86,895 和 71,284 tokens，第二轮约为 58,250 和 40,159，主持分配约为 2,423 和 2,738。各组开场、取证、任务与校验要求不同，无法直接归因。
- **原计划与决定** — 将 02.6.3 的同轮次、固定输入和同预算比较细化为 .1–.4。新增两项对照，分别测同行全文可见性和主持指派策略。独立自评单列。检索和结构复测仍保留。当前仅完成设计及历史用量抽查。
- **验证标准** — 分阶段用量能回算原始总量。检查同组开场、证据与共享指派的一致性，记录预算和失败原因。沿用 02.6.2 的逐维度盲评与配对，复用输入按每种策略独立运行的成本归算，另列实验实际消耗。

### 2026-12-23 · 02.6.3.1 失败摊销与第二轮开销

- **证据** — 24 场中 16 场完成。成功场次平均 79,512 tokens，计入 8 场失败后每完成一场为 94,752。完整对照的中位数为 82,973，12 场中 7 场超过示例值 80,000。Hybrid 与 Centralized 的用量差异主要来自第二轮。
- **原计划与决定** — 原 02.6.3.1 按阶段核算，现增列成功场次均值、失败摊销和评分齐全子集。02.6.3.2–3 固定开场与证据再检验通信影响。02.6.3.4 按分布选定上限与超限策略，保留实际用量和未完成记录。历史数据仅有整轮合计，后续预算控制需记录每次调用。
- **验证标准与结果** — 独立逐场复算 24 份记录，开场、主持、第二轮合计 1,516,031 tokens，与 517 次请求的汇总一致。正式 Judge 的 116 次请求单列，含 6 次无效输出。未提供单价，金额留空。详见[成本报告](docs/research/quality-and-cost.md#cost-analysis)。

### 2026-12-23 · 02.6.3.2 固定开场、证据与开场评分

- **证据** — T02 的 8 场中有 6 场开场失败，但每次重复都有一对完整开场。旧记录能恢复引用原文，无法还原所有已读未引用段落。相同开场若独立评分四次，会给质量变化引入额外波动。
- **原计划与决定** — 02.6.3.2 原计划共用开场和原文。现按原排期选每组首对完整开场，限制第二轮使用各自引文，开场共享一次评分并单列历史成本。保留自主检索基线和开场检索控制支线。真实复测归入 02.6.3.3，待固定主持指派与回应要求后再比较。
- **验证标准与结果** — 用 6 组真实输入和模拟输出逐条核对 48 份作者请求及 12 份 Chair 请求，续跑零新增请求。验证越界引文、证据漂移、缺失开场和失败指派。完整排期对应 108 个盲评任务。新回答的真实质量尚未验证。详见[实验说明](docs/research/controlled-experiments.md#fixed-openings-and-evidence)。

### 2026-12-23 · 02.6.3.3 通信消融与评分归属

- **证据** — 各组独立指派可能改变争点，原回应任务也不同。固定输入后，主持和作者的 12 次选题有 6 次相同。T02 全部完成，但 16 次回应有 10 次经过修正。T03 一次修正后追问数量错误，日志无法区分零个和多个。T02 发现一条 Judge 混淆同名节点。
- **原计划与决定** — 02.6.3.3 将固定输入真实复测与统一回应要求合并，每组只做一次指派，按实际支付和独立运行分别核算。结构复测新增修正诊断，归属错判并入 02.6.2.5 可选校准。保留原始成绩。02.6.3.4 继续按相同预算复测。
- **验证标准与结果** — 从原始记录复核 24 场的开场、证据、指派、调用用量与配对均差。47/48 次回应有效，106 项盲评通过格式校验。11 对同目标比较中全文组复述忠实度均差为 −0.36。12 对全文比较中指派组回应针对性均差为 −0.08。分题差异和排除错判的复算见[实验记录](docs/research/controlled-experiments.md#communication-ablation)。

### 2026-12-23 · 02.6.3.4 同预算复测及顺序效应

- **证据** — 02.6.3.3 按独立运行计入开场后，24 场用量中位数为 38,699。只有 12 场能在 40,000 tokens 内完整交付。原有整轮合计无法定位超限的请求。
- **原计划与决定** — 02.6.3.4 拆为历史回放、逐次计量和真实复测。预先确定 40,000 主预算及 35,000、45,000 回放档位。按返回用量验收，超限请求仍计成本，停止后续调用。两位作者共享额度，12 次超限中有 11 次落在第二位。轮换顺序与提高预算列入 02.6.3 支线。
- **验证标准与结果** — 从原始记录复算各档完整场次、指派成本、超额用量和配对均差。实测 11 场完成、12 场超限、1 场结构失败。Flash 74 次请求与 Pro 85 次请求分列。仅 T03 第一次四组齐全，无法据此排名。见[实验记录](docs/research/controlled-experiments.md#equal-token-budget)。

### 2026-12-23 · 02.6.4 辩论回放 UI

- **证据** — 评测记录分散在 transcript、主持指派和评分文件中，用户希望在 UI 中看到过程。
- **原计划与决定** — 在 02.7.1 前补充 02.6.4，使用 symposion ui 导出离线回放。按步骤显示可见内容和计量，按场次跳转失败位置。
- **验证** — 在 Chrome 检查三批 72 场共 309 步，核对四种拓扑切换、预算与评分展示。

### 2026-12-23 · 02.6.5 Architecture Cleanup before MAS Memory

- **Evidence** — 54 imports between test modules, a 790-line topology suite and mixed turn and debate responsibilities make isolation harder. Private turns can advance before public round publication.
- **Previous plan and decision** — After 02.6.4, insert 02.6.5.1–5 before 02.7.1. Keep 02.7.1–5 in order. Schedule 02.6.5.6–10 separately. The teaching-example cleanup maps to 02.6.5.8.
- **Verification** — Compare the 313-test baseline and test bodies, run split suites independently and check lesson links. For later steps, verify CLI behavior, recovery, publication boundaries and session compatibility before adding persistence.
- **02.6.5.1 verified** — All 313 offline tests passed before and after the split with identical test method syntax trees. The seven topology and three structured exchange modules passed independently. No test modules import other test modules. Updated lesson links resolve.

### 2026-12-23 · 02.6.5.2 Agent and MAS dependency direction

- **Evidence** — Agent actions and tools imported the graph from MAS. Turn execution imported dialogue acts, chair challenges and message validation while MAS itself invoked the agent.
- **Decision** — Move the graph to [domain](src/symposion/domain/argument.py), keep the previous import path compatible and supply [debate rules](src/symposion/mas/communication/response.py) through AgentContext or a legacy peer inbox. Retain Turn with its agent actions. General request construction and recovery remain scheduled for 02.6.5.3.
- **Verification** — All 315 offline tests passed. A fresh interpreter imported chat and philosopher without loading MAS. Compared 2,829 successful request builds in the offline suite against the previous builder, including controlled responses and self-critique. All matched.

### 2026-12-23 · 02.6.5.3 Turn execution refactoring

- **Evidence** — After 02.6.5.2, dialogue still assembled step requests and managed retrieval feedback, conflicting calls and answer repair inside turn execution.
- **Decision** — Keep execute_turn and its public imports in [dialogue](src/symposion/agent/dialogue.py). Move request assembly to [turn_request](src/symposion/agent/turn_request.py) and retry feedback and correction schemas to [recovery](src/symposion/agent/recovery.py). The runtime bounds retrieval replanning, TurnRecovery bounds conflict retries per turn and each model decision allows one answer correction. CLI and demo separation remains in 02.6.5.8.
- **Verification** — 315 offline tests passed. The multiset of 2,661 serialized model requests including retries matched the 02.6.5.2 baseline. Scripted run with trace, chat and three-round structured decentralized debate completed.

### 2026-12-23 · 02.6.5.4 Private turns and public rounds

- **Evidence** — Regression tests reproduced early private writes when one speaker failed, while the next speaker was running and when publication rejected a frozen opening.
- **Previous plan and decision** — The 02.4.4.4 runtime gated public delivery alone. Under 02.6.5.4 it stages generated and replayed turns, validates publications and commits the entire in-memory round. Partial answers and costs remain auditable. Standalone chat and run_stage commit immediately. Durable multi-session transactions and restoration remain in 02.7.2.
- **Verification** — 319 offline tests passed, including interruption after the second private append, failed publication and independent history without delivery. All four matched CLI previews returned four answers each. See [round boundaries](docs/multi-agent/communication.md#round-execution).

### 2026-12-23 · 02.6.5.5 Memory organization

- **Evidence** — The SQLite reader reconstructs Turn and Answer. Importing those types from the agent package loads the execution loop, which itself imports memory types.
- **Previous plan and decision** — Revise the 02.6.5.2 decision to keep Turn with agent actions. Share Turn, Answer and AgentProfile through [domain](src/symposion/domain/). Move history, extraction, validation, recall intent, retrieval, storage and embedding cache to [memory](#2026-12-29--0284-cli-and-dependency-cleanup) and the tool schema builder to models. Keep old imports available. Session still coordinates writes under 02.6.5.4. MAS ownership and persistence remain in 02.7.1–2.
- **Verification** — 321 offline tests passed, including [import isolation and compatibility](#2026-12-29--0284-cli-and-dependency-cleanup). A SQLite sample created before the move restored one turn and two excerpts. Both cached vectors were reused with only the query sent to the mock encoder.


### 2026-12-23 · 02.7.1 MAS memory ownership and access

- **Evidence** — Session names select chat history. Debate message IDs repeat across runs and a chair assignment can expose an excerpt to a speaker who cannot see the full opening.
- **Previous plan and decision** — Before 02.7.2 persistence, bind [access decisions](src/symposion/mas/memory/ownership.py) to a local user, fresh debate ID, roster and committed rounds. Reuse Inbox routing. Track [Single Agent ownership](TODO.md#deferred--single-agent-memory-ownership) separately.
- **Lifetime** — All six record kinds and user grants apply to one debate. A fresh run starts a new scope. Explicit resume belongs to 02.7.2.
- **Private** — Speakers own, write and read their own history, peer readings and beliefs. A peer reading names the other speaker and cites earlier delivered messages.
- **Shared** — The runtime publishes issues and agreements. Readers need access to every cited publication. Agreements require contributions from every speaker. Verification of explicit endorsement belongs to 02.7.3.
- **User** — The user owns and writes user views and explicitly grants individual speakers read access.
- **Verification** — [Policy tests](tests/mas/memory/test_memory_ownership.py) cover authorship, grants, source visibility and all four topologies. [Runtime tests](tests/mas/test_orchestration_runtime.py) cover failed rounds and fresh-run isolation. Retrieval filtering follows in 02.7.4.

### 2026-12-23 · 02.7.2 SQLite persistence and resume

- **Evidence** — Chat stores plain answers. MAS uses structured answers and ordered participants. Belief updates and termination checks currently follow the runtime round commit.
- **Previous plan and decision** — Split 02.7.2 into 02.7.2.1–5. Establish scoped SQLite tables first, then implement codecs, transactional checkpoints, restoration and CLI integration.
- **Verification criteria** — Reopen named debates with the original roster, reject duplicate names within a user, isolate child records and verify that interruption restores only whole rounds without replaying committed model calls.
- **02.7.2.1 verification** — 332 offline tests passed. The [store tests](tests/mas/persistence/test_debate_storage.py) cover reopening, duplicate names, isolation, rollback during roster creation and foreign keys for messages, private turns, memories and vectors. The [catalog](src/symposion/mas/persistence/storage.py) stores profile snapshots and caller-supplied corpus identifiers.

### 2026-12-23 · 02.7.2.2 State serialization

- **Evidence** — Transcript exports omit optional fields and JSON converts tuples and enums into arrays and strings. Restoring a revision also requires its prior beliefs and the public response.
- **Previous plan and decision** — Implement the 02.7.2.2 codecs as [versioned JSON](src/symposion/mas/persistence/serialization.py) for private turns, messages, chair plans and termination decisions. Load public messages in round order before validating dependent state. Recompute belief snapshots and progress fields during decoding. Transactional writes remain in 02.7.2.3.
- **Verification** — 336 offline tests passed. [Serialization tests](tests/mas/persistence/test_debate_serialization.py) exercise scripted exchange, retention and narrowing, both chaired topologies, rejected progress calls, malformed versions and inconsistent references.

### 2026-12-23 · 02.7.2.3 Atomic round checkpoints

- **Evidence** — The in-memory commit in 02.6.5.4 preceded belief updates and progress checks. Chair assignments reference openings but drive the next round.
- **Previous plan and decision** — Move revision application and termination assessment before commit. Pass an optional [RoundCheckpoint](src/symposion/mas/persistence/checkpoint.py) to all four topology runners. Save private turns with their belief snapshots, publications, coordination state and final status together. Persist chair assignments with the responses. Check the expected round before generation and again under BEGIN IMMEDIATE. Restore in-memory histories on a failed write.
- **Verification** — 342 offline tests passed. [Checkpoint tests](tests/mas/persistence/test_round_checkpoint.py) cover four topologies, failed speakers, overlapping writers, completed debates and a forced SQL failure after all messages were inserted. Runtime restoration follows in 02.7.2.4 and CLI integration in 02.7.2.5.

### 2026-12-23 · 02.7.2.4 Runtime restoration

- **Evidence** — An interrupted scripted debate exposed a dependency on the current publications when decoding progress references. Version 1 stored corpus identifiers without passage fingerprints.
- **Previous plan and decision** — Implement [explicit restoration](src/symposion/mas/persistence/restoration.py) from one SQLite snapshot. Rebuild inboxes from earlier publications, check current messages before assessments, and install private histories after validating the entire prefix. Version 2 adds corpus fingerprints and decentralized runner options. Version 1 uses directory identifiers, authors and citation lookup. Corpus IDs identify an absolute directory or trailing path components. CLI restart remains in 02.7.2.5.
- **Verification** — 347 offline tests passed. [Checkpoint tests](tests/mas/persistence/test_round_checkpoint.py) cover interrupted runs in all four topologies, completed reads without generation, version 1 compatibility, missing private turns, changed corpus fingerprints and termination limits.

### 2026-12-23 · 02.7.2.5 CLI resume and integration tests

- **Evidence** — Restart tests found that restored metrics used a different key order than freshly generated metrics.
- **Previous plan and decision** — Expose [named debate sessions](docs/guides/cli-reference.md#named-debate-sessions) through creation, listing and explicit resume. Use stable key ordering for session exports. Require explicit live mode for unfinished paid runs and allow completed replay without provider credentials. Store the resolved model and corpus paths. Use a local database override for isolated experiments.
- **Verification** — 351 offline tests passed. [CLI tests](tests/cli/test_debate_sessions.py) exit the process after the opening commit for all four topologies, resume in another process and compare transcript bytes with a completed replay. A mock provider covers live configuration and credential exclusion. Actual provider requests remain unverified.

### 2026-12-23 · 02.7.3 Memory extraction and updates (planned)

- **Evidence** — [Single-agent storage](#2026-12-29--0284-cli-and-dependency-cleanup) appends validated excerpts. [Debate checkpoints](src/symposion/mas/persistence/serialization.py) already preserve private readings, revisions and belief snapshots when available. A peer reading can misrepresent the speaker's actual commitment.
- **Previous plan and decision** — Split the single 02.7.3 item into 02.7.3.1–5. Derive queryable memories from existing structured records and preserve their access rules. Leave absent evidence unresolved. Keep single-agent extraction unchanged and defer retrieval and evaluation to 02.7.4–5.
- **Verification criteria** — Compare model call counts with the same scripted debate. Check that a paraphrase cannot establish endorsement, a withdrawal preserves the original claim without keeping it active, and a failed or replayed round creates no extra records. Verify shared records only cite publications visible to their readers.

### 2026-12-23 · 02.UI Live Debate Workspace

- **Evidence** — The 02.6.4 viewer reads completed exports. Console traces report intermediate actions, while 02.7.2 checkpoints expose committed rounds. Neither supplies structured live progress to a browser.
- **Previous plan and decision** — Insert 02.UI.1–8 between 02.7.2 and 02.7.3.1. Keep the existing memory milestones and 02.6.5.9 offline viewer cleanup. Start with an optional in-process observer. Target a usable browser at 02.UI.4.
- **Verification criteria** — Observe ordered progress in all four topologies without affecting results. Failed rounds must publish nothing. Resume must not duplicate publications. Verify browser reconnection and access boundaries in 02.UI.2–5, then compare graphs and metrics with the underlying run in 02.UI.6–8.

### 2026-12-23 · 02.UI.1 Runtime Event Protocol

- **Evidence and decision** — An agent can finish while its peer or the SQLite commit still fails. The [runtime](src/symposion/mas/runtime.py) emits provisional progress immediately and releases publication references and belief change notifications only after successful commit.
- **Scope** — The [protocol](src/symposion/mas/events.py) is an optional in-process callback. Delivery is best effort. Authorized snapshot reads, SSE and reconnect handling remain in 02.UI.2.
- **Verification** — 356 offline tests passed. [Event tests](tests/mas/test_runtime_events.py) check ordering, topology, metadata and observer failure. [Checkpoint tests](tests/mas/persistence/test_round_checkpoint.py) cover failed speakers, rollback and resume without repeated publications. The offline example emitted 70 JSON events across three rounds.

### 2026-12-23 · 02.UI.2 FastAPI and live event streaming

- **Evidence** — A live HTTP reconnect timed out when subscribers shared a resettable notification. A slow reader can miss a change if another reader clears the signal before it waits.
- **Previous plan and decision** — Keep the 02.UI.1 synchronous callback and move execution to a worker thread. Replace the shared resettable signal with a fresh notification on each append. Give each 02.UI.2 subscriber an independent cursor into a bounded buffer. The CLI and API use the same [runner](src/symposion/mas/runner.py).
- **Scope** — One trusted local owner per server. Serve committed answers separately from metadata. In 02.UI.3–4, build the browser workspace and refresh snapshots on commit or stream reset. Private diagnostics remain in 02.UI.5.
- **Verification** — 363 tests passed, including [loopback HTTP and buffer tests](tests/web/). The seven service tests passed twice more. Checks cover all topologies, progress before commit, concurrent readers, cursor expiry, worker failure, owner isolation and restart from SQLite. No paid model requests were made.

### 2026-12-23 · 02.UI.3 Frontend foundation and layout

- **Evidence** — The API already provides a session catalog, committed answers and message references. A stored running session may have no active worker.
- **Previous plan and decision** — Use those snapshots for the read-only [React workspace](frontend/src/main.tsx). Show inactive unfinished sessions as paused. Keep examples separate from stored sessions. Serve built assets on the same origin as the API. Leave browser execution and SSE subscription to 02.UI.4, private diagnostics to 02.UI.5 and interactive routing to 02.UI.6.
- **Verification** — TypeScript and Vite built successfully. All 364 Python tests passed, including asset isolation and API coexistence. Playwright verified the workspace at 1440, 1200 and 390 pixels, including search, example selection, argument expansion, source navigation and the mobile drawers. No provider requests or session writes were needed.

### 2026-12-23 · 02.UI.4 Live debate and session management

- **Evidence** — A saved session can still say running after its worker exits. A quick scripted debate may finish before the first browser subscription.
- **Previous plan and decision** — Extend the 02.UI.3 reader with a two-speaker launcher and resume confirmation. Subscribe to the selected run even if it has just finished. Use SSE for progress and SQLite snapshots for committed rounds. Leave private diagnostics to 02.UI.5.
- **Verification** — TypeScript and Vite built successfully and 365 Python tests passed. Playwright observed a scripted hybrid run, a forced interruption before the second commit, a resume at round two and both rounds after a mobile-width reload. With live execution disabled, the saved model was visible and resume submission was blocked. Paid calls were not exercised.

### 2026-12-23 · 02.UI.5 Agent Inspector

- **Evidence** — The session overview and event feed lack a per-speaker view. Checkpoints retain executed action names, citations and private structured records. Search queries and hit lists are absent.
- **Previous plan and decision** — Extend the 02.UI.4 workspace with a latest-round view and pinned contributions. Verify the corpus fingerprint before displaying excerpts. Require separate server permission and explicit per-turn requests for selected private fields. Keep query and hit capture under the existing 02.6.3 opening retrieval task.
- **Verification** — All 366 Python tests passed, including pre-commit isolation, four topologies, owner boundaries, permission checks and changed corpora. TypeScript and Vite built successfully. Playwright verified live tools, committed citations, private reveal, speaker switching and mobile round selection with scripted sessions.

### 2026-12-23 · 02.UI.6 Interactive topology visualization

- **Evidence** — A static diagram cannot distinguish four hybrid opening deliveries from the two chair assignments committed later. Assignment IDs reference the opening and cannot determine the commit round.
- **Previous plan and decision** — Replace the static Overview diagram with a projection of committed message recipients. Count each message once and draw one route per recipient. Follow the latest committed round or pin one, filter by participant and trace assignments to their sources. Keep provisional activity separate from saved routes.
- **Verification** — 367 Python tests passed, including comparisons between SSE publications and snapshots across all four topologies. Three Node routing tests and the frontend build passed. Playwright verified the four scripted modes, hybrid fan-out, chair filtering and a mobile jump from a second-round assignment to its first-round source.

### 2026-12-23 · 02.UI.7 Argument graph and belief evolution

- **Evidence** — Argument IDs are local to a message. Changes in public wording alone cannot establish belief revision. A retraction preserves the earlier claim with an inactive flag.
- **Previous plan and decision** — Extend the 02.UI.5 turn inspector and 02.UI.6 message links with an Arguments tab. Group joint premises by inference. Resolve references against the source message and speaker. Require separate consent for a single speaker's private history up to a committed round. Omit private reasons and uncommitted proposals.
- **Verification** — The frontend build, 369 Python tests and five Node tests passed. Coverage includes withdrawal, retention, ownership, round bounds, joint premises and repeated local IDs. Playwright verified the scripted timeline, trigger navigation, citation labels and warrant selection on desktop and mobile layouts.

### 2026-12-23 · 02.UI.8 Metrics and execution timeline

- **Evidence** — Speaker meters include nested decisions. Resume starts a new clock, while SQLite retains earlier committed rounds. A failed checkpoint can leave events without a saved round.
- **Previous plan and decision** — Refine the single metrics view planned for 02.UI.8. Use 02.7.2 snapshots for cumulative usage, count coordination meters once and use the 02.UI.1–2 event buffer for the latest execution. This completes 02.UI and returns the main track to 02.7.3.1.
- **Verification** — 370 Python tests, eight Node tests and the frontend build passed. Playwright verified failure filtering, resume without duplicate rounds, mobile layout and a saved session after server restart. The interrupted attempt appeared only in the timeline.

### 2026-12-26 · 02.7.3.1 Memory schema and provenance

- **Evidence** — Two openings can both contain `p1`. A private reading written in round 2 can describe a different speaker's round 1 premise. Access to that premise alone does not establish a personal commitment.
- **Previous plan and decision** — Resume 02.7.3 after 02.UI.8. Keep the author, subject and record round in 02.7.1 Ownership. Pair each local reference with a message ID and resolve the original speaker and round from the committed snapshot. Leave private extraction to 02.7.3.2, endorsement checks to 02.7.3.4 and storage to 02.7.3.5.
- **Verification** — All 378 Python tests passed. [Provenance tests](tests/mas/memory/test_debate_memory.py) check repeated local IDs, missing sources, cross-debate access, inaccessible publications and attempts to use a peer's claim as one's own belief.

### 2026-12-26 · 02.7.3.2 Private memory extraction

- **Evidence** — A retained belief still points to an earlier publication. A withdrawn belief preserves its old claim with `active=False`. A private reading can exist even when a speaker later fails to answer.
- **Previous plan and decision** — Use the 02.7.3.1 schema to keep each speaker's active beliefs and private readings, including qualifications and uncertainty. Update the private view only after a successful round and rebuild it from the same inputs on resume. Keep version links in 02.7.3.3, derived SQLite rows in 02.7.3.5 and retrieval and context injection in 02.7.4.
- **Verification** — All 385 Python tests passed. A [two-round fixture](tests/mas/memory/test_private_memory.py) used the expected 18 model calls. [Checkpoint tests](tests/mas/persistence/test_round_checkpoint.py) verified that a failed third commit preserved the prior view and that resume rebuilt it without model calls.

### 2026-12-26 · 02.7.3.3 Memory versioning and updates

- **Evidence** — The 02.7.3.2 view kept only active claims. A retained claim can span several rounds. A withdrawal points to a new public sentence while the inactive belief still carries its earlier claim.
- **Previous plan and decision** — Preserve the existing current view and add an owner-only [history](src/symposion/mas/memory/belief_versions.py). Keep the opening belief ID stable, assign a distinct memory ID per version and record the predecessor, peer focus and author's public source separately. Rebuild from 02.7.2 checkpoints. Shared agreement and derived SQLite rows remain in 02.7.3.4–5.
- **Verification** — All 392 Python tests passed. [Version tests](tests/mas/memory/test_belief_versions.py) cover all five operations, separate assumptions, skipped versions on retain, mismatched sources, stale snapshots, rollback and identical version chains on resume.

### 2026-12-26 · 02.7.3.4 Shared memory and agreement validation

- **Evidence** — Both speakers can choose `agree` while addressing different inferences. The 02.7.1 access policy checks speaker coverage. Neither the act nor a peer target identifies the exact claim each speaker accepts.
- **Previous plan and decision** — Make the 02.7.3.4 endorsement requirement explicit through `endorsed_refs` on structured answers and publications. The [extractor](src/symposion/mas/memory/shared.py) records questions separately and intersects the endorsed texts from one complete round. Retain message-local evidence and check visibility for each reader. Treat older checkpoints as having no endorsements. Keep private belief updates in 02.7.3.3 and derived SQLite rows in 02.7.3.5.
- **Verification** — All 401 Python tests passed offline. [Shared memory tests](tests/mas/memory/test_shared_memory.py) check differing local IDs, changed conditions, incomplete evidence, all four topologies, failed commits and duplicate-free resume without model calls. Live model endorsement accuracy remains unmeasured.

### 2026-12-26 · 02.7.3.5 Transactional memory integration

- **Evidence** — Through 02.7.3.4, a saved debate could reconstruct private readings, belief versions, issues and agreements, but the 02.7.2 checkpoint left `debate_memories` empty. An empty table alone cannot distinguish an older run from a lost write.
- **Previous plan and decision** — Complete 02.7.3 by adding only the current round's [memory rows](src/symposion/mas/persistence/memory_checkpoint.py) to the existing SQLite transaction. Coordination version 3 requires a complete match with the validated turns and messages. Versions 1 and 2 still rebuild in memory. Resume stays read-only, including for mixed histories. Leave retrieval and context injection to 02.7.4.
- **Verification** — All 407 Python tests passed offline. [Memory checkpoint tests](tests/mas/persistence/test_memory_checkpoint.py) exercise aborted and skipped writes, altered or missing rows, private access, cross-user isolation and resuming a legacy prefix. [CLI restart tests](tests/cli/test_debate_sessions.py) check all four topologies after process exit and repeated replay.

### 2026-12-26 · 02.7.4 Memory retrieval and context injection (proposed)

- **Evidence** — The [session](src/symposion/agent/session.py) includes all prior turns by default. The [debate response](src/symposion/mas/communication/response.py) can also include all delivered peer arguments. Appending every derived record would repeat material and obscure the value of recall. The current peer focus can become known only after the initial context is built.
- **Previous plan and decision** — Split 02.7.4 into 02.7.4.1–4. Use the committed snapshot for permissions and a separate, bounded view for generation. Select once per speaker after any peer reading and provisional revision. Keep private decisions, routing and termination inputs unchanged. Start with deterministic selection and defer embedding experiments until 02.7.5 identifies missed evidence.
- **Verification criteria** — Inspect model requests for inaccessible sources, duplicate claims, withdrawn beliefs presented as current and memory treated as corpus evidence. Require stable selection on replay, no added model calls and unchanged default requests. In 02.7.5 compare full history, a window alone and the same window with recall on identical debate prefixes.

### 2026-12-26 · 02.7.4.1 Retrieval scope and query

- **Evidence** — The same Chair excerpt can reach a speaker in centralized and hybrid debates. Only the hybrid speaker receives the peer opening needed to inspect the other speaker's question and a joint agreement. A peer reading can also select an inference whose local ID occurs in several messages.
- **Previous plan and decision** — Implement the first part of 02.7.4 as an on-demand [speaker scope](src/symposion/mas/memory/retrieval.py). Validate the full delivery against the committed snapshot. Resolve the focus within its message, keep the Chair's challenge and excerpt when assigned, and check each candidate's sources independently. Use the same in-memory records for fresh and restored runs. Leave ranking, prompt construction and automatic use to 02.7.4.2–4.
- **Verification** — All 413 Python tests passed offline. [Scope tests](tests/mas/memory/test_retrieval_scope.py) check four topologies, forged deliveries, private readings, inference references and foreign or future records. [Version tests](tests/mas/memory/test_belief_versions.py) exclude superseded and withdrawn claims. [Checkpoint tests](tests/mas/persistence/test_memory_checkpoint.py) compare scopes after rollback, restart and restoration of a version 2 round with no memory rows.

### 2026-12-26 · 02.7.4.2 Memory selection and ranking

- **Evidence** — In `beliefs-02`, Epictetus selected `i1` in two consecutive responses. Each referred to a different message. His round 2 reading described a round 1 publication. Sorting by the reading's creation time would make the underlying claim appear newer.
- **Previous plan and decision** — Implement 02.7.4.2 as a [deterministic selector](src/symposion/mas/memory/ranking.py) over the authorized 02.7.4.1 scope. Keep active commitments outside the history limit. Prioritize exact references, then same-message topical matches, then other topical matches. Break ties by overlap, publication round and stable ID. Remove repeated wording within the same kind and speaker group before limiting results. Keep prompt construction in 02.7.4.3 and automatic use in 02.7.4.4.
- **Verification** — All 420 Python tests passed offline. [Ranking tests](tests/mas/memory/test_memory_ranking.py) cover bilingual matching, empty results, source attribution, qualifications, duplicate handling and tie-breaking. Offline replay of 12 speaker turns from `beliefs-02` and `acts-01` produced identical selections after reversing candidate order. Answer quality and retrieval errors remain evaluation questions for 02.7.5.

### 2026-12-26 · 02.7.4.3 Context budget and injection

- **Evidence** — In round 3 of `beliefs-02`, the top-ranked question already appears in the current peer graph. The revision already supplies the speaker's commitments. Counting those records toward recall would crowd out an older interpretation and its qualifications.
- **Previous plan and decision** — Refine the 02.7.4.3 budget into a recent-round window for both sides and a character limit for the serialized `debate_memory` array. Check the full delivery first. Skip visible publications, omit beliefs already supplied by a revision and apply the history limit to whole records that fit. Reuse one private view through tools and correction. Keep automatic scheduling and mode selection in 02.7.4.4.
- **Verification** — All 426 Python tests passed offline. [Request tests](tests/mas/memory/test_context_budget.py) check exact limits, source attribution, private readings, Chair visibility, correction and citation constraints. Rebuilding the first answer request for 12 speaker turns in `beliefs-02` and `acts-01` with a one-round window and 2,048 memory characters left rounds 1–2 unchanged. The four round 3 requests each included one private reading and two questions from older sources. Answer quality and token costs remain open for 02.7.5.

### 2026-12-26 · 02.7.4.4 Runtime integration and regression tests

- **Evidence** — The 02.7.4.3 view required manual preparation. The CLI and local API share the same session catalog. The session trace reported full history even when the answer request contained only the latest round.
- **Previous plan and decision** — Connect the view to scheduled speaker answers after private decisions. Keep full history as the default. Save effective window and recall limits for both entry points, check them against committed rounds and treat legacy sessions as full history. Keep the original Inbox for publication, the public history for progress checks and the projected window for the trace.
- **Verification** — All 432 Python tests passed offline. With fixed responses, all three modes used 31 model calls including one correction. Interrupted and continuous runs produced identical request sequences across four topologies. One- and two-round runs fit within the minimum window. A three-round decentralized preview first recalled older sources in round 3. [CLI tests](tests/cli/test_debate_sessions.py) cover legacy and conflicting settings. [API tests](tests/web/test_workspace.py) check validation and public output. Live continuity and cost comparisons remain in 02.7.5.

### 2026-12-26 · 02.7.5 Memory isolation and evaluation (proposed)

- **Evidence** — The 02.7.4.4 request tests showed that one- and two-round runs fit in a one-round window. A successful short run can leave recall untested. The third decentralized round exercises private recall, while Chair and peer routes expose different parts of an opening.
- **Previous plan and decision** — Split 02.7.5 into 02.7.5.1–5. Check access and publication offline first. Then measure retrieval separately from the impact of changing the answer context on a fixed prefix. Keep short runs as visibility controls. Defer live generation and blind judging to the later experiments.
- **Verification criteria** — Require both successful authorized reads and zero forbidden marker hits, including after rollback and resume. Report ranked and packed evidence separately, use paired quality and cost comparisons, and distinguish exact marker checks from semantic review.

### 2026-12-26 · 02.7.5.1 Memory isolation evaluation

- **Evidence** — An empty recall array can hide a broken retrieval path. Two speakers can use identical words while only the Chair has seen both endorsements. Reusing local graph IDs across debates also makes the source ID alone insufficient for access decisions.
- **Previous plan and decision** — Implement the 02.7.5.1 isolation gate as an [offline command](docs/guides/cli-reference.md#memory-isolation-evaluation). Use fixed provider responses with the shared runner, inspect model requests and public output, then replay committed prefixes with unauthorized candidate records. Check four topologies and require positive controls. Force a SQLite write failure before resuming the original debate alongside another user's same-name session and a new debate.
- **Verification** — All 389 checks passed with zero unauthorized hits and zero missing controls. All 438 Python tests passed. [Fault injection tests](tests/evaluation/memory/test_memory_isolation.py) detected a swapped private reading, absent recall, bypassed ownership or endorsement checks and leaks through events and public metrics. These fixtures check exact markers. Retrieval quality and live response comparisons remain in 02.7.5.2–5.

### 2026-12-26 · 02.7.5.2 Retrieval dataset and evaluation

- **Evidence** — Isolation checks establish who may see a record. In the [synthetic pilot](src/symposion/data/debate_memory_pilot.json), D09 lost a paraphrase before it could be ranked, D10 matched two meanings of “price” and D13 placed a long catalogue ahead of a relevant question. Three labeled items failed selection and three fell below rank 3 at the default budget.
- **Previous plan and decision** — Implement 02.7.5.2 as an [offline comparison](docs/guides/cli-reference.md#debate-memory-retrieval-evaluation) of ranked history and serialized requests. Move the conditional E5 reranking task to the MAS retrieval follow-up. Reranking alone cannot recover D09 from an empty list. Test semantic candidates inside the authorized scope later. Keep the current ranker fixed for 02.7.5.3.
- **Verification** — All 449 Python tests passed, including [11 retrieval tests](tests/evaluation/memory/test_debate_memory_retrieval.py). With a one-round window and K = 3, 11 of 13 positive probes recovered all required items at 2,048 characters. At 400 characters this fell to 9 of 13. Both runs passed all 16 belief checks with zero forbidden hits, attribution errors or packing discrepancies. One of two no-hit controls returned irrelevant history. The recent-only control returned none. The pilot leaves independent label review and live answer quality open.

### 2026-12-26 · 02.7.5.3 Fixed debate prefix and memory ablation

- **Evidence** — With W = 1 the three round 2 requests were identical for all four speakers across two transcripts. Round 3 had older history to recall. The previous fixed-evidence mechanism was limited to round 2, and allowing fresh searches or private decisions would change more than the answer context.
- **Previous plan and decision** — Keep the 02.6.3 communication controls intact. Extend fixed evidence to later peer responses for 02.7.5.3. [Replay](docs/guides/cli-reference.md#debate-memory-ablation) the speaker's previous citations, current peer reading, act and optional provisional revision. Exclude original answers and outcomes from the target round. Freeze provider requests and rotate condition order. Pass successful answers to 02.7.5.4, retaining incomplete triplets and all costs for 02.7.5.5. Track P01 correction separately.
- **Verification** — All 459 tests passed, including [10 ablation tests](tests/evaluation/memory/test_debate_memory_ablation.py). DeepSeek Flash generated 12 trials for `beliefs-02` and `acts-01`. Eleven passed, with three complete triplets, five corrections and 17 calls. P01 full failed the exact revision statement check after correction. Offline replay verified all successful targets and citations. Resume issued zero additional calls. Both sources address the same question. Quality and cost effectiveness remain ungraded.

### 2026-12-26 · 02.7.5.4 Memory-aware blind judge

- **Evidence** — Eleven answers passed generation checks. DeepSeek V4 Pro accepted four on the first attempt and three on correction. Seven initial grades used invalid older references. Three corrections failed on memory relevance and one on continuity. P03 lost all three grades and P04 lost full, leaving only P02 with a complete set of grades. The first format used 18 calls and 118,864 tokens.
- **Previous plan and decision** — Keep the six dimensions, common authorized reference and one correction per sample. Replace the joint evidence list in new requests with separate current and source fields. Allow an explicit [recovery run](docs/guides/cli-reference.md#debate-memory-judge) for rejected first-format samples only. Retain accepted grades, attempts and the original generation failure. For 02.7.5.5, report paired coverage, evidence format and judge costs separately before comparing strategies.
- **Verification** — All 469 Python tests passed, including [10 judge tests](tests/evaluation/memory/test_debate_memory_judge.py). Offline comparison of the 11 requests confirmed identical user payloads, anchors and permitted references. Recovery selected four samples without further calls. Live verification of the paired format is pending. See [pilot results](docs/research/evaluation.md#round-3-judge-pilot).

### 2026-12-26 · 02.7.5.5 Cost and effectiveness analysis

- **Evidence** — Window used three corrections across four trials, while Recall used none. Recall consumed 35.3% fewer generation tokens overall but used 776 more on the sole pair where both succeeded in one call. Four additional Pro requests recovered P04 full. P03 still failed the memory relevance check in every condition, despite 18 eligible older references per sample. The saved errors cannot identify the rejected fields.
- **Previous plan and decision** — Extend 02.7.5.5's paired analysis with separate single-call pairs, complete triplets and empty-recall controls. Count the 02.7.5.4 recovery ledger once and flag mixed formats. Retain the original failure in 02.7.5.3 and the full-history default in 02.7.4.4. Move further judge diagnostics and replication to the evaluation follow-ups in [TODO](TODO.md#deferred--mas-memory-evaluation-follow-ups).
- **Verification** — All 474 Python tests passed. [Offline analysis](docs/guides/cli-reference.md#debate-memory-costs) matched trial and judge records before and after recovery. The original 18 attempts and seven grades were preserved. The combined run has 22 judge calls, 144,146 judge tokens, 17 generation calls and 98,777 generation tokens. Eight of 11 valid answers were graded. Two of four speaker turns support all three conditions. [Results and limitations](docs/research/evaluation.md#debate-memory-cost-and-effectiveness) cover one question.

### 2026-12-27 · 02.UI.1 and 02.UI.8 terminal agent failure diagnostics

- **Evidence** — In a hybrid response round the stream identified a failed speaker and the terminal reported the first rejected answer. Both omitted the reason the corrected answer failed.
- **Previous plan and decision** — Extend the existing event protocol with an optional public reason on agent failure. Render the final reason in the execution timeline and print it to stderr. Preserve the round and debate failure summaries.
- **Verification** — An offline regression triggers two distinct validation errors and checks the second reason in the event and terminal while keeping a model-supplied passage string private.

### 2026-12-27 · 02.UI.9 Memory visualization

- **Evidence** — After 02.7.4 and 02.7.5 the API accepted three memory modes. The browser created only full-history sessions. The default two-round Hybrid debate has no material older than a one-round window when speakers respond.
- **Previous plan and decision** — Extend the completed 02.UI.1–8 workspace with 02.UI.9.1–5. Start with launch settings and read-only mode labels. Reuse the Inspector for subsequent steps and keep private access explicit. Keep the existing 02.7.4.4 storage and resume contract and the 02.7.5.5 evaluation baseline.
- **Verification criteria** — Check creation in all three modes, switching modes, invalid limits, legacy sessions, saved configuration on resume and a three-round Decentralized preview. Verify later views against committed records and actual requests. Keep private content out of public snapshots and events.
- **02.UI.9.1 verification** — The frontend build, 11 Node tests and 476 Python tests passed. A local browser check covered all three scripted modes, invalid input, mode switching, read-only resume, and desktop and mobile layouts. SQLite preserved custom recall limits on resume. The short desktop layout now scrolls above the footer. No live provider calls were made. 02.UI.9.2–5 remain planned.

### 2026-12-27 · 02.UI.9.2 Memory Inspector

- **Evidence** — In a scripted exchange, Epictetus records a reading in round 3 about a premise Epicurus published in round 2. The stored reading also includes a private reason. An opening belief may survive several rounds unchanged. Some saved Centralized openings also contain tracked beliefs.
- **Previous plan and decision** — 02.UI.9.1 showed the configured history mode. 02.UI.9.2 adds a separately confirmed snapshot for one owner through one committed round. Reuse 02.7.3 extraction and 02.7.4 visibility rules, verify the saved projection, and link each claim or reading focus to its message-local argument. Keep shared records, actual injection and version history in 02.UI.9.3–5 respectively.
- **Verification criteria** — Check owner and round isolation, confirmation, redaction, retention, narrowing, withdrawal, legacy replay, and source navigation. Changing the selected speaker or cutoff must hide revealed records.
- **Verification** — 479 Python tests, 12 Node tests and the production build passed. Local scripted browser checks covered desktop and mobile, changing speaker and round, and navigation from a reading to the peer premise. No live model calls were made.

### 2026-12-29 · 02.UI.9.3 Shared Memory

- **Evidence** — 02.UI.9.2 exposed private interpretations and beliefs. The scripted responses repeated a clarification without endorsing it. The 02.7.3.4 extractor preserves questions by origin and records explicit unanimous claims per round. It does not decide when a question is resolved.
- **Previous plan and decision** — Extend Inspector → Memory with a default Shared view alongside the gated Private view. Apply the existing source visibility rules to each reader, including the Chair where present. Group identical questions only within one round and retain every source link. New scripted direct responses explicitly endorse the clarification in round 2 only. Existing records and live generation remain unchanged. Actual prompt use stays in 02.UI.9.4 and version history in 02.UI.9.5.
- **Verification criteria** — Check all four topologies, isolation between sessions, missing or inconsistent records, committed cutoffs and legacy replay. Verify that the scripted agreement has both links, repeated wording in round 3 adds no endorsement, and each link opens the correct public node.
- **Verification** — 481 Python tests, 14 Node tests and the production build passed. Desktop and phone-sized browser checks covered reader selection, the Chair's two sources, earlier cutoffs, and navigation to the public argument. All checks used local data without provider calls.

### 2026-12-29 · 02.UI.9.4 Retrieval Trace

- **Evidence** — 02.UI.9.2–3 show memory after a round. Existing turns saved the mode and aggregate character counts without a candidate list. In the scripted round 3 example the two highest matches already appear in the window. A reading saved in round 2 qualifies because its source is in round 1.
- **Previous plan and decision** — Capture decisions in the 02.7.4 packer and commit them with each private turn. Resolve display text against the speaker's authorized earlier records on explicit confirmation. Preserve ranking and budget behavior, distinguish scripted packing from live injection and leave earlier unrecorded selections unknown. Version changes remain in 02.UI.9.5.
- **Verification criteria** — Compare decisions with the model request and its retry, account for every visible candidate and serialized character, and check denial, redaction, incomplete rounds, mixed legacy resume and public source navigation.
- **Verification** — 485 Python tests, 16 Node tests and the production build passed. Local desktop and phone-sized browser checks covered the scripted trace. The desktop check also covered switching speakers and rounds, opening the original premise and reducing the limit from 2,048 to 100 characters. The 380-character reading no longer fit. Model request tests used a local stand-in. No paid calls were made.

### 2026-12-29 · 02.UI.9.5 Memory Evolution

- **Evidence** — The active snapshot in 02.UI.9.2 drops superseded and withdrawn claims. The 02.UI.7 timeline read decisions directly from saved turns. A speaker can retain a claim in several rounds, so counting decisions overstates the number of versions.
- **Previous plan and decision** — Complete 02.UI.9 by sharing one timeline between Arguments and Inspector → Memory → Evolution. Verify the selected speaker's committed history with the 02.7.3.3 version rules and 02.7.3.5 checkpoint records. Link each decision to the effective publication and the peer trigger when present. Keep the saved format, scripted retention and full-history default unchanged.
- **Verification criteria** — Retention preserves the version and source. Changes advance the version. Withdrawal preserves the earlier wording in history only. Respect the selected round, require separate confirmation, reject inconsistent records and preserve the chain after resume.
- **Verification** — 487 Python tests, 18 Node tests, 389 memory isolation checks and the production build passed. Tests covered interruption, resume and mixed checkpoint formats. Desktop checks used temporary scripted revisions to verify narrowing, withdrawal, earlier cutoffs and both argument links. A phone-sized browser verified the default retention preview and navigation to the peer premise. No model calls were made.

### 2026-12-29 · 02.8 Single Agent Memory Migration

- **Evidence** — Debate speakers still use [Session](src/symposion/agent/session.py) and its history window. The [round runtime](src/symposion/mas/runtime.py) disallows independent chat stores and extraction so that one failed speaker can roll back the round. Shared Agent modules and CLI registration still import chat memory code.
- **Previous plan and decision** — 02.6.5.5 grouped chat memory in Symposion. The 02.7.1 follow-up proposed extending ownership to named chats. Move that proposal and the 01.4.3–4 memory experiments to the 02.8.2 handoff. Keep 02.7 MAS Memory and 02.UI.9 in this repository. Preserve prior lessons and user databases throughout the split.
- **Verification criteria** — For 02.8.1, verify the annotated tag resolves to `91e8ff1` and contains both implementations, tests and teaching fixtures. For 02.8.2–6, verify independent offline operation, shared runtime imports, CLI behavior, debate replay, access boundaries and documentation links.
- **Verification** — The local tag resolves to `91e8ff1b206c18e964d4d1319e769b227ebbde53`. Its tree matches the pre-migration checkout. Both memory implementations, pilot datasets, evaluation modules, tests, lessons and Inspector components are present. The tag excludes `data/sessions/`. Only 02.8.1 is complete.

### 2026-12-29 · 02.8.2 Standalone Project

- **Evidence** — The tagged chat implementation uses the turn runtime, provider adapters and Mill corpus alongside `memory/`. The mocked routing test also assumed a locally processed corpus, which a fresh checkout lacks.
- **Previous plan and decision** — Preserve the 02.8.1 baseline and prove standalone use before 02.8.3. Copy the single-agent path into the sibling Git repository `agent-memory-lab` with its own CLI, synthetic pilots and `data/sessions/agent-memory-lab.sqlite3` for new named chats. Use bundled passages for the mocked routing test. Keep the original source, sessions and MAS runtime intact.
- **Affected features** — 02.8.2 carries over 01.4.3–4 and the 01.4.5 routing exercises. The destination's `docs/migration.md` records the interface mapping. Named chat ownership and the Phase 01 follow-ups remain open in its `TODO.md`. Symposion cleanup and the final handoff remain in 02.8.3–6.
- **Verification criteria and results** — 165 tests passed against both the source and an installed wheel in environments without Symposion, PyTorch or sentence-transformers. The offline replay restored nine turns, retrieved T1 and T8 for M03 and reused all five eligible excerpt vectors on the second lookup. Scripted chat, retrieval input validation and routing previews worked outside the checkout. These checks used fixture vectors and model responses. Live providers and E5 inference were not exercised.

### 2026-12-29 · 02.8.3 Agent Runtime

- **Evidence** — Every debate speaker used a session with optional chat storage and extraction. The orchestrator checked those settings before each round and passed a model to commit a turn. The chat CLI, routing evaluation and memory answer evaluation also called that runtime directly.
- **Previous plan and decision** — Keep CLI retirement in 02.8.4. Move window selection to `agent.history` and make `Session.commit_turn(turn)` append only an accepted turn. Keep the shared tool registry focused on search, read and answer. Isolate chat storage, extraction, recall tools and prompts in `legacy_chat` until those command paths retire. The shared task schema now accepts current and recent dialogue sources alongside `none`. Older chat retrieval lives in the standalone project.
- **Affected features** — 02.8.3 preserves the private turn and public round boundaries from 02.6.5.4, moves the history selector from 02.6.5.5, and keeps 02.7.3–4 under MAS control. The original Phase 01 commands still use the temporary adapter. Remove it with those registrations in 02.8.4. The full baseline comparison remains in 02.8.5.
- **Verification criteria and results** — 490 offline tests passed, including an independent two-speaker opening without chat memory or embedding imports, windowed preparation, commit, rollback and resume. All 389 memory isolation checks passed across four topologies. The 36 model requests from two scripted three-round decentralized debates (plain and structured) matched `pre-single-agent-memory-split` exactly. Both updated examples ran offline. No live provider or embedding inference was used.

### 2026-12-29 · 02.8.4 CLI and Dependency Cleanup

- **Evidence** — Registering the old evaluation commands loaded chat retrieval and the E5 adapter during CLI startup. Both topology costs and debate memory costs still use the validation and aggregation helpers in `evaluation.costs`. The three experiment groups also remain in use by the debate ablation.
- **Previous plan and decision** — Retire the 02.8.3 bridge and the migrated command paths. Keep [basic chat](docs/guides/cli-reference.md#multi-turn-chat) in memory with all turns by default or `--window-size K` for a shorter request. Move named chats, extraction, semantic recall, on-demand routing and their pilots out of Symposion. Remove the semantic extra and preserve the shared cost helpers, UI extra, debate memory modes, session options and databases.
- **Affected features** — The 02.6.5.5 chat modules and tests are available at `pre-single-agent-memory-split` and continue in `agent-memory-lab` under `src/agent_memory_lab/memory/` and `tests/`. Use `agent-memory-lab chat` for the previous chat flags. Run `extraction`, `memory-retrieval`, `memory-answers`, `routing` and `costs` under `agent-memory-lab evaluate`. The 02.6 and 02.7.5 evaluations remain in Symposion. The complete topology comparison and lesson handoff stay in 02.8.5–6.
- **Verification criteria and results** — 391 Symposion tests and 165 tests in a separate copy of the lab passed offline. A clean wheel installation with only Symposion registered 14 commands and 15 evaluation targets, ran chat, passed 389 isolation checks and ran all 16 debate retrieval probes. Resuming a scripted three-round decentralized debate with recall produced a byte-identical six-message transcript. The original SQLite files retained their file IDs, sizes and modification times. No live requests or model downloads were used.

### 2026-12-29 · 02.8.5 Regression Checks

- **Evidence** — A saved transcript can replay correctly even if a resumed speaker receives different evidence. The first two rounds fit a one-round history window at answer time. Round 3 is the first chance for an older reading to be included or excluded by the character budget.
- **Previous plan and decision** — Keep the 02.8.5 baseline comparison and extend [the session tests](tests/cli/test_debate_sessions.py) to interrupt after round 2. Compare both speakers' four Inspector views with uninterrupted controls at rounds 2 and 3. Verify the same third-ranked reading fits at 2,048 characters and is excluded at 100. The regression test runs without Git history.
- **Affected features** — 02.7.2–5, 02.UI.9.2–5 and 02.8.3–5. The migration preserves the existing [retrieval limitations](docs/research/evaluation.md#pilot-results), including D10's unrelated price match. The ranking follow-up stays open.
- **Baseline comparison** — Ran the scripted Epictetus and Epicurus debate under `pre-single-agent-memory-split` (`91e8ff1`) and the working tree. Tested full, window and recall on all four topologies, plus the 100-character recall case. Used matched rounds for independent, centralized and hybrid, and three rounds with belief revision for decentralized. Ignoring generated debate IDs and timing fields, all 180 speaker step requests, 60 turns, 64 memory records, retrieval decisions and transcripts matched. All 17 continuations from tagged checkpoints matched uninterrupted runs. The 43 completed session replays reproduced their own exports byte for byte.
- **Verification** — 392 Python tests, 18 frontend tests and the frontend build passed. The 389 isolation checks and 16 retrieval probes matched the tag row for row at the tested settings. Complete evidence coverage was 11/13 at 2,048 characters and 9/13 at 400. Checked 48 Inspector snapshots across speakers, rounds, budgets and views against the tag. The browser opened a tagged session, hid private results on scope changes and followed a round 3 retention trigger to the peer's round 2 premise. Used temporary databases and scripted responses only.

### 2026-12-29 · 02.8.6 Documentation and Handoff

- **Evidence** — After 02.8.4–5, the old chat diagram still presented SQLite and E5 as part of Symposion. A local scan found 48 distinct broken file or heading references across the documentation, including removed modules and missing presentation files. The standalone checkout has no configured remote.
- **Previous plan and decision** — Finish the 02.8.2 handoff while preserving lesson numbers, historical pilot results and the baseline tag. The [guide](docs/archive/agent-memory-lab.md) maps commands and database locations using checkout-relative instructions. The [architecture](docs/architecture/overview.md) and [lesson index](docs/README.md) separate the current speaker loop and MAS round commit from the lab's named chat experiments. Keep 02.6.5.10 for checking links after future P1 moves.
- **Affected features** — 01.4.1–2 and the shared execution rules remain here. 01.4.3–4, the 01.4.5 chat pilots, 01.6 examples and the 02.7.1 named chat proposal continue in Agent Memory Lab. Its TODO records the remaining R06, HTTP 400 and encoder investigations. Symposion retains shared tool reliability, 02.7 debate memory and 02.UI.9. This closes 02.8 without migrating user data.
- **Verification criteria and results** — Check links in both checkouts and the lab's lesson and module paths. Parse documented CLI arguments without sending requests. Replay both projects offline. Symposion ran both chat turns, all four matched topologies and the recall demo. A completed Hybrid session replayed byte for byte from a temporary database. All 389 isolation checks passed and the 16 retrieval probes ran. The lab restored nine turns, found T1 and T8 for M03, reused five cached vectors and previewed R05 and R07. All 58 selected Symposion tests and 165 lab tests passed. No live providers or E5 inference were used.

### 2026-12-29 · 02.9 MAS Architecture Refactoring

- **Evidence** — At `503b06a`, the CLI rejects belief revision without dialogue acts, the web form fills in prerequisites and resume validates only part of the stored rules. MAS and evaluation have 35 and 27 Python files respectively. Even chat help imports the evaluation suite.
- **Previous plan and decision** — After 02.8, extend the deferred 02.6.5 cleanup. First unify debate rules in 02.9.1 while preserving interface defaults and explicit live consent. Then move modules in separate, behavior-preserving changes.
- **Affected features** — 02.9.1 covers 02.3 exchange options, 02.5 matched rounds, 02.7.2 resume, 02.7.4 memory and 02.UI launch. Map 02.6.5.6 → 02.9.4, .7 → 02.9.3, .8 → 02.9.5, .9 → 02.9.6 and .10 → 02.9.8. Add MAS organization, test grouping and compatibility review in 02.9.2, .7 and .9.
- **Verification criteria** — Compare CLI and web effective settings across four topologies. Check incompatible inputs, legacy and inconsistent saved options, live opt-in, interrupted runs and replay. Later moves must preserve imports, discovery, experiment results, previews and documented entry points.

### 2026-12-29 · 02.9.1 Unified Debate Configuration

- **Evidence** — Belief revision required an explicit flag chain in the CLI. The API inferred that chain and accepted stored combinations without the same checks. The isolation fixture also supplied unused dynamic limits to fixed runs.
- **Previous plan and decision** — Preserve both input conventions. Use [DebateConfig](src/symposion/mas/config.py) to resolve the capabilities, termination policy and context budget before [dispatch](src/symposion/mas/runner.py). Save effective settings using existing SQLite fields. Accept historical full history, implicit chair structure and default dynamic limits. Pass round limits only to dynamic isolation cases.
- **Affected features** — 02.3, 02.5, 02.7.2, 02.7.4, 02.7.5.1 and 02.UI.4 now share these rules. Live authorization and transcript paths stay with the adapters. The [architecture guide](docs/architecture/overview.md#how-debate-settings-reach-the-runner) describes the boundary.
- **Verification criteria and results** — All 399 Python tests passed. Eight paired CLI/web configurations across four topologies produced identical saved options. Invalid combinations failed before model setup. Six sessions interrupted after round one on `503b06a` resumed locally, and completed replay reproduced each exported transcript byte for byte. All 389 isolation checks passed with zero unauthorized hits and zero missing controls. No live provider calls.

### 2026-12-29 · 02.9.2 MAS Package Organization

- **Evidence** — After 02.9.1, 36 Python files shared the MAS root. A single belief update crossed decision, versioning and checkpoint modules with no directory boundary to help readers follow it.
- **Previous plan and decision** — Move 27 modules into [topology, communication, deliberation, memory and persistence](docs/architecture/overview.md#mas-package-guide). Keep dispatch, configuration and the shared runtime at the root. Retain the CLI adapters until 02.9.5 and the old import paths pending 02.9.9. The former memory module now lives in `memory/records.py`. Private and shared projections moved to `memory/private.py` and `memory/shared.py`.
- **Affected features** — 02.2–02.5 debate execution, 02.6 experiments, 02.7 memory and resume, and 02.UI.9 Inspector now use the new paths. The SQLite schema, transcript format and CLI options are unchanged.
- **Verification criteria and results** — All 402 Python tests passed. Against the pre-move 02.9.1 working tree, 13 scripted configurations matched across four topologies, including 180 requests, transcripts and seven SQLite tables after normalizing IDs and timing. All 17 interrupted sessions resumed and 43 completed replays reproduced their transcripts byte for byte. All 389 isolation checks passed. The 16 retrieval probes and 48 Inspector views matched the baseline. The unpacked wheel passed the import checks and Hybrid recall replay. No live provider calls.

### 2026-12-29 · 02.9.3 Evaluation

- **Evidence** — Memory ablation and judging imported the private `topology_fixed._digest`. Memory grading also depended on topology's rubric, judge and repair instructions. Topology dataset construction and quality analysis computed the same sample IDs separately.
- **Previous plan and decision** — Complete the deferred 02.6.5.7 cleanup under 02.9.3. Split [topology, memory and corpus retrieval](docs/research/evaluation.md#evaluation-package-guide) and move reusable validation, fingerprints and metrics to [shared](src/symposion/evaluation/shared/). Keep transcript identities in the topology dataset and experiment-specific grading policies in their own packages. Retain the old imports until the 02.9.9 audit.
- **Affected features** — 02.6.1–02.6.3 topology experiments, 02.7.5 memory evaluation and the Mill retrieval pilot. The 15 evaluation commands, existing grades and offline viewer retain their formats. CLI loading and viewer organization remain scheduled for 02.9.5 and 02.9.6.
- **Verification criteria and results** — All 407 Python tests passed. From source and the unpacked wheel, 52 offline commands reproduced 108 pre-move outputs byte for byte, including help, grading previews, recovery, reports and HTML. Replaying saved runs with matching inputs reproduced 39 historical files. The judge configurations matched 110 pilot, 106 communication and 80 budget requests plus 11 eligible memory answers. No live provider calls.

### 2026-12-29 · 02.9.4 Tools

- **Evidence** — The 341-line registry mixed registration rules with search, passage access, answer decoding and graph repair. The policy demo repeated field definitions. The request builder and correction path assembled strict function schemas separately.
- **Previous plan and decision** — Complete 02.6.5.6 under 02.9.4. Keep [registration rules](src/symposion/agent/tools/registry.py) separate from the [built-in capabilities](docs/architecture/overview.md#speaker-tools). Choose the answer format per speaker and retain the public name `answer`. Execution policy still checks batches and budgets. The runtime and turn recovery still limit retries.
- **Affected features** — 01.4.5.2.5–6 tool registration and recovery, 02.3.1 structured submissions, 02.7.2 resume and 02.7.5 evaluation. Keep CLI and demo entry points in place until 02.9.5. Review the forwarding module in 02.9.9.
- **Verification criteria and results** — All 411 Python tests passed. Source and unpacked wheel matched 52 pre-move request and schema cases and all 108 outputs of 52 offline commands. Across four topologies and 13 scenarios, 180 scripted requests, transcripts and normalized rows in seven SQLite tables matched. All 17 interrupted runs resumed and 43 completed replays reproduced the transcripts byte for byte. The 389 isolation checks passed and 16 retrieval probes matched. No live provider calls.

### 2026-12-29 · 02.9.5 CLI and demo removal

- **Evidence** — The CLI imported the debate runtime and experiment modules at startup. Fixed decisions ran inside speaker turns, peer reading, belief revision, dialogue acts, Chair assignments and progress checks. Two browser examples appeared alongside saved debates. The single-passage policy and peer-reading experiments already used real model requests.
- **Previous plan and decision** — 02.6.5.8 originally proposed packaging offline previews separately. The revised scope removes scripted generation. Move CLI setup, output and session handling into [cli](src/symposion/cli/). Retire `demo`, `policy --preview` and the fixed chat and debate paths. Replace the profile, task intent and runtime event scripts with [profile](tests/agent/test_agent_profiles.py), [intent](tests/agent/test_task_intent.py) and [event](tests/mas/test_runtime_events.py) tests. Keep the model-backed A/B and transcript inputs for peer reading.
- **Affected features** — 01.1–01.4 speaker commands, 02.1–02.5 debate execution, 02.7.2 persistence and 02.UI.2–4 launch and session selection. Require `--live` for new CLI responses and interrupted model sessions. The web server requires `--allow-live` plus an explicit request. Old scripted sessions remain readable and cannot generate further rounds. Keep search, import, evaluation and replay available offline. The remaining workspace and HTML replay organization stays in 02.9.6.
- **Verification criteria and results** — All 413 Python tests and 18 frontend tests passed. The frontend built successfully. A clean wheel installation exposed 13 commands and 15 evaluation targets. With identical local responses, 189 prepared DeepSeek requests across 15 scenarios matched the pre-change baseline in source and installed builds. Source and installed code reproduced the same 108 outputs for 52 offline commands, including 389 isolation checks. Completed sessions created before removal replayed byte for byte for all four matched topologies. Browser checks covered an empty read-only library, archived rounds, required consent and a completed Hybrid debate with a local test provider. No live provider requests.

### 2026-12-29 · 02.9.6 Frontend and replay

- **Evidence** — The flat frontend mixed session selection, subscriptions and feature views. The former evaluation viewer combined command parsing, experiment selection, score and cost joins, template loading and file output.
- **Previous plan and decision** — Complete 02.6.5.9 under 02.9.6. Group the [workspace](docs/architecture/overview.md#live-workspace-and-offline-replay) by feature. Keep the offline export independent of React and FastAPI. Only the [loader](src/symposion/replay/loader.py) needs evaluation code to validate recorded costs and grades.
- **Affected features** — 02.UI.3–9 workspace views and 02.6.4 experiment replay retain their commands, data formats and display order. The 02.9.9 compatibility audit covers the former `symposion.evaluation.viewer` import.
- **Verification criteria and results** — All 419 Python and 21 frontend tests passed. The production build and TypeScript unused-symbol checks passed. Built CSS matched the baseline. In a browser, switching and refreshing saved sessions preserved the selection. A locally simulated debate delivered 44 events through completion. Checked memory, arguments, metrics, batch switching, keyboard navigation and the comparison table. Source and clean wheel exports matched the five pre-move HTML files byte for byte (defaults, ungraded run, graded baseline, communication ablation and budget). No paid calls.

### 2026-12-29 · 02.9.7 Tests

- **Evidence** — The flat Python suite contained 419 cases across 66 modules. A 675-line API file mixed event buffer checks, server setup, session handling, Inspector views, memory access and retrieval.
- **Previous plan and decision** — Extend 02.6.5.1 under 02.9.7. Group tests by the subsystem they exercise and keep the top-level path and instrumentation checks beside the matching package layout. Replace `tests/test_live_api.py` with [seven focused modules](tests/web/) and a [shared HTTP fixture](tests/fixtures/live_api.py). Update lesson paths and focused commands in the same move.
- **Affected features** — The [test guide](tests/README.md) maps the speaker, CLI, MAS, evaluation, replay and web suites. The split covers 02.UI.1–9 and 02.7 memory access. This changes test import paths only. Runtime interfaces and the frontend test layout remain unchanged.
- **Verification criteria and results** — All 419 distinct methods were discovered in 72 modules. Names, method syntax trees and skip conditions matched the original inventory. Both discovery commands passed all 419 cases. The 25 web cases, 60 MAS memory cases and 13 focused lesson targets also passed separately. Without site packages, 396 cases passed and 23 UI-dependent cases skipped, including 22 HTTP tests. All three buffer tests still ran. All 21 frontend tests passed.

### 2026-12-29 · 02.9.8 Documentation

- **Evidence** — The speaker guide still described scripted generation. The workspace guide directed readers to the HTML exporter to start a server. The lesson index split the debate memory table and mixed current workflows with earlier experiments.
- **Previous plan and decision** — Complete the 02.6.5.10 path review under 02.9.8. Keep the product overview in the [README](README.md) and give readers [task-based entry points](docs/README.md#current-system) alongside the numbered lessons. Identify prerequisites, local data and model charges before each workflow.
- **Affected features** — The guides follow the 02.9.1–7 package moves and cover the 02.8 chat memory handoff, 02.7 debate memory, 02.UI workspace and 02.6 experiments. The [CLI reference](docs/guides/cli-reference.md) distinguishes server startup, SQLite resume and offline HTML export. Compatibility decisions remain in 02.9.9.
- **Verification criteria and results** — Local links and section anchors resolved. Parsed 122 documented CLI examples across both projects and checked 35 lab paths. Ran local passage search and reading, 389 isolation checks, 16 retrieval probes, a topology preview and HTML export. With a simulated provider, all four matched topologies completed, recall produced memory metrics and a completed Hybrid session replayed byte for byte without a model call. All 419 Python tests passed. No paid requests.

### 2026-12-29 · 02.9.9 Compatibility

- **Evidence** — Only compatibility tests used the 26 flat MAS modules, 23 flat evaluation modules and two temporary entry points. Importing the topology rubric also loaded the pilot and debate schedules. Five memory evaluation modules obtained profiles through the runner. Two test subprocesses assumed the checkout was two directories above the installed package.
- **Previous plan and decision** — The package moves preserved imports pending this review. Verify replacements, migrate callers and retire the 51 temporary modules, the package path extensions and the eager pilot exports. [Document script changes](docs/archive/python-imports.md), including patch targets. Retain the explicit domain and schema exports that predate 02.9, the speaker API, memory record exports and the mapping-based experiment entry point. Resolve test fixtures relative to the tests.
- **Affected features** — Closes 02.9.1–9 and the earlier 02.6.5.6–10 tasks. External Python scripts using retired paths must update imports. CLI commands, API payloads, SQLite state, transcript and experiment formats are unchanged.
- **Verification criteria and results** — Compared source and isolated wheels before and after cleanup. All 29 help pages, sample search, 389 isolation checks, 16 retrieval probes, topology preview and offline replay HTML matched byte for byte. Across all four topologies, the new wheel replayed completed sessions without model calls and resumed first-round checkpoints from the previous wheel. With local model responses and fixed clocks the transcripts matched uninterrupted runs. All 419 Python tests passed from source and from the [installed wheel](tests/README.md#check-an-installed-wheel) with local UI dependencies. The base wheel passed 396 tests and skipped 23 UI-dependent cases. No paid requests.

### 2026-12-29 · 02.10.1 Primary Debate Architecture

- **Evidence** — The CLI started with Independent openings and the workspace with two-round Hybrid. Neither exercised the private decision sequence from 02.3. With a one-round window, [older memory first becomes eligible in round three](docs/guides/user-guide.md#memory-configuration). The [communication ablation](docs/research/controlled-experiments.md#communication-ablation) found no consistent advantage for Chair assignments. The sample cannot establish a best topology.
- **Previous plan and decision** — The proposed capability expansion across topologies would introduce more combinations. Replace that proposal with 02.10.1–5. Concentrate new work on direct peer exchange. Keep the original 02.3 deliberation and termination policies, 02.4 Chair and 02.5 Hybrid implementations. Choose three rounds for a repeatable exchange and keep full history pending more [memory evidence](docs/research/evaluation.md#debate-memory-cost-and-effectiveness).
- **Affected features** — 02.9.1 configuration and 02.UI.4 launch defaults change for new debates. Preserve 02.6 comparisons, 02.7.2 resume and 02.7.4 memory controls. Defer experiment isolation, command and form simplification and the architecture walkthrough to 02.10.2–5 respectively.
- **Implementation** — [New launches](src/symposion/mas/config.py) without a topology use the primary sequence. [Explicit schedules](docs/guides/cli-reference.md#debate-options) keep their historical flags. Matched runs stay at two rounds. The browser reads defaults from the workspace API. Session recovery uses the stored configuration.
- **Verification criteria and results** — All 423 Python tests and 21 frontend tests passed. The frontend built successfully. A browser launch with local model responses committed three rounds, two beliefs, four private readings, six issues and one agreement. Verified third-round recall separately, CLI interruption with web continuation and CLI replay, live consent, the four-schedule T01 preview and all 389 isolation checks. No paid model calls. Answer quality remains unmeasured for this run.

### 2026-12-29 · 02.10.2 Experimental Topology Isolation

- **Evidence** — After 02.10.1, starting a default debate still imported all four schedules. Loading a checkpoint imported Chair execution through `ChairResult`. Even a [topology preview](tests/evaluation/test_evaluation_packages.py) loaded the debate runners.
- **Previous plan and decision** — Keep all controls reproducible. Give the [primary runner](src/symposion/mas/runner.py) a direct path to Decentralized exchange. Load [control schedules](src/symposion/mas/topology/experiments.py) only when selected. The pilot preserves its four-way rotation, two matched rounds, fixed openings and shared assignments. Persistence reads the Chair record from the message protocol.
- **Affected features** — 02.10.1 launch defaults, 02.6 evaluation formats, 02.7.2 checkpoints and 02.7.4 memory permissions stay unchanged. CLI option grouping and workspace simplification remain in 02.10.3 and 02.10.4.
- **Verification criteria and results** — All 425 Python tests passed. Fresh processes loaded only the Decentralized schedule for primary launch and replay, and no schedules for offline reports and preview. Across 38 CLI invocations with local model fixtures, 10 pre-change sessions replayed without model calls and nine interrupted sessions resumed. Model requests, output, available transcripts and SQLite records matched under fixed clocks, excluding database timestamps. All 389 isolation checks passed. The 24-trial preview, three rebuilt datasets, quality and cost reports, five HTML replays and isolation results matched the previous 40 files byte for byte. No paid model calls.

### 2026-12-29 · 02.10.3 CLI and configuration simplification

- **Evidence** — After 02.10.2, both the command and the form still offered four schedules. Explicitly choosing Decentralized on the CLI bypassed the private decision defaults. A single launch path removes that ambiguity.
- **Previous plan and decision** — 02.10.3 originally kept explicit controls in advanced help and 02.10.4 deferred removing the form selector. Move selector removal into 02.10.3 across CLI, API and the form. Reject requests that still specify a topology so an obsolete command cannot launch a different paid debate.
- **Affected features** — Narrow the public launch path from 02.10.1. Retain 02.10.2 control implementations, 02.6 matched evaluations and 02.7.2 saved configurations. Leave broader form simplification in 02.10.4.
- **Verification criteria and results** — All 431 Python and 21 frontend tests passed. The frontend built successfully. Checked CLI help, rejected launch options, OpenAPI and resume conflicts. In the browser the new form omitted topology and completed three rounds. A saved Hybrid session resumed after its opening and completed round two. With local model fixtures, ten pre-change sessions across four schedules replayed without model calls and nine interrupted sessions resumed with matching requests and transcripts. All 389 memory isolation checks passed. All 40 offline evaluation and replay files matched the 02.10.2 results byte for byte. No paid requests.

### 2026-12-29 · 02.10.4 UI Simplification

- **Evidence** — After 02.10.3 the form still required a unique name before the question and placed provider settings before speaker selection. The default debate needed no configuration changes.
- **Previous plan and decision** — Grouping optional controls still left a naming step. Let the browser derive a short name from the question and check the loaded library for duplicates. Keep explicit names editable and report conflicts without retrying a paid launch. Put provider, model, deliberation and memory under **Debate settings**. Keep confirmation outside and reset it when the provider or model changes.
- **Affected features** — 02.UI.4 changes for new browser sessions. Keep 02.10.3 API and CLI inputs, 02.7.2 resume and the stored settings of historical debates intact.
- **Verification criteria and results** — The frontend built and all 24 frontend tests and 26 Web tests passed. Browser checks covered desktop and narrow layouts, duplicate names, collapsed invalid fields and paid usage confirmation. With a local model fixture a default debate completed three rounds, a second run of the same question used Recall and dynamic termination, and a saved Hybrid debate resumed its second round with only `live` in the request. No paid requests.

### 2026-12-29 · 02.10.5 Architecture Documentation

- **Evidence** — The architecture overview followed a two-round Hybrid debate. The execution walkthrough followed a Centralized debate. Both introduced a Chair to readers starting a three-round Decentralized exchange.
- **Previous plan and decision** — Replace the Hybrid overview with [one direct exchange](docs/architecture/multi-agent.md) from `beliefs-02`. Use the [code map](docs/architecture/overview.md) to locate each step. Keep the [Centralized walkthrough](docs/multi-agent/debate-walkthrough.md) and move the recorded [Hybrid example](docs/multi-agent/topologies.md#recorded-example-from-hybrid-01) into the historical lessons.
- **Affected features** — Document the 02.10.1–02.10.4 launch path, 02.3 private decisions, 02.7 memory and recovery, and 02.UI inspection. Preserve 02.4–02.6 experiments and saved sessions. No runtime changes.
- **Verification criteria and results** — Checked recorded targets and model counts, reconstructed the round 3 inbox, belief versions and Recall records offline, and rendered the nine-node Mermaid diagram in a browser. The three documented checks, 204 MAS tests and 24 frontend tests passed. Checked local Markdown links and anchors. No paid requests.

### 2026-12-30 · 02.11 Dialogue and interaction refinement

- **Evidence** — In `beliefs-02`, all four responses returned to the distinction between physical pain and fear. [Peer targets](src/symposion/mas/communication/messages.py) exclude questions, while [response validation](src/symposion/mas/communication/response.py) requires another question. Delivery identifies who saw the message but leaves the intended respondent unclear.
- **Previous plan and decision** — Prioritize question tracking in the current pair before adding guests. The proposed registry, topic selection, group communication and turn-taking move from 02.11–02.14 to 02.12–02.15. Autonomous termination moves to proposed 02.16. Social memory, synthesis, user participation and broader evaluation remain unnumbered proposals.
- **Affected features** — Start with 02.11.1.1 only. Keep 02.2 delivery, 02.3 peer focus, act and termination rules, 02.6 comparison protocols and 02.7 ownership and atomic commits intact. Later slices extend the existing 02.6.2 act and repair audit.
- **Verification criteria** — Reject invalid or self-directed peer IDs and metadata on other roles. Check multiple questions, public output, old untracked graphs, recovery and unchanged recipient lists. Later verify that only committed, visible answers count and measure repetition separately from semantic relevance.

### 2026-12-30 · 02.11.1.1 Question representation

- **Evidence** — An opening has an empty inbox. The previous progress check accepted any question as evidence of a user request and could present the last peer question to the user at the round limit.
- **Previous plan and decision** — Extend public question nodes only. Supply the other speaker's ID from the roster even in round one. The existing answer call sets `addressed_to` and its bounded retry preserves the same choices. The stored session pins this protocol. Older sessions and matched controls keep their original format.
- **Affected features** — 02.11.1.1 adds [per-question validation](tests/mas/communication/test_question_representation.py) and labels in the CLI, Discussion and Arguments. 02.3.5 now checks explicit user addresses for shared ambiguity and the round-limit prompt. Stop thresholds, inbox routing and peer focus stay unchanged. Question targets and answer links remain pending in 02.11.1.2–02.11.1.5.
- **Verification criteria and results** — 439 Python tests, 25 frontend tests, the frontend build and 389 memory isolation checks passed offline. Covered mixed audiences, a different pair of speakers, both repair formats, CLI interruption, web resume and JSONL replay. Reconstructed 12 historical messages from `beliefs-02` and `acts-01` without adding addresses. Live model choice of respondent remains unverified.

### 2026-12-30 · 02.11.1.2 Question-aware peer understanding

- **Evidence** — In `beliefs-02`, the reader of `1-epictetus` mentioned `q1` in its uncertainty and selected `i1`. Only `a1`, `i1`, `p1`, `p2` and `p3` were eligible. Adding an audience in 02.11.1.1 left that selection rule unchanged.
- **Previous plan and decision** — Previously, a reader could only target a supporting claim or inference. Now [the eligible set](src/symposion/mas/communication/messages.py) includes questions addressed to this recipient or to all speakers. The existing reading call prefers a relevant direct question and explains what it asks. The latest peer message is the only candidate in this schedule. Checking for earlier answers awaits 02.11.1.4–02.11.1.5.
- **Affected features** — 02.3 uses the same focus for deliberation, correction and publication. 02.7 validates that focus in private memory, recovery and blind evaluation. Question eligibility leaves delivery, evidence, endorsement, existing acts and follow-up requirements unchanged. Explicit answer and deferral acts remain in 02.11.1.3.
- **Verification criteria and results** — 447 Python tests, 25 frontend tests and 389 memory isolation checks passed offline. [Focus tests](tests/mas/deliberation/test_question_focus.py) cover mixed audiences, retry limits and attempts to switch targets. [SQLite tests](tests/mas/persistence/test_question_focus_checkpoint.py) distinguish repeated local IDs across rounds and reject a user-only reference. All eight historical readings in `beliefs-02` and `acts-01` retained their original targets. Live selection and answer quality remain unverified.

### 2026-12-30 · 02.11.1.3 Question-aware dialogue act

- **Evidence** — After 02.11.1.2, a reader could select a peer question but had only the seven claim-oriented acts. The prompt, answer validator and correction all requested another question. In a local fixed-prefix regression, all six answers without follow-ups failed validation.
- **Previous plan and decision** — Keep one selected focus and one existing [act selection call](src/symposion/mas/deliberation/acts.py). For a question, let the model answer, ask the original speaker for clarification or defer with reasons. Only clarification requires a new question in this branch. Keep claim and inference responses unchanged. Require this contract on replay of explicit question targets. Unaddressed historical questions remain outside the eligible set.
- **Affected features** — 02.3.3 and 02.3.5 constrain acts and user clarification evidence. 02.7.2 and 02.7.5 validate the public act against its original target during recovery and evaluation. The blind rubric checks whether the response performs the chosen act. Tracking response links and resolution stays in 02.11.1.4–02.11.1.5.
- **Verification criteria and results** — 456 Python tests, 25 frontend tests and 389 memory isolation checks passed offline. [Act tests](tests/mas/deliberation/test_question_acts.py) cover invalid choices, clarification recipients and both repair formats. All six local fixed-prefix responses passed. A three-round CLI fixture exported and replayed an answer and a deferral with zero new questions, followed by two premise targets. Live choice and response quality remain unverified.

### 2026-12-30 · 02.11.1.4 Question response tracking

- **Evidence** — The [failed-round test](tests/mas/persistence/test_question_focus_checkpoint.py) produced a valid first reply and a private answer decision from the second speaker before generation failed. Counting either would report a reply that the peer never received. Two successive graphs can also use `q1` for different questions.
- **Previous plan and decision** — 02.11.1.3 recorded the selected act and target on a response. Add the [reverse lookup](src/symposion/mas/memory/questions.py) from a visible addressed question to all visible replies using the existing `ArgumentRef`. Derive links from committed messages on demand. Keep the act empty when disabled and preserve unaddressed historical questions in the existing issue view.
- **Affected features** — 02.7 supplies visibility and atomic snapshots. The [read-only API](docs/guides/api.md) accepts a speaker and committed round. The two-speaker schedule, SQLite schema, JSONL format and model requests stay unchanged. Question status and display remain in 02.11.1.5.
- **Verification criteria and results** — 463 Python tests, 25 frontend tests and 389 memory isolation checks passed offline. A [synthetic log](tests/mas/memory/test_question_threads.py) verified multiple readers and replies. [API checks](tests/web/test_questions.py) covered access, earlier rounds and invalid targets. SQLite rollback and resume preserved the same links. CLI replay excluded an incomplete round and left all 12 unaddressed questions in `acts-01` and `beliefs-02` untracked. No paid requests.

### 2026-12-30 · 02.11.1.5 Question state and validation

- **Evidence** — The Shared panel grouped questions by round and wording. In an offline debate, `1-epictetus/q1` and `1-epicurus/q1` had identical wording but received `defer` and `answer_question` respectively. A single label would hide that difference.
- **Previous plan and decision** — 02.11.1.4 linked replies to questions. Now [derive status](src/symposion/mas/memory/questions.py) per addressed question after filtering by reader and round. Any explicit answer takes precedence. Other replies, including those without an act, count as `responded`. Answering a follow-up leaves its parent unchanged. Preserve the original grouping without labels for unaddressed historical questions.
- **Affected features** — This completes 02.11.1. The [session API](docs/guides/api.md) returns the status and 02.UI.9.3 [Shared memory](docs/guides/user-guide.md#shared-memory) links each question and response to its author’s argument. Prompts, routing, storage formats and stopping rules stay unchanged. Earlier targets remain in 02.11.2, resolution in 02.11.3 and semantic quality checks in 02.11.5.
- **Verification criteria and results** — 466 Python tests, 27 frontend tests and 389 memory isolation checks passed offline. [Thread tests](tests/mas/memory/test_question_threads.py) covered reader visibility and answer precedence. SQLite rollback and resume, complete and truncated JSONL replay and [inspector links](frontend/tests/questions.test.mjs) passed. The production build succeeded. Desktop and 390 px browser checks covered round changes, source navigation and historical display. No paid requests.

### 2026-12-30 · 02.11.2.1 Target representation and eligibility

- **Evidence** — [Peer reading and publication](src/symposion/mas/runtime.py) take the last peer message. [Routing](src/symposion/mas/communication/messages.py) requires the preceding round. An older question can therefore remain visible in 02.11.1 without being selectable for a live response.
- **Previous plan and decision** — Split 02.11.2 into eligibility, model choice, runtime integration, persistence and inspection, then regression checks. First expose a read-only list of delivered structured arguments with a legal focus. Join question status by message and local ID. Resolve a private choice by exact message ID against the speaker’s inbox. The original publication supplies its author and graph.
- **Affected features** — 02.11.2.1 reuses 02.7 ownership and 02.11.1 question threads. The selector starts in 02.11.2.2. Live cross-round targeting and retaining the chosen argument outside the window belong to 02.11.2.3. Keep the [Context Budget Manager](TODO.md#deferred--context-budget-manager) separate because 02.7.4.3 limits optional memory characters while progress assessment still receives the entire public history.
- **Verification criteria and results** — 472 Python tests and 389 memory isolation checks passed offline. [Target tests](tests/mas/deliberation/test_targets.py) covered older messages, repeated local IDs, audience restrictions, different readers, reordered deliveries and invalid choices. [Checkpoint tests](tests/mas/persistence/test_question_focus_checkpoint.py) preserved the candidates across a failed round and restart. Inspection and resolution add no model calls. Live selection quality remains untested.

### 2026-12-30 · 02.11.2.2 LLM-based target selection

- **Evidence** — In the [selection fixture](tests/mas/deliberation/test_target_selection.py), an opening and a later response both contain `q1`. The response has its own message ID and a separate link to an earlier publication. A local reference or the reply link alone can point the reader to the wrong graph.
- **Previous plan and decision** — 02.11.2.1 established eligibility. The [selector](src/symposion/mas/deliberation/targets.py) offers only candidate message IDs. It labels existing links `reply_to` and supplies the speaker's latest public thesis and reply history. Question status informs the choice without excluding answered questions. A malformed or ineligible choice gets one correction using the same candidates. A second failure stops selection.
- **Affected features** — Opening and single-candidate cases use no model calls. A response without candidates fails explicitly. The selector meters the stage separately and keeps the reason out of metrics and peer reading. The live schedule still targets the preceding message until 02.11.2.3. Saving the choice belongs to 02.11.2.4.
- **Verification criteria and results** — 480 Python tests and 389 memory isolation checks passed offline. Tests selected either round, passed the older graph to `read_peer`, excluded hidden messages and verified correction costs and transport failures. DeepSeek, OpenAI and MiniMax request previews preserved the eligible IDs. No paid calls were made. Live selection quality remains open for 02.11.2.5.

### 2026-12-30 · 02.11.2.3 Target-aware runtime & memory

- **Evidence** — Reading, retrieval, correction and publication used the last delivered graph. A one-round window could omit the selected opening. The historical routing test also caught that allowing earlier targets unconditionally would change how saved debates are validated. The blind rubric assumed every focus belonged to the preceding round.
- **Previous plan and decision** — 02.11.2.2 tested the selector separately. New CLI and Web debates with dialogue acts now select from the same committed snapshot before peer reading. The [runtime](src/symposion/mas/runtime.py) binds the ID to [AgentContext](src/symposion/mas/communication/context.py) for the entire turn. A failed selection blocks the round. Window and Recall keep exactly one copy of the chosen graph, outside the optional memory allowance.
- **Affected features** — 02.11.1 threads, 02.7.4 retrieval and 02.7.5 frozen requests use the original message and local focus. 02.11.2.3 takes on the public link recovery portion of 02.11.2.4 because named sessions need to resume immediately. SQLite and JSONL pin the routing protocol. Earlier sessions, fixed replies and matched experiments keep their existing rules. Private selection records and Inspector links remain in 02.11.2.4. The [Context Budget Manager](TODO.md#deferred--context-budget-manager) remains separate.
- **Verification criteria and results** — [Offline runtime tests](tests/mas/test_target_runtime.py) answered round 1's deferred `q1` in round 3 while round 2's `q1` remained unanswered. Verified independent choices, one-round windows, failed selection rollback, answer correction, SQLite recovery, progress replay and a round 4 blind request targeting `peer1.q1`. All 491 Python tests, 389 isolation checks, 27 frontend tests and the frontend build passed. No paid calls were made. Live quality and cost comparisons remain in 02.11.2.5.

### 2026-12-30 · 02.11.2.4 Persistence & Inspector

- **Evidence** — The 02.11.2.3 public link preserved the chosen graph and local focus. SQLite could replay a round 3 response to round 1's `q1`, but discarded the reason for choosing that message over round 2's `q1`.
- **Previous plan and decision** — Keep public link recovery in 02.11.2.3. [Private turns](src/symposion/mas/persistence/serialization.py) with a selection use a v2 envelope in the existing round transaction. V1 turns remain readable without a fabricated reason. Restore checks eligibility in the original inbox and matches the choice to the reading, focus and publication.
- **Affected features** — 02.7.2 checkpoints and 02.UI.5 Agent Inspector now support 02.11.2.4. **Responding to** follows the public message and local reference. Only confirmed, owner-scoped diagnostics expose the selected turn's reason. It stays outside JSONL, metrics, events and memory records.
- **Verification criteria and results** — [Persistence tests](tests/mas/persistence/test_question_focus_checkpoint.py) covered failed rounds, call-free resume, legacy turns and conflicting records. [Inspector tests](tests/web/test_inspector.py) checked access and rejection of a substituted target. Desktop and mobile browser checks followed a round 3 reply to the round 1 question and verified that changing speaker or round hides the reason. All 495 Python tests, 29 frontend tests, 389 memory isolation checks and the frontend build passed offline. Live relevance and cost comparisons remain in 02.11.2.5.

### 2026-12-30 · 02.11.2.5 Validation & regression

- **Evidence** — Sorting the inbox made shuffled deliveries identical to the selector. Comparing historical requests also exposed a compatibility issue. All 12 requests matched the original ablation, yet `question_peer_id: null` changed its manifest fingerprint.
- **Previous plan and decision** — Keep the delivery-order check and independently reverse candidate presentation in the prompt and tool schema. Compare both with previous-round routing on the same [eight labelled probes](src/symposion/data/target_selection_pilot.json). Omit the absent address in older prefixes. Accept the intermediate null encoding on resume only after reconstructing and verifying its exact fingerprint.
- **Affected features** — 02.11.2.5 closes Explicit Target Selection for the current pair. The [third-round regression](tests/mas/test_debate_config.py) joins 02.11.1 question status, 02.7.2 checkpoints and 02.7.5.3 frozen inputs. The [live pilot](docs/research/evaluation.md#message-selection-pilot) found two consistent misses and one disagreement between orders. Carry T04, T05 and T08 into 02.11.5. Keep the selector policy unchanged pending repeated comparisons. Next is 02.11.3.
- **Verification criteria and results** — A simulated database failure rolled back round 3. Resume committed one answer per speaker to the opening question and preserved the later question. SQLite replay reproduced identical JSONL. Rebuilding `beliefs-02` and `acts-01` reproduced the historical manifest byte for byte and reused 12 saved trials on a copy without calls. All 501 Python tests, 29 frontend tests, 389 isolation checks and the frontend build passed. DeepSeek Flash matched 6/8 in chronological order and 5/8 reversed against 4/8 for the previous-round rule. All 16 choices were valid, using 13,690 input and 1,282 output tokens with zero corrections. Answer quality remains unmeasured by this pilot.

### 2026-12-30 · 02.11.3 Discussion state

- **Evidence** — In a [scripted three-round debate](tests/mas/test_discussion_runtime.py), both opening questions were answered in round 2. In round 3 one questioner accepted an answer and the other challenged a premise. Response coverage alone gave both questions the same label.
- **Previous plan and decision** — Preserve the coverage field from 02.11.1.5 and explicit references from 02.11.2. Split 02.11.3 into reader-specific public state, explicit acceptance and inspection. [Rebuild the state](src/symposion/mas/memory/discussion.py) from committed publications. Track clarification children independently and group outstanding objections by linked references. Let only the questioner choose `accept_answer` in the existing act selection step. A later objection can revoke that acceptance.
- **Affected features** — 02.11.3.1–3 feed the target and dialogue act selectors and expose [source links in Shared memory](docs/guides/user-guide.md#shared-memory). Window and Recall retain the original question for acceptance. The checkpoint format and 02.3.5 stopping policy stay unchanged. 02.11.5 will assess whether the model accepts sufficient answers and whether linked objections concern the same issue.
- **Verification criteria and results** — [Projection tests](tests/mas/memory/test_discussion.py) checked visibility, invalid acceptance, clarification, withdrawals and challenges across rounds. Offline regression covered rollback, SQLite resume, transcript replay and frozen evaluation inputs. In the browser, both questions showed **Answered · Open** through round 2 and diverged to **Resolved** and **Disputed** through round 3. Review and objection links opened the corresponding arguments. All 509 Python tests, 31 frontend tests, 389 memory isolation checks and the frontend build passed. No live model calls were made.

### 2026-12-30 · 02.11.4 Act-aware response generation

- **Evidence** — A speaker asking what “pain” meant had to search, read and cite a passage before asking. A short clarification also breaks the assumption in 02.7.5.3 that the immediately preceding contribution always supplies citations.
- **Previous plan and decision** — Split 02.11.4 into evidence policy, response generation and replay checks. The [policy](docs/architecture/multi-agent.md#which-replies-need-a-new-reading) lets clarification, requests for evidence, deferral and acceptance use only the exchange. A public belief change always requires a cited argument. The runtime binds the selected reference and turns the short fields into a small graph. New launches save this policy. Older sessions keep their original rules.
- **Affected features** — 02.11.4.1–3 preserve question links, target selection and discussion state from 02.11.1–3. The [frozen evaluation](docs/research/evaluation.md#fixed-debate-prefix-and-memory-ablation) uses no passages for short replies and the speaker's latest cited contribution for substantive responses. The 02.7.5.4 judge skips groundedness for short replies. Carry semantic checks and live cost comparisons into 02.11.5.
- **Verification criteria and results** — [Generation tests](tests/mas/communication/test_act_responses.py) cover routing, correction and rejection of unsupported IDs. [Mixed rounds](tests/mas/test_discussion_runtime.py) survived SQLite resume and all six frozen variants across Full, Window and Recall. Rebuilding 12 older requests reproduced the original manifest. The browser showed opening citations and expandable peer points. With four scripted clarifications, the same three-round fixture used 24 mock calls versus 32 under the old rules. All 517 Python tests, 31 frontend tests, 389 memory isolation checks and the frontend build passed. Live costs and semantic effects remain unmeasured.

### 2027-01-01 · 02.11.5 Dialogue quality regression

- **Evidence** — The [selection pilot](docs/research/evaluation.md#message-selection-pilot) stopped at the message ID. T04 and T05 missed in both orders and T08 changed with order. The 02.11.4 fixture measured calls for scripted clarifications. Neither result establishes relevance or discussion progress. Earlier pilot openings lack question addressees.
- **Previous plan and decision** — Expand the single regression item into 02.11.5.1–5. Plan two independent opening pairs per topic for Epictetus and Epicurus, three rounds, Full History, belief revision enabled and dynamic termination disabled. Share each opening pair across A/B/C for 18 planned debates. Use DeepSeek Flash for generation and a separate deepseek-v4-pro judge in later live steps. Keep the experiment controls internal. Hold question tracking and discussion state constant.
- **Affected features** — 02.11.1–4 supply the question threads, eligible messages, discussion state and response policy. Move the T04/T05/T08 follow-up to 02.11.5.1 and .3. Vary recency, prior response status and presentation separately. Compare selected, previous and reference targets through generation. Compare short and cited replies with the same target, reading, act and proposed revision. Earlier studies retain their original inputs.
- **Verification criteria** — Rebuild the offline dataset deterministically, validate public histories and local references, withhold labels and reject invalid controls. Score only eligible opportunities and report pending or failed trials. Review semantic gains and token costs separately on matched cases. Live generation, grading and analysis remain pending.
- **02.11.5.1 verification** — The [builder](src/symposion/evaluation/dialogue/dataset.py) restored all 20 public histories from `runs/dialogue-dataset-01`. The [regressions](tests/evaluation/test_dialogue_dataset.py) check identical rebuilds, altered artifacts, question eligibility, disputed answers and the original selector context in both orders. Concrete excerpts replace the old placeholder premises for peer reading. The status pair changes the prior act and link together. Recency uses a separate pair with two unanswered questions. The 24 presentations and 18 debates remain pending.
- **02.11.5.3 constraint** — The runtime also gates discussion context on explicit targeting. Keep it enabled for A and force the previous eligible message at selection time. This isolates the target choice from the availability of question progress.

### 2027-01-01 · 02.11.5.2 Deterministic dialogue metrics

- **Evidence** — S06 and S07 both link an answer before the asker can review it. S08 disputes an answer after acceptance. In `runs/resumed-01.jsonl`, one author failed in round 3 and the earlier questions predate addressee tracking.
- **Previous plan and decision** — Refine the response denominator with a separate opportunity for review. Use complete public rounds for both. Exclude user and unaddressed questions from peer rates. Count attempts and metered costs even when the round cannot commit. Keep repeated wording separate from repeated references.
- **Affected features** — 02.11.5.2 reads the 02.11.5.1 dataset and saved decentralized exchanges through 02.11.1 and 02.11.3 public threads. Use these measures in 02.11.5.3 and .5 alongside failures. Leave semantic relevance, sufficiency and novelty to .4.
- **Verification criteria and results** — [Regression tests](tests/evaluation/test_dialogue_metrics.py) cover local IDs, clarifications, acceptance, reopened disputes, failed rounds, delivery and inclusive usage. All 534 tests passed. The offline pilot measured 4 answers in 7 eligible fixed questions and 8 answers in 18 control questions. These are synthetic prefixes. The archived failure retained all six speaker attempts and 52 recorded model calls across two committed rounds and one failed round. Its peer rates are undefined. No new model requests were made.

### 2027-01-01 · 02.11.5.3 Matched opening and controlled ablation

- **Evidence** — The old two-round control also fixed response evidence. The new experiment needs three rounds with fresh search. The first D03-1 and D03-2 opening pairs failed structured validation after correction, blocking all six scheduled debates on social approval.
- **Previous plan and decision** — Keep six opening slots. Allow up to two additional whole-pair attempts per failed slot in this pilot, with separate records for every attempt. Use the first pair to commit successfully. Never replace a pair based on a later failure or outcome. Preserve the original two-round evidence policy for earlier experiments.
- **Affected features** — 02.11.5.3 holds target eligibility and discussion context constant. A forces the latest message. B and C select it. Only C enables act-aware generation. Follow up the 02.11.2.5 probes with two orders per history and generate one response per distinct selected, previous or reference target. Test the 02.11.4 response policy separately on frozen decisions.
- **Verification criteria** — Match public arguments and initial beliefs across A/B/C. Check normal retrieval, zero replay calls, full accounting for failed attempts, resume integrity and isolated controls. Count failures before comparing quality in 02.11.5.4–5.
- **Verification results** — The [runner](src/symposion/evaluation/dialogue/ablation.py) recorded eight opening attempts, 18 trials and both control sets. An offline check rebuilt the report from 86 unchanged records, including the control plan. The totals agree with the individual meters at 624 calls and 2,363,360 tokens. [Tests](tests/evaluation/test_dialogue_ablation.py) cover matching, replay, blocked groups, retry limits, tampering and frozen decisions.
- **Pilot finding and follow-up** — Fourteen debates failed before round three and two more failed in round three. The [pilot](docs/research/evaluation.md#deepseek-flash-pilot) has no matched full-debate comparison. All 13 C decisions needed citations. For 02.11.5.4, grade eligible replies and complete discussions separately and exclude unpublished attempts. For 02.11.5.5, report missing pairs and actual policy use before estimating effects. Track structured-answer reliability separately before repeating the main experiment. Preserve this batch as the baseline.

### 2027-01-01 · 02.11.5.3A Structured response reliability

- **Evidence** — Only 2 of the 18 debates in `runs/dialogue-ablation-01` completed. Of 44 post-opening speaker turns, 39 reached answer validation. Seven passed immediately, 16 recovered and 16 failed after correction. Five more failed before an answer. The first-pass counts with and without a proposed public revision were 2/31 and 5/8. This association warrants investigation, but the cases differ in other ways.
- **Previous plan and decision** — The next step was 02.11.5.4. Move the deferred structured response reliability item into 02.11.5.3A.1–7 first. Diagnose the existing records before changing generation. Gradually move deterministic assembly into the runtime and keep philosophical judgments with the speaker. Preserve public graphs, historical transcripts, memory and UI contracts.
- **Affected features** — Reuse the 02.11.5.2 audit and 02.11.5.3 matched trials. Cover 02.11.1 question addressing, 02.11.2 target selection, 02.3.4 belief revision and 02.11.4 response modes. Keep 02.11.5.4 semantic grading and 02.11.5.5 cost and quality analysis separate.
- **Verification criteria** — Reconcile attempts, pre-answer failures, corrected results and published turns offline. Test invalid citations and unconfirmed commitments alongside valid examples. Proposed 3A.7 targets are at least 85% first-pass and 95% cumulative validity among turns reaching an answer, and 80% completion among attempted debates. Require zero accepted invalid citations or unauthorized belief changes in regression cases. Report missing and blocked cases separately. Keep the baseline unchanged and measure semantic quality later.
- **3A.1 verification** — The [offline command](docs/guides/cli-reference.md#dialogue-reliability) produced `runs/dialogue-reliability-01` from the original records. The 44 response rows matched the saved transcripts. Of 23 valid replies, 12 committed and 11 were withheld. All 16 failed corrections ended in a different error category. Future stage metrics also record retrieval rejection codes. The [synthetic cases](tests/fixtures/response_failures.py) exercise parser, graph, evidence, commitment, peer reading and retrieval failures. All 545 tests passed. This step made no model calls or changes to generation and validation rules.

### 2027-01-01 · 02.11.5.3A.2 Runtime-owned field binding

- **Evidence** — Among 39 responses reaching validation in the [pilot](docs/research/evaluation.md#structured-response-reliability), nine first failed the revision wording check and three failed the focus check. The peer reading and public revision proposal already existed at generation time.
- **Previous plan and decision** — Cited replies repeated a selected ID and copied a sentence. Only correction supported a revision reference. Now the [answer tool](src/symposion/agent/tools/structured_answer.py) binds a direct reading's focus and resolves `$revision` on both attempts. The speaker chooses the claim, evidence, inference and endorsements. An identical legacy ID or exact statement is accepted. Conflicts fail validation.
- **Affected features** — 02.11.2 supplies the message and focus, 02.3.4 supplies the public proposal and 02.11.4 retains the distinction between short and cited replies. Public graphs and memory records keep their existing format. New 02.11.5.3 runs record the response contract to prevent mixing generations on resume.
- **Verification criteria** — Preserve multi-step reasoning and explicit endorsements. Reject stale triggers, unsupported or ambiguous revision references and unverified passage IDs. Verify round commit and restoration, frozen memory requests and the original diagnostic summary.
- **Verification results** — All 552 offline tests passed, including [binding](tests/mas/communication/test_response_binding.py) and [SQLite restoration](tests/mas/persistence/test_question_focus_checkpoint.py). The 12 frozen memory requests reproduced the original serialized manifest. The pilot audit matched `runs/dialogue-reliability-01/summary.json`. No live requests were made. Changes in first-pass validity and completion remain unmeasured until 02.11.5.3A.7.

### 2027-01-01 · 02.11.5.3A.3 Argument draft and builder

- **Evidence** — In the [pilot](docs/research/evaluation.md#structured-response-reliability), nine of 39 responses reaching validation first failed on graph fields and four on graph structure. The old correction could express only one joint inference. The saved errors cannot establish how many drafts would have succeeded under a different format.
- **Previous plan and decision** — Speakers previously supplied node IDs and both endpoints of each inference. For new structured openings and cited peer replies, each [draft](docs/architecture/multi-agent.md#how-does-a-draft-become-an-argument-graph) lists grounds before conclusions. The [builder](src/symposion/agent/tools/argument_draft.py) resolves one-based positions and assigns role-specific IDs. A single correction accepts the same multi-step format. The speaker still supplies all claims, dependencies, warrants, citations and endorsements.
- **Affected features** — Preserve 02.11.5.3A.2 focus and revision binding, 02.11.4 short replies and existing published graphs. The 02.11.5.3 main experiment and controls now use `argument_draft_v1`. Older runs remain auditable and cannot be extended under this contract. Keep question and endorsement changes in 02.11.5.3A.4 and targeted repair in 02.11.5.3A.5.
- **Verification criteria** — Preserve intermediate claims, joint premises and independent reasons. Reject supplied IDs, self or forward references, missing support, disconnected claims, ineligible endorsements and unread citations. Verify that a peer can select a generated intermediate claim and that its belief link survives SQLite resume.
- **Verification results** — All 560 Python tests and 31 frontend tests passed offline. [Builder tests](tests/agent/test_argument_draft.py) and [round restoration](tests/mas/persistence/test_question_focus_checkpoint.py) cover these paths. The original 12 memory requests reproduced the frozen manifest and the dialogue reliability summary matched the original pilot. No live model calls were made. Completion and semantic quality remain open measurements.

### 2027-01-01 · 02.11.5.3A.4 Question and endorsement schema

- **Evidence** — In the [pilot](docs/research/evaluation.md#structured-response-reliability), five replies failed the final addressee check. Two openings and two replies failed the final endorsement check. The pilot predates the ordered draft. These counts identify failure categories and cannot establish how often the new format will prevent them.
- **Previous plan and decision** — The first draft mixed claims with questions, required empty audience fields on claims and used a separate list of endorsement positions. The [current format](docs/architecture/multi-agent.md#how-does-a-draft-become-an-argument-graph) keeps questions and addressees together outside the reasoning sequence. Speakers mark each claim with an explicit boolean. The runtime rejects endorsements of textual reports and derives public references only from the accepted submission.
- **Affected features** — Preserve the 02.11.1 question audiences, 02.7.3.4 agreement rules, 02.11.5.3A.2 revision binding and 02.11.5.3A.3 public graph. Short replies in 02.11.4 group each permitted question with its addressee and keep the response-only endorsement. Both 02.11.5.3 suites use `argument_draft_v2` and reject continuation of earlier experiments. Targeted correction remains in 02.11.5.3A.5.
- **Verification criteria** — Adding questions must preserve claim positions and endorsement IDs. Reject claim addresses, invalid respondents, non-boolean decisions, textual endorsements and question endorsements. Confirm one-sided acceptance creates no agreement and check that a corrected draft, published message and restored belief refer to the right claim.
- **Verification results** — All 565 Python tests, 31 frontend tests and 389 memory isolation checks passed offline. [Builder](tests/agent/test_argument_draft.py), [short replies](tests/mas/communication/test_act_responses.py), [binding](tests/mas/communication/test_response_binding.py) and [shared memory](tests/mas/memory/test_shared_memory.py) cover these cases. All 12 frozen memory requests reproduced their original manifest and the pilot diagnostic summary was unchanged. No live model calls were made. Reliability measurement remains in 02.11.5.3A.7.

### 2027-01-01 · 02.11.5.3A.5 Targeted recovery

- **Evidence** — All 16 [pilot replies](docs/research/evaluation.md#structured-response-reliability) that failed after correction ended in a different error category. Without the rejected submissions, we cannot distinguish errors introduced by rewriting from failures hidden by the first check.
- **Previous plan and decision** — Each retry previously asked for the entire answer. Keep one attempt at correction. [Local validators](src/symposion/agent/tools/argument_draft.py) identify a support list, endorsement, claim, question list or draft. The [retry tool](src/symposion/agent/tools/answer_repair.py) restricts the writable fields. The runtime merges the response and validates it from the start. An unparseable answer, conflicting target or ambiguous scope can use the same retry for full resubmission.
- **Affected features** — 02.11.4 short replies use the same limit and retain their selected act. Preserve 02.11.5.3A.2–4 binding, graph, question and endorsement rules. 02.11.5.3A.1 reports correction scope alongside the first and final errors. Both 02.11.5.3 suites use `argument_draft_v3`. Older experiments remain auditable. Retrieval replanning stays in 02.11.5.3A.6.
- **Verification criteria** — Reject additional fields, conflicting calls and unread citations. Verify preserved decisions, a second error in an untouched field, withheld rounds, saved belief sources and call-free restoration. Check that old audits and frozen requests still match.
- **Verification results** — All 574 Python tests, 31 frontend tests and 389 memory isolation checks passed offline. [Response tests](tests/mas/communication/test_response_binding.py), [failure diagnostics](tests/evaluation/test_dialogue_reliability.py) and [checkpoint tests](tests/mas/persistence/test_question_focus_checkpoint.py) cover these boundaries. All 12 frozen memory requests matched the original manifest and the pilot summary was unchanged. No paid calls were made. The extra input from showing the rejected submission and any change in success rate remain to be measured in 02.11.5.3A.7.

### 2027-01-01 · 02.11.5.3A.6 Retrieval recovery

- **Evidence** — Four of the 44 [pilot responses](docs/research/evaluation.md#structured-response-reliability) stopped after two rejected retrievals. Two ended in `repeated_search` and two in `repeated_read`. Each had executed one read. The records cannot establish whether that reading supported the intended reply.
- **Previous plan and decision** — A second rejected retrieval ended the attempt. Keep the single replan. When the next rejection is a repeat and a corpus answer is available, [direct draft turns](docs/architecture/multi-agent.md#what-happens-when-retrieval-stalls) can use their reserved answer step with current readings only. The speaker may decline for insufficient evidence. A published response still requires full validation and a successful round. The speaker judges relevance.
- **Affected features** — 02.11.5.3A.1 distinguishes retrieval triggers, calls, valid answers, declines and commits. 02.11.5.3A.5 allows one separate correction to a submitted answer. Both 02.11.5.3 suites use `argument_draft_v4`. Older contracts remain auditable offline. 02.11.5.3A.7 will measure live effects in a separate run.
- **Verification criteria** — Reject search-only evidence, unread citations, invalid queries and further retrieval. Keep rejected batches atomic, respect the last action slot and token cap, preserve the selected focus and revision, and restore a committed round without another call. A decline must withhold both replies and belief changes.
- **Verification results** — All 588 Python tests, 31 frontend tests and 389 memory isolation checks passed offline. [Runtime cases](tests/mas/communication/test_retrieval_recovery.py), [diagnostics](tests/evaluation/test_dialogue_reliability.py) and [SQLite resume](tests/mas/persistence/test_question_focus_checkpoint.py) verified these boundaries. The blocked request cost zero calls. The scripted closing decision used one call, or two with correction. All 12 frozen memory requests matched the original manifest and the archived pilot summary was unchanged. No paid calls were made.

### 2027-01-02 · 02.11.5.3A.7 Reliability regression

- **Evidence** — The [matched Flash run](docs/research/evaluation.md#matched-reliability-regression) reused all six opening pairs and initial beliefs. Valid replies fell from 18 to 5 across the same 36 round-two speaker slots. Endorsements accounted for 26 of 31 final failures. A [synthetic example](tests/mas/communication/test_response_binding.py) reproduces a second invalid flag surviving a single-claim repair. Rejected live drafts were unavailable, so the frequency of this mechanism is unknown.
- **Previous plan and decision** — Blind grading was next after the reliability check. Draft v4 published no replies after the openings. Keep 02.11.5.4 pending and propose 02.11.5.3A.8 to address endorsement eligibility and correction first. Preserve both archives. No failed debate was resampled or graded.
- **Affected features** — 02.11.5.3 now supports verified opening reuse. 02.11.5.3A.7 adds [offline comparisons](docs/guides/cli-reference.md#matched-reliability-regression) for the combined changes in 02.11.5.3A.2–6. The proposed 02.11.5.3A.8 revisits 02.11.5.3A.4–5. Speaker acceptance must remain explicit and the runtime must reject conflicting commitments.
- **Verification criteria** — Compare the same model, corpora, settings and opening records. Require at least 85% first-pass validity and 95% cumulative validity among replies reaching validation, and 80% completion among attempted debates. Separate missing, blocked and withheld results. Check invalid citations, unconfirmed belief changes, resume and replay offline. Exclude opening costs and report common rounds separately.
- **Verification results** — First-pass validity fell from 7/39 to 2/36, cumulative validity from 23/39 to 5/36 and completion from 2/18 to 0/18. All 18 trials were attempted. Round two used 3.7% more tokens. The retest used 331 calls and 1,447,204 tokens across all attempts. All 594 Python tests, 31 frontend tests and 389 memory isolation checks passed. [Regression cases](tests/evaluation/test_dialogue_regression.py) rejected invalid records and verified resume without new calls. All 12 frozen memory requests and the pilot audit matched their saved results.

### 2027-01-02 · 02.11.5.3A.8 Endorsement eligibility and repair

- **Evidence** — In 02.11.5.3A.7, 26 replies ended with an ineligible endorsement. The v4 schema required a decision even for a source report. One correction could address only one position.
- **Previous plan and decision** — Adopt [two claim forms](docs/architecture/multi-agent.md#how-does-a-draft-become-an-argument-graph) in `argument_draft_v5`. Textual reports carry citations. Interpretations and applications require explicit acceptance or refusal. The runtime rejects conflicting endorsements and [reopens only invalid decisions](docs/architecture/multi-agent.md#how-does-a-speaker-correct-an-answer) together within the original one-retry budget. It revalidates the entire submission before publication.
- **Affected features** — This replaces the universal flag in 02.11.5.3A.4 and extends 02.11.5.3A.5 to batch repairs. 02.11.5.3A.1 reports single and batch scopes separately. Public graphs, 02.11.4 short replies, 02.7.3.4 shared agreement and 02.11.5.3A.7 targets remain unchanged. Retain v4 for offline comparison.
- **Verification criteria** — Reject incomplete patches, unrelated edits, non-boolean values, duplicate commitments and endorsements of source reports. Preserve eligible decisions, citations, peer focus and belief links on repair and SQLite resume. Reuse the original six opening pairs for all 18 trials. Compare round two separately and retain failures.
- **Verification results** — All 599 Python tests, 31 frontend tests and 389 isolation checks passed. The 12 frozen memory requests and prior audit summaries matched. In the [Flash retest](docs/research/evaluation.md#endorsement-eligibility-and-repair), final endorsement errors fell from 26 to 5 across 36 second-round replies. Three debates reached round three and none finished. First-pass validity was 2/41 and cumulative validity was 20/41. The 374 calls used 1,752,313 tokens. No trial was resampled or graded.
- **Follow-up** — In 29 batch corrections the first reported violation concerned a missing or non-boolean decision. Nine then failed a graph check. Propose 02.11.5.3A.9 to distinguish these cases with bounded diagnostics and test a simpler submission format on fixed examples. Keep 02.11.5.4 pending because the trials produced no complete discussions.

### 2027-01-02 · 02.11.5.3A.9 First-pass draft reliability

- **Evidence** — The v5 debate retest reported 29 batch corrections and nine subsequent graph failures. Its logs cannot tell whether the original flags were absent or mistyped, or whether two faults were already present together. In the [fixed Flash comparison](docs/research/evaluation.md#first-pass-draft-reliability), two v5 submissions omitted nine decisions in total. No malformed boolean was observed on those submissions.
- **Previous plan and decision** — Before another matched run, test whether a single required stance can replace the conditional endorsement field. Both formats passed 5/9 on first submission. After at most one retry v5 passed 8/9 and the single stance passed 6/9. Keep v5 for regular debates. Restrict the new format to [fixed comparisons](docs/guides/cli-reference.md#fixed-draft-comparison).
- **Affected features** — 02.11.5.3A.1 now counts affected drafts and claims separately. The 02.11.5.3A.3 builder checks disconnected reasoning independently of decision errors on rejected drafts. Preserve the public graph, 02.11.5.3A.4–5 validation and correction boundaries, 02.11.5.3A.8 eligibility rules and 02.7.3.4 agreement semantics. Keep 02.11.5.4 pending.
- **Verification criteria** — Compare all nine tasks across eight synthetic scenarios with the same history, target, act, retained belief, evidence and question constraints. Allow at most two calls per submission. Keep failures in the denominator and retain only counts, bounded error labels, fingerprints and usage. Check explicit decisions, disconnected reasoning, invalid citations, real revision bindings, conflicting calls and resume with [offline tests](tests/evaluation/test_dialogue_drafts.py).
- **Verification results** — All nine context pairs matched in `runs/dialogue-drafts-01`. The 18 submissions used 26 calls, 101,983 tokens and zero request errors. There was no full debate or judge run. All 610 Python tests, 31 frontend tests and 389 isolation checks passed. All three saved reliability summaries and the 12 frozen memory requests reproduced. The simultaneous decision and connectivity failure was reproduced only in a synthetic regression case.
- **Proposed follow-up** — Under v5 the full retest passed 2/30 first submissions with a public revision and 0/11 without one. The fixed comparison passed 5/9 with retained beliefs on one English topic. Differences in inputs and procedure prevent attributing this gap to revision alone. For 02.11.5.3A.10, freeze representative tasks across all three topics and compare the same v5 instructions with and without a compact worked example. Record how passages were selected when historical read IDs are unavailable. Evaluate joint repair separately. The 02.11.5.3A.7 debate thresholds remain unverified for any new intervention.

### 2027-01-02 · 02.11.5.3A.11 Single-correction scope

- **Evidence** — [Nine of 29 decision batches](docs/research/evaluation.md#single-correction-scope) in the v5 retest (`runs/dialogue-ablation-03`) ended in a graph error. Six had disconnected claims, including five in round two with a valid peer reply. One lacked a unique thesis and two lacked an inference. A flag patch leaves every role and support edge unchanged. The archived outcomes do not tell us what the speaker would have written with a broader repair.
- **Previous plan and decision** — Defer the prompt example proposed in 02.11.5.3A.10. Move its joint repair check into P0. Retain the v5 first submission, explicit target, peer reading, dialogue act and strict graph. If the known faults cannot be fixed by a decision-only patch, let the speaker correct the claim draft in the same single retry. Keep questions and runtime bindings outside that patch.
- **Affected features** — P0 updates 02.11.5.3A.5 and A.8 using A.9 diagnostics. P1 (A.12) will compare graph requirements by act while preserving addressable targets. P2 (A.13) will reuse A.10 scenarios and 02.11.5.4 to check whether replies engage the other speaker. P3 (A.14) is a conditional extraction experiment. No additional model is required for P0.
- **Verification criteria** — Exercise both a successful correction and an invalid second submission. Verify unchanged narrow repairs, one retry, complete revalidation, no partial publication or belief updates, bounded diagnostics and replay of earlier records. Measure live recovery separately from what the fixtures establish.
- **Implementation and verification** — Before a decision-only patch, the builder checks the claim graph with the existing validator. A support failure accompanied by known decision errors also reopens the draft. Both evaluation runners record `joint_draft_v1` separately from the submission format and reject a mismatched resume. All 615 Python tests, 31 frontend tests and 389 memory-isolation checks passed. All three saved reliability reports and 12 frozen memory requests reproduced unchanged. No live run or judge was used. Compare actual recovery and cost under a fixed policy in P1.

### 2027-01-02 · 02.11.5.3A.12 Relaxed argument graph

- **Evidence** — A short clarification acquired a thesis and inference even when the speaker only asked a question. A cited background detail had to support the thesis. An undecided interpretation required a boolean. The [50-pair Flash comparison](docs/research/evaluation.md#relaxed-argument-graph) found 13 strict and 11 relaxed first passes. After correction the counts reached 30 and 16. Among 30 tasks requiring a public revision, strict passed 19 and relaxed passed four.
- **Previous plan and decision** — P0 widened a single repair when the graph and decisions both failed. P1 held that policy fixed and tested three [representation changes](docs/architecture/multi-agent.md#which-graph-requirements-can-a-reply-omit) together. Retain strict v5 for debates and keep the alternative inside [dialogue-graphs](docs/guides/cli-reference.md#fixed-graph-comparison). Only one of eight strict endorsement failures that required a full draft repair recovered. This observation cannot establish what the earlier repair policy would have done.
- **Affected features** — A.12 keeps 02.11.2 target selection, peer reading, 02.11.4 act eligibility, 02.7.3.4 explicit agreement and A.11 repair limits. The regular transcript schema stays at v1. Omit the inactive experiment flag from 02.7.5.3 snapshots to preserve earlier fingerprints. A.13 and 02.11.5.4 will assess semantic engagement on public material with separate coverage reporting. A.10's prompt example stays deferred and A.14's extraction experiment stays conditional.
- **Verification criteria** — Match each pair's visible context, speaker decisions, evidence and question constraints before generation. Preserve one eligible focus, independent support for the cited argument and explicit revision decisions. Keep observations addressable and prevent unknown decisions from creating shared agreements. Allow one retry per generation, count rejected attempts and verify replay without resampling.
- **Verification results** — `runs/dialogue-graphs-01` contains 100 attempts on nine synthetic and 41 reconstructed tasks. One earlier failure lacked a complete decision. The 176 requests used 1,107,925 tokens. All 100 records reproduced offline with no new calls. Eleven pairs had two valid answers. Eight relaxed final failures remain unclassified. No semantic grading, extraction or full debate ran. All 626 Python tests, 31 frontend tests and 389 isolation checks passed. Three prior reliability reports and 12 frozen memory requests matched.

### 2027-01-02 · 02.11.5.3A.12A Belief revision decoupling experiment

- **Evidence** — In [P1](docs/research/evaluation.md#relaxed-argument-graph), strict v5 passed 19/30 tasks with a public change and the relaxed format passed 4/30. Only three strict failures and one relaxed failure ended with a recorded revision binding error. The combined changes in P1 leave the cause uncertain.
- **Previous plan and decision** — The previous sequence went directly from P1 to P2. Insert P1.5 to vary only the publication of the same proposed revision. Compare a speaker-selected claim with a runtime-attached public statement alongside a strict cited argument. Preserve the original proposal, its triggering peer focus and the requirement to justify the change. Keep private reasoning out of the public statement.
- **Affected features** — Investigate A.2 binding and 02.3.4 belief revision with A.11 repair and A.12 fixed controls. Keep regular debate publication, atomic round commits, storage and agreement rules unchanged. P2 (A.13) retains semantic evaluation and P3 (A.14) remains conditional.
- **Verification criteria** — Reconstruct the 28 clarifications and two narrowings from earlier committed rounds. Verify both successful and failed controls against the P1 records. Freeze the speaker, reading, act, proposal, evidence and one-retry cap. Check public wording, authorship, trigger, citation eligibility, stale state, rejection and replay. Report first-pass and final acceptance, paired failures, correction use and token cost. Check actual argumentative support separately in P2.
- **Verification results** — [The 30-pair comparison](docs/research/evaluation.md#belief-revision-decoupling) reused the strict controls and added 53 Flash calls (346,142 tokens). First-pass acceptance went from 4 to 7 and final acceptance from 19 to 17. One of three prior binding failures passed and two failed endorsement checks. All 17 accepted statements matched their proposals. All 13 rejected replies withheld the statement. Offline replay reproduced the records without calls. All 634 Python tests, 31 frontend tests and 389 isolation checks passed. Three reliability reports and 12 frozen memory requests matched.
- **Decision after verification** — Keep separate publication confined to [evaluation](docs/guides/cli-reference.md#fixed-revision-comparison). It did not improve final acceptance in this sample. A.13 will assess actual support and engagement on 13 jointly valid pairs and account for the other 17. The experiment used no judge or extractor.
