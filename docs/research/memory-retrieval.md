# 专题 · Agent Memory Retrieval

> The E5 examples use [Agent Memory Lab](../archive/agent-memory-lab.md) paths under `src/agent_memory_lab/`. For Symposion see [debate memory selection](../architecture/memory.md#which-memories-get-selected).

[学习目录](../README.md) · [前置知识：BM25](../single-agent/bm25.md) · [本地语义检索实验](../archive/agent-memory-lab.md#semantic-retrieval)

调研日期为 2026-12-21。本文选取四个有公开文档或源码的项目和一篇研究论文，比较设计选择。它们的定位不同，本文没有统计市场占有率，也没有在相同数据集上比较产品效果。文档和 GitHub 主分支会更新，复现时应记录版本、后端和配置。

## 先用一个问题拆解检索任务

> 我最初如何定义自由？后来为什么改口？

设想一个会话中有以下记录。编号仅供教学，内容为虚构示例。

| 记录 | 来源 | 原句 |
| ---|---|---|
| M1 | T1 用户 | 我认为自由就是不受任何干涉。 |
| M2 | T3 Mill Agent | 如果行为伤害他人，干涉是否有正当理由？ |
| M3 | T6 用户 | 假设政府总能判断什么是伤害，会怎样？ |
| M4 | T9 用户 | 我修正之前的定义。制止欺诈有助于保护选择，所以我反对的是任意干涉。 |
| M5 | T12 用户 | 我最近在读《论自由》。 |

一个合格的回答需要 **M1 和 M4**。M2 可以交代讨论背景，但单凭先后顺序无法认定它导致了用户改口。M3 是假设。M5 虽然最近且包含“自由”，却没提供定义。如果只找到 M4，可以说明修改后的立场，并承认还缺少最初的原话。

这道题至少涉及四个独立决策。谁有权访问这些记录？谁触发搜索？如何召回并挑选证据？挑出的内容以什么身份进入模型请求？

## 1. 从存储到上下文

~~~mermaid
flowchart TD
    Q[Question and recent turns] --> I[Resolve intent and scope]
    I --> S[Allowed memories]
    S --> B[Lexical search]
    S --> V[Semantic search]
    B --> F[Combine candidates]
    V --> F
    F --> R[Rerank and diversify]
    R --> P[Check sources and fit budget]
    P --> C[Model context]
~~~

这是用于分析系统的通用流程，各项目只实现其中一部分。读源码时，先找产生候选 ID 的位置，再找改变分数和删减候选的位置，最后追到构造模型请求的代码。

### 谁决定何时检索？

| 访问方式 | 触发点 | 适合的情况 | 失败方式 |
|---|---|---|---|
| Automatic | 应用在 Turn 开始或某个工作流节点执行查询 | 每轮都希望带入用户偏好或已知约束 | 无关记忆挤占上下文 |
| Agentic | 模型在某个 Step 发起工具调用 | 阅读原著后才发现需要回查用户的定义 | 模型漏查、重复查或耗尽步数 |
| Hybrid access | 先自动选少量背景，再允许按需追查 | 常用背景稳定，推理途中还有新问题 | 两条路径重复注入相同内容 |

**访问方式和排序算法可以独立选择。** 每轮自动执行一次 BM25 与向量融合，属于自动访问加混合检索。Agent 主动调用一次纯向量搜索，属于自主访问加单路检索。

以 Symposion 的多步循环为例，若每轮固定选择一次，Step 1 到 Step 5 都可以复用同一组选中记忆。各步重新构建请求，变化的是 State 和可用工具。若增加 RecallMemory 工具，Step 3 才找到的历史就需要作为新的观察结果传到后续步骤。

### 谁能看到哪些记忆？

先按用户、会话、Agent 和共享范围确定候选集合，再在允许的范围内排序。把访问控制交给应用执行。对“用户认可过的观点”这类语义标签则要考虑提取错误，过早做硬过滤可能漏掉关键证据。

例如 Centralized 拓扑中，若 Worker 可以检索其他 Worker 的私有记录，它就绕过了 Coordinator。即使消息传递代码完全正确，拓扑对照实验也会失去意义。测试时可在某个 Agent 的私有记忆写入独特标记，检查其他 Agent 的候选列表和实际请求中均没有该标记。

## 2. 五个值得对照阅读的实现

| 项目或论文 | 优先阅读的位置 | 建议带着哪个问题读 |
|---|---|---|
| LangGraph | [Persistence](https://docs.langchain.com/oss/python/langgraph/persistence) · [Memory 示例](https://docs.langchain.com/oss/python/langgraph/add-memory) | 恢复线程状态和搜索跨线程知识分别由谁负责？ |
| Mem0 OSS | [官方概览](https://docs.mem0.ai/open-source/overview) · [Python 源码](https://github.com/mem0ai/mem0/blob/main/mem0/memory/main.py) | 哪一步确定候选池，哪些信号只改变已有候选的次序？ |
| Letta | [Archival Memory](https://docs.letta.com/v1-sdk/memory/archival-memory) · [MemGPT 论文](https://arxiv.org/abs/2310.08560) | 哪些内容常驻上下文，哪些需要模型主动查询？ |
| OpenClaw | [Memory 概览](https://docs.openclaw.ai/concepts/memory) · [配置参考](https://docs.openclaw.ai/reference/memory-config) | 关键词和向量如何互补？哪些文件参与时间衰减？ |
| Generative Agents | [论文第 4.1 节 Memory and Retrieval](https://arxiv.org/html/2304.03442v2) | 最近访问、内容相关和事件重要为何要分开评分？ |

### LangGraph · 工作流决定读取时机

Checkpointer 用于保存线程执行状态，Store 可保存跨线程的数据。查看官方示例中的 `runtime.store.search`。示例用用户 ID 构造 namespace，以最新消息作为 query，再把结果放进模型上下文。框架提供这些组件，具体何时查、查哪个 namespace 由应用设计。语义搜索需要配置相应索引。

**迁移练习**：同一用户与 Mill 和 Kant 各有一个会话。哪些定义由两个 Agent 共享？如果只按 user_id 划分，哪些私人讨论也可能进入对方的上下文？

### Mem0 · 候选池与重排

打开源码搜索 `_search_vector_store`、`normalize_bm25`、`_compute_entity_boosts` 和 `rerank`。本次查看的 Python 路径会扩大语义候选池，在后端支持时执行关键词搜索，并使用归一化的 BM25 分数和实体信号参与评分。外层 search 可在启用且配置了重排器时再次排序。

特别检查候选的来源。该路径从语义结果构建候选，关键词加分与“合并两路结果的并集”有不同的召回上限。若一条记忆只在关键词结果里出现，沿着它的 ID 追踪到最后，就能判断它是否有机会进入最终结果。不同后端或后续版本应重新核对。

### Letta · 模型通过工具管理上下文

Memory Blocks 可以常驻上下文。Archival Memory 用于按需语义查询，可用标签组织。读官方示例中的 `archival_memory_search` 和 `archival_memory_insert`。回查原始消息又是另一项需求。找到“用户反对干涉”的归档摘要后，仍可能需要返回原对话确认用户当时是否在假设推演。

**迁移练习**：让 Agent 先读密尔的伤害原则，再决定是否调用 RecallMemory 查找用户当时提出的反例。把这次调用计入 Step Budget，再和自动检索比较。

### OpenClaw · 关键词、向量与结果多样性

记忆来源可以是 Markdown 文件。先用 `memory_search` 定位片段，再通过 `memory_get` 读取内容。配置向量提供方时可结合语义和关键词。阅读 [hybrid.ts](https://github.com/openclaw/openclaw/blob/main/src/memory/hybrid.ts) 的合并逻辑时要区分后端。SQLite 的 BM25 和 PostgreSQL 的文本排名函数并不等价。

按调研时的[内置引擎配置参考](https://docs.openclaw.ai/reference/memory-config)，带日期的日记使用 30 天半衰期，常青文件如 MEMORY.md 不衰减。混合相关性之后还会应用重要性信号和 MMR 多样性排序，内置 MMR 的 λ 为 0.7。上述固定行为仅指该文档对应的内置引擎，不能套用到所有版本和插件。

### Generative Agents · 三种相关信号

[原论文](https://arxiv.org/html/2304.03442v2) 将最近访问程度、重要性和相关性分别归一化后加权。Recency 按距离上次检索的模拟时间衰减，Importance 来自模型对事件重要性的判断，Relevance 使用向量相似度。这里的“最近”指访问时间，和用户提出观点的时间不同。

回到 M1。今天反复取出最初的定义会让它在访问时间上变得更新，却不会改变它在思想演化中的先后位置。回答“最初”和“现在”时需要保留来源顺序。

## 3. 拆开排序算法

| 组件 | 主要用途 | 容易遗漏什么 |
|---|---|---|
| BM25 | 精确术语、姓名、编号，详见 [BM25 专题](../single-agent/bm25.md) | 中文分词和同义改写 |
| Dense Retrieval | 用同一编码空间比较问题和引文，详见[语义检索实验](../archive/agent-memory-lab.md#semantic-retrieval) | 相反立场也可能非常相似 |
| Metadata / Entity | 识别观点主体、记忆类型及相关哲学家 | 用户提到 Kant 不能证明他认同 Kant |
| Temporal / Importance | 调整新旧和重要程度 | 旧定义可能恰好是查询目标 |
| Reranker | 让更昂贵的模型联合阅读问题与少量候选 | 第一阶段没有召回的记录无法被救回 |
| MMR | 减少入选结果之间的重复 | 表述多样不保证观点多样 |
| Graph Retrieval | 沿修正、支持、反驳等已验证的关系找上下文 | 错误的关系会传播到后续推理 |

### 小算例：加权融合与 RRF

加权融合可以写作 `w × 向量分数 + (1-w) × 关键词分数`。先处理方向与尺度，例如余弦值和原始 BM25 分数不能直接当作同一量纲的数。若主要信任名次，可以试 [Reciprocal Rank Fusion](https://doi.org/10.1145/1571941.1572114)。

以下用教学数据演示候选并集。两路都截取前三，名次从 1 开始。对每条记录累加各路的 `1 / (k + rank)`，某路未出现时贡献为 0。为方便手算取 k = 10。

| 记录 | 关键词名次 | 向量名次 | RRF 得分 |
|---|---:|---:|---:|
| M1 | 2 | 2 | 0.1667 |
| M4 | 3 | 1 | 0.1678 |
| M5 | 1 | — | 0.0909 |
| M2 | — | 3 | 0.0769 |

Top 2 为 M4、M1，覆盖旧定义和修正理由。把第一阶段两路都截到 Top 1 再算一次，M1 直接消失。这个例子说明候选深度与最终注入条数是两个参数。

### 去重复与时间衰减

MMR 每选一条就更新已选集合 S，下一条优先选择 `λ × 查询相关度 − (1-λ) × 与 S 中最相似项的相似度` 较高的记录。S 为空时先选最相关的一条。λ 越大，相关性权重越高。若一条旧定义和一条修正只差一个否定词，去重前需要保留两者关系。

按半衰期衰减的常见示意为 `0.5 ** (年龄 / 半衰期)`。年龄和半衰期必须用相同单位。问“最初”时优先按来源时间找早期记录，不能把所有问题都当成对最新观点的查询。

## 4. 对照 Symposion 复习

**Agent Memory Lab**。在 `memory/storage.py` 追踪 read_memories 的会话过滤，在 `memory/retrieval.py` 查看余弦排序。默认重新编码全部引文，可用 --cache 复用记忆向量，返回 Top K。没有最低相关性门槛。回到 `agent/chat.py`，/memory 用于查看记录，通过 [--recall](../archive/agent-memory-lab.md#context-injection) 可以在滑动窗口模式下自动注入窗口外的相关记录。

**可以立即运行**。按[语义检索实验](../archive/agent-memory-lab.md#semantic-retrieval)安装 E5 依赖，首次运行需要下载权重。默认用四条合成记忆，与本章 M1–M5 算例分开。无需 API Key。

~~~sh
.venv/bin/python examples/retrieve_memory.py "我对个人自由和国家权力的边界有什么看法？" --encoder e5 --top-k 4
.venv/bin/python examples/retrieve_memory.py "政府可以干涉公民选择生活方式吗？" --encoder e5 --top-k 4
~~~

记录目标 Turn ID 2 的排名。比较同一个编码器改写前后的排名。若两个模型的数值尺度不同，不能据此把 0.94 解读为 94% 的正确率。

**后续实验建议**。先固定同一批已校验记录，比较 Recency、BM25、Dense 和两路并集加 RRF。再固定检索算法，比较自动访问、工具访问和混合访问。控制模型、语料、总上下文预算和可见范围，记录实际工具调用次数、Token 和延迟。向量缓存建议用编码器版本、预处理方式和引文内容共同标识，避免切换模型后混用向量。

用 [LongMemEval](https://arxiv.org/abs/2410.10813) 的更新、时间推理和弃答任务启发自拟题。逐层检查候选召回、注入的出处、最终回答是否正确归属。结构化记忆帮助回忆谁曾说过什么。若要证明 Mill 原著的主张，仍需在当前 Turn 检索并阅读原文。

## 5. 合上文档自测

1. 检索结果已经命中 M4，模型仍不知道用户最初的观点。应先检查哪一步？
2. 用 BM25 加向量是否意味着 Agent 可以自己决定什么时候检索？
3. 系统没有找回任何相关记忆，能否得出用户从未讨论过此事？

<details>
<summary>核对思路</summary>

1. 检查 M1 是否进入候选池、是否被重排或预算裁掉、最终请求是否包含两条来源。两条都在请求中时再检查生成阶段。
2. 不能。前者决定排序，后者取决于工作流是否向模型开放检索工具。
3. 不能。记录可能从未提取、受到访问范围限制或检索失败。回答应限定为当前可见记录不足以确认。

</details>
