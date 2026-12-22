# Symposion 项目计划

让不同哲学家依据各自原著提出论证、互相质疑，并引导用户继续思考。用同一组问题、角色和模型比较不同协作结构，观察论证质量和成本如何变化。

**当前主线**进入 02.1.4。Epictetus 与 Epicurus 已完成独立开场的 DeepSeek 试跑。勾选表示该条交付已完成。父项下仍有未完成的子项时保持未勾选。原有工程细节参见 [TODO.md](TODO.md)，教学材料参见 [docs/README.md](docs/README.md)。

## 主线

### 00 · 项目与实验设计

- [x] [00 · MAS 架构与实验问题](docs/00-mas.md) — 协作方式容易和模型、工具差异混在一起。学习单 Agent、独立、集中式、去中心化和混合结构，建立可控比较的思路。

### 01 · Single Agent

- [x] [01.1 · Action Loop](docs/01-agent-loop.md) — 一次生成无法根据工具结果调整。用脚本串起 State、Policy、Action 和 Observation，由 Runtime 控制执行与终止。
- [x] [01.2 · LLM Policy](docs/02-llm-policy.md) — 脚本只能走预设路径。让模型根据 State 选择动作，解析并校验调用后交给 Runtime。
- [x] **01.3 · 原著检索与评估** — 哲学观点需要可追溯的文本依据。
  - [x] [01.3.1 · Corpus 与 Passage](docs/03-knowledge-retrieval.md) — 引用需要可定位的来源。为原著片段保存稳定 ID、章节和出处。
  - [x] [01.3.2 · Search、Read 与 BM25](docs/03-knowledge-retrieval.md) — 模型需要先定位候选段落，再读取正文。用 BM25 排序，用 ID 精确读取。分词、评分和局限见 [BM25 专题](docs/BM25.md)。
  - [x] [01.3.3 · Agentic Retrieval](docs/04-agentic-retrieval.md) — 一次搜索可能不足。让模型按观察改写查询并选择段落，只允许引用本轮实际读过的 ID。
  - [x] [01.3.4 · 原著导入](docs/05-ingestion.md) — 三条教学段落覆盖有限。导入 Mill 原著，记录来源、切分规则与校验值。
  - [x] [01.3.5 · Model Adapter](docs/06-model-adapter.md) — Provider 的接口和配置不同。统一请求接口，在项目配置中加载独立的 DeepSeek 密钥及模型设置。
  - [x] [01.3.6 · Retrieval Evaluation](docs/07-retrieval-evaluation.md) — 最终回答好坏难以定位到检索环节。单独评估排序、召回和失败样本，保留人工标注入口。
- [ ] **01.4 · 多轮对话、记忆和意图** — 后续问题会引用过去的立场，也可能需要切换证据来源。
  - [x] [01.4.1 · Turn 与 Session](docs/08-multi-turn.md) — 单轮 State 无法支持追问。Session 保留历史，每个 Turn 重建行动状态和预算。
  - [x] [01.4.2 · Short-term Memory](docs/09-memory.md) — 全量历史随会话增长。用 Full History 和 Sliding Window 比较本轮可见的上下文。
  - [x] [01.4.3 · SQLite 会话持久化](docs/10-persistence.md) — 退出进程会失去历史。保存并恢复命名会话，重新选择要发送给模型的上下文。
  - [x] **01.4.4 · Structured Memory** — 对话原文保留事件经过，长期召回还需要知道谁说了什么、以何种态度说。
    - [x] [01.4.4.1 · Schema 与 Validator](docs/11-structured-memory.md) — 转述或假设容易被当作用户立场。区分 MemoryCandidate 和 Memory，校验出处、原文和字段。
    - [x] [01.4.4.2 · Extraction Policy](docs/12-memory-extraction.md) — 并非每轮都有值得记忆的内容。让 LLM 从已完成的 Turn 提取观点、定义、异议或待解问题。
    - [x] [01.4.4.3 · Memory Persistence & Session Integration](docs/13-memory-persistence.md) — 候选摘录需要绑定原轮次。完成 Turn 后提取、校验并独立保存记忆，保留已成功的对话。
    - [x] **01.4.4.4 · Memory Retrieval & Context Injection** — 滑动窗口以外的观点仍可能是当前问题的证据。
      - [x] [01.4.4.4.1 · Semantic Retrieval](docs/14-semantic-retrieval.md) — 同一观点可有不同表述。用语义向量寻找旧摘录，另整理 [Memory Retrieval 调研](docs/memory-retrieval.md)。
      - [x] [Embedding Adapter](docs/14-semantic-retrieval.md) — Query 与摘录需处于同一向量空间。接入 multilingual-e5-small，区分 query 和 passage 输入。
      - [x] [Cosine Ranking](docs/14-semantic-retrieval.md) — 编码后仍要决定先读什么。计算余弦相似度，对窗口外候选取 Top-K。
      - [x] [Embedding Cache](docs/14-semantic-retrieval.md) — 重复编码旧摘录增加开销。用 SQLite 按摘录内容与模型版本复用向量。
      - [x] [01.4.4.4.5 · Context Injection](docs/15-context-injection.md) — 找到的摘录要进入模型请求。带上来源与轮次，在同一 Turn 的决策之间复用召回结果。
    - [x] **01.4.4.5 · Memory Evaluation** — 记忆出错可能发生在提取、检索或作答，分层比较才能定位。
      - [x] [01.4.4.5.1 · Benchmark Dataset](docs/16-memory-evaluation.md) — 普通追问难以覆盖立场变化和证据缺失。构造参考摘录、提问和负例。
      - [x] [01.4.4.5.2 · Extraction Evaluation](docs/17-extraction-evaluation.md) — 引文找对也可能打错标签。分别检查逐字匹配、标签、遗漏和多提。
      - [x] [01.4.4.5.3 · Memory Retrieval Evaluation](docs/18-memory-retrieval-evaluation.md) — 提取误差和排名误差会叠加。分别用参考记忆和提取记忆测 Precision、Recall 与 MRR。
      - [x] [01.4.4.5.4 · End-to-End Memory Evaluation](docs/19-memory-answers.md) — 找齐证据后仍可能答错。对比 Full、Window、Recall，用 LLM-as-Judge 检查答案，区分执行失败和评分失败。
      - [x] [01.4.4.5.5 · Ablation Study & Cost Analysis](docs/20-cost-analysis.md) — 上下文变短时调用次数仍可能增加。记录 token、缓存、调用与延迟，比较已有策略及其成本。
  - [ ] **01.4.5 · Intent Routing & Active Clarification** — 查原著、追问旧观点和比较双方立场需要不同的证据。已完成的能力随 Phase 01 交付，显式路由等后续工作列入支线。
    - [x] [01.4.5.1 · 隐式路由](docs/21-agentic-routing.md) — 纯对话问题也可能触发原著检索。通过工具描述让模型判断当前需要的证据来源。
    - [x] [01.4.5.2 · Task-aware Action Space](docs/21-agentic-routing.md) — 固定注入旧记忆会浪费上下文。允许模型按需召回，动态开放对话或原著动作。
      - [x] [01.4.5.2.1 · Structured Retrieval Intent](docs/22-structured-retrieval-intent.md) — 相似度难区分谁的观点、最初还是当前。给召回增加主体、时间、类型、关键词和证据范围。
      - [x] [01.4.5.2.2 · Routing Evaluation](docs/23-routing-evaluation.md) — 选错路、证据错和回答失败需要分开统计。重复运行 R01–R09，记录行为、证据、完成率和成本。
      - [x] [01.4.5.2.3 · Output Validation & Self-Correction](docs/24-answer-validation.md) — 无效字段或引用使一轮失败。复用已有证据，让模型在限定次数内修正最终动作。
      - [x] [01.4.5.2.4 · Multiple Tool Call Handling](docs/25-hybrid-retrieval.md) — 混合问题需要两类证据，同批工具也可能互相依赖。允许兼容动作组合执行，按动作扣减预算。
      - [x] [01.4.5.2.5 · Tool Registry & Generic Execution Policy](docs/26-tool-registry.md) — 新增工具容易增加硬编码分支。用 ToolSpec 声明工具条件、状态写入和批处理能力。
      - [x] [01.4.5.2.6 · Action Validation & Recovery](docs/27-action-recovery.md) — 重复读或读取未发现的段落会中止一轮。执行前拒绝非法动作，保持 State 并限次重新规划。
    - [x] [01.4.5.3.1 · Task Intent Schema & Goal Representation](docs/28-task-intent.md) — 单步动作无法表示整轮目标。用 TaskIntent 表达证据需求，用 GoalCheck 检查已满足的条件与缺口。
- [x] [01.6 · Single Agent 总结](docs/29-single-agent-review.md) — 进入 MAS 前需要可复用的单 Agent 基线。复盘执行、状态、记忆、评估结果与遗留任务。原 01.5 角色抽象移至 02.1.1。

### 02 · Multi-Agent System

- [ ] **02.1 · Independent Baseline** — 要衡量交流的作用，先建立各角色独立作答的基线。
  - [x] [02.1.1 · Agent Abstraction & Profile](docs/30-agent-profile.md) — Mill 身份原先绑定在提示词与记忆中。抽象 Profile，复用 Runtime 并隔离角色的 Session、Corpus 和记忆。
  - [x] [02.1.2 · Philosopher Corpus Construction](docs/31-philosopher-corpora.md) — 新角色需要各自的原著依据。完成 Epictetus 与 Epicurus 两套语料，每套 20 节，已核对来源、节号和文件校验值。
  - [x] [02.1.3 · Independent Multi-Agent Execution](docs/32-independent-openings.md) — 手动运行多个角色难以核对过程。用确定性调度器分发同一问题、收集开场和成本，并完成 DeepSeek 试跑。
  - [ ] **02.1.4 · Agent Isolation Verification** — 两份不同的回答无法证明上下文隔离。交换执行顺序，检查实际请求中的回答、检索、历史与引用边界。
- [ ] **02.2 · Message Protocol & Communication** — 共享整份历史会让通信权限失去作用。
  - [ ] **02.2.1 · 消息格式** — 质疑需要指向具体论证。定义发送者、接收者、轮次、消息类型、目标 ID 和引用 ID。
  - [ ] **02.2.2 · Inbox 与可见性** — 同一轮的执行顺序可能影响先看到什么。用已完成轮次的快照计算私有 Inbox，对照实际模型请求验证权限。
  - [ ] **02.2.3 · 公共辩论流程** — 各拓扑需要可比较的交互。固定独立开场、质疑、回应与修订的轮次和结束条件，记录可回放事件。
- [ ] **02.3 · Decentralized Debate** — 独立开场的分歧还未经过对方挑战。
  - [ ] **02.3.1 · 同行质疑与回应** — 让两位哲学家直接读取对方公开论证，挑战一个可定位的前提并回应。
  - [ ] **02.3.2 · 修订与用户提问** — 共识会掩盖仍未解决的分歧。呈现双方改了什么、为什么保留原观点，并给出一个用户可回答的追问。
- [ ] **02.4 · Centralized Debate** — 直接交换可能需要有人聚焦最重要的分歧。
  - [ ] **02.4.1 · Chair / Supervisor** — 主持角色读取开场并分配有针对性的质疑。Orchestrator 继续负责轮次、权限和预算。
  - [ ] **02.4.2 · 中心化转发** — 转述可能丢失前提。保存原消息 ID，检查成员只看到获准内容，并单独记录主持成本。
- [ ] **02.5 · Hybrid Debate** — 主持引导和同行交流可能互补，也可能重复。
  - [ ] **02.5.1 · 混合路由** — 同时交付直接质疑与主持任务，按来源追踪每条信息，避免重复纳入上下文。
  - [ ] **02.5.2 · 同轮次对照** — 额外思考本身就可能改善答案。给独立组同等机会做自我质疑，并保留各组的原始开场。
- [ ] **02.6 · Topology Evaluation** — 单次成功运行无法说明哪种结构更好。实验设计见 [MAS experiment](docs/mas-experiment.md)。
  - [ ] **02.6.1 · 题集与复跑** — 单题结论容易受题型影响。用文本解释、道德困境和现代应用三类问题，固定模型、角色、语料与轮次并重复运行。
  - [ ] **02.6.2 · 论证与提问质量** — 一致性不能代表论证改进。盲评文本支持、是否准确理解对方、回应是否推进争论，以及追问是否明确。
  - [ ] **02.6.3 · 成本与消融** — 完成率和主持开销可能改变结论。比较相同轮次和相同总 token 预算，并固定开场、单独改变消息可见性。

## 支线

### 原著检索与开场质量

- [ ] **人工标注** — Silver 标注的相关性需要核验。复核 Mill 试验集的 100 对查询与段落，优先 Q08、Q10，导出 qrels 后比较人工和 Silver 结果。
- [ ] **开场搜索与论证** — 首次辩论漏读 Epictetus §10 和 Epicurus §5。把它们做成查询改写回归用例，检查回答是否越过引文支持、是否提出明确问题。

### 记忆设计与评估

- [ ] **Schema 和提取策略复习** — SQLite Turn 记录、结构化记忆和当前召回服务于不同需求。梳理来源、立场、承诺与修订字段，并区分什么值得保存和什么值得召回。
- [ ] **Validator 的语义盲区** — 逐字摘录仍可能截掉否定、条件或转述归属。检查完整原轮次，单独统计错误归因为用户认可的案例。
- [ ] **噪声与相关性** — E5 Top-K 可能返回无关记忆，最近历史也可能引偏回答。用 M09、M10 和 R05 比较相关性阈值、跳过召回与窗口筛选。
- [ ] **检索与排序演进** — 单一余弦相似度难处理专名、立场和时间。比较 BM25、E5、加权融合与 RRF，逐项验证 subject、kind、commitment 和时间过滤的收益。
- [ ] **立场演变** — 过时观点可能排名更高。用 M02 和 R07 分别验证当前观点、历史演变、多条证据覆盖和答案实际使用情况。
- [ ] **评估可靠性** — 区分完整工具链运行失败与最终回答错误。复查重复 Search、重复 Read 和预算用尽的案例，复核 Judge 的归属与评分，扩大样本并逐项消融来源、轮次和类型信息。

### 路由与主动澄清

- [ ] **01.4.5.3.2 · Explicit Router** — 隐式工具选择有时会选错证据范围。结合集中式协调任务，测试先形成 TaskIntent 再选择动作。
- [ ] **01.4.5.3.3 · Task Constraints** — 有目标描述仍可能漏掉必要证据。验证任务级约束，定义证据缺失时的报告方式。
- [ ] **01.4.5.4 · Routing Ablation** — 独立路由会增加模型调用。固定历史、工具和预算，比较隐式与显式路由的准确率、完成率、成本和回答质量。
- [ ] **01.4.5.5 · Active Clarification** — 歧义会改变目标，频繁追问又会打断对话。比较澄清判定和直接作答，验证用户回复后能否恢复原任务。
- [ ] **真实路由回归** — R05、R06 和 R07 暴露过无关上下文、非法动作和混合意图问题。复跑并分开检查模型意图、执行路径、修复开销和引用。

### 工程与扩展

- [ ] **示例和入口整理** — 教学脚本和核心逻辑曾互相依赖。复核示例迁移、Session 与 CLI 职责及文档链接，确保离线演示和真实入口都可用。
- [ ] **多角色持久化隔离** — 当前独立实验使用内存会话。启用共享存储前，按 Agent 身份限定会话、记忆和向量缓存的读取范围。
- [ ] **macOS PyTorch 崩溃** — Codex 中加载原生库曾触发 SIGABRT，而用户终端可运行。先比较解释器、包版本和已有崩溃日志，需要时再做受控复现并验证修复。
- [ ] **框架对照** — 原生实现跑通后，用同一协议对照 LangGraph 的图执行和 OpenAI Agents SDK 的委派与追踪，核验消息可见性及成本。参见 [实现参考](docs/mas-experiment.md#reading-path)。
- [ ] **扩展角色与题目** — 两位角色只能验证最小通信结构。后续引入更多哲学家，重访 Kant、Mill 与 Aristotle 的承诺和伤害议题，并用至少四位角色测试稀疏通信。
