# Symposion 项目计划

让不同哲学家依据各自原著提出论证、互相质疑，并引导用户继续思考。用同一组问题、角色和模型比较不同协作结构，观察论证质量和成本如何变化。

**当前主线**进入 02.3.2，验证同伴能否准确复述目标论点并区分双方立场。02.2 的固定三轮流程保留为对照组。勾选表示该条交付已完成。父项下仍有未完成的子项时保持未勾选。原有工程细节参见 [TODO.md](TODO.md)，教学材料参见 [docs/README.md](docs/README.md)。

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

- [x] **02.1 · Independent Baseline** — 要衡量交流的作用，先建立各角色独立作答的基线。
  - [x] [02.1.1 · Agent Abstraction & Profile](docs/30-agent-profile.md) — Mill 身份原先绑定在提示词与记忆中。抽象 Profile，复用 Runtime 并隔离角色的 Session、Corpus 和记忆。
  - [x] [02.1.2 · Philosopher Corpus Construction](docs/31-philosopher-corpora.md) — 新角色需要各自的原著依据。完成 Epictetus 与 Epicurus 两套语料，每套 20 节，已核对来源、节号和文件校验值。
  - [x] [02.1.3 · Independent Multi-Agent Execution](docs/32-independent-openings.md) — 手动运行多个角色难以核对过程。用确定性调度器分发同一问题、收集开场和成本，并完成 DeepSeek 试跑。
  - [x] **02.1.4 · Agent Isolation Verification** — 两份不同的回答无法证明上下文隔离。交换执行顺序，检查实际请求中的回答、检索、历史与引用边界。
- [x] **02.2 · Message Protocol & Communication** — 共享整份历史会让通信权限失去作用。
  - [x] **02.2.1 · 消息格式** — 质疑需要指向具体论证。定义发送者、接收者、轮次、消息类型、目标 ID 和引用 ID。
  - [x] **02.2.2 · Inbox 与可见性** — 同一轮的执行顺序可能影响先看到什么。用已完成轮次的快照计算私有 Inbox，对照实际模型请求验证权限。
  - [x] **02.2.3 · 公共辩论流程** — 各拓扑需要可比较的交互。固定独立开场、质疑、回应与修订的轮次和结束条件，记录可回放事件。
- [ ] **02.3 · Decentralized Debate** — 消息能送达，但预设的发言类型无法保证双方真正回应彼此。逐步让 Agent 自主决定如何交流。
  - [ ] **02.3.1 · Structured Argument Representation** — 长篇发言难以定位争点。为主张和前提分配 ID，关联原著证据、推论与适用限制。
    - [x] **离线实现与验证** — 轻量论证图、逐节点引用、确定性渲染、结构化协议模式与目标 ID 校验已实现；离线测试通过，02.2 baseline 请求与回放保持不变。见 [结构化论证](docs/34-structured-arguments.md)。
    - [x] **校验与指标修复** — 拒绝仅问题节点有引用的图，限定质疑与回应的目标，精简结构化 Inbox，并记录首次通过与修正结果。
    - [x] **真实试跑** — DeepSeek 六次发言首次通过五次，修正一次后全部完成，回放通过。成本见下方变更记录。
    - [ ] **语义与下游验证** — 用 02.3.2 的固定样本检查归属、条件和推论，比较同一开场下的回应，见 [TODO.md](TODO.md)。
  - [ ] **02.3.2 · Peer Argument Understanding** — 容易把自己的推断当成对方的主张。复述对方的观点和理由，指向原消息中的具体论点，标明不确定之处。
  - [ ] **02.3.3 · Dialogue Act Selection** — 固定要求反驳会忽略共识和歧义。由 Agent 根据理解选择质疑、澄清、认可、索要证据或修订，并说明理由和目标。
  - [ ] **02.3.4 · Belief Revision** — 换种说法容易被误判为改变立场。对照前后主张，说明保留、收窄或撤回了哪个前提，以及哪条消息促成判断。
  - [ ] **02.3.5 · Dynamic Termination** — 固定轮数可能过早结束或重复争论。区分共识、分歧已明确、无新增论据和预算耗尽，由 Orchestrator 执行上限，向用户留下一个聚焦未决问题的追问。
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
