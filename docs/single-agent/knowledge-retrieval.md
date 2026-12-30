# 从原著到可核验的引用

[学习目录](../README.md) · [单次发言的架构](../architecture/single-agent.md) · [练习](#exercises)

要判断「确信一种意见错误，能否成为压制它的理由」，先用同一组 Mill 段落观察搜索排名，再跟踪模型选择了哪一段。换成全书后，还要能追溯段落的版本，并知道哪些相关证据没有进入前 K 名。算法推导见 [BM25](bm25.md)。

| 原篇 | 主题 | 自测 |
| --- | --- | --- |
| 03 | [01.3.1–2 · 知识库与 BM25](#corpus-and-search) | 排名更高的段落一定更适合引用吗？ |
| 04 | [01.3.3 · Agentic Retrieval](#agentic-retrieval) | 搜到的段落为什么不能直接引用？ |
| 05 | [01.3.4 · 原著导入流水线](#ingestion) | 如何发现重新导入导致的引用错位？ |
| 07 | [01.3.6 · Retrieval Evaluation](#retrieval-evaluation) | 为什么池内 Recall 无法代表全库召回率？ |

## Corpus and search

在仓库根目录直接查询知识库。以下两条命令都不调用模型。

~~~bash
symposion search "opinion"
symposion read mill_on_liberty_ch2_p3
~~~

第一条命令返回两个候选。第二段排名更高，第三段却明确提出了压制者可能犯错的论证。如果关心这个论点，可以再搜一次 infallible。**排名衡量词项匹配，判断论据是否适用还得读上下文。**

### 01.3.1 · 如何保存证据

打开 [corpus.py](../../src/symposion/knowledge/corpus.py) 和 [原始样本](../../src/symposion/data/mill/)。每行 JSON 对应一个 Passage。id 用于查找，author、title、chapter、paragraph 和 source_url 用于回溯，text 保存正文。段号从章标题后的第一个正文块开始，按当前电子版空行计数，不能当作跨版本通用编号。

| 样本 | 来源 | 主题 |
| --- | --- | --- |
| mill_utilitarianism_ch2_p2 | [Utilitarianism II](https://www.gutenberg.org/cache/epub/11224/pg11224.txt) | 幸福、快乐与痛苦 |
| mill_on_liberty_ch2_p2、p3 | [On Liberty II](https://www.gutenberg.org/cache/epub/34901/pg34901.txt) | 压制意见与判断的可错性 |

按空行切分能保留段内的句子关系，但段落开头可能承接上文。例如 On Liberty 第二段提到 two hypotheses。仅凭这个段落能确定是哪两个假设吗？缺失的第一段正是当前样本的局限。

联网时可用 [导入脚本](../../src/symposion/knowledge/import_mill.py) 扩展两本书的第二章。目标目录必须尚不存在，避免覆盖已有材料。

~~~bash
symposion import-chapter data/mill-expanded
symposion search --directory data/mill-expanded "opinion"
~~~

脚本定位第二章和第三章标题，跳过章名，合并段内换行，再逐条比对内置样本。若段号或文字漂移则停止。脚注、引文也可能形成独立文本块。扩展后文档数量和词频会改变，请勿把不同语料上的分数直接比较。

### 01.3.2 · Search 和 Read 的分工

~~~mermaid
flowchart LR
    Q[English keywords] --> B[BM25]
    B --> H[Ranked IDs and snippets]
    H --> S[Select an ID]
    S --> R[Exact lookup]
    R --> P[Passage with source]
~~~

`symposion search` 默认最多返回 5 条，按第一个匹配词截取预览。`symposion read` 允许直接指定 ID 取完整段落。ID 不存在时，CLI 将 `Corpus.read` 抛出的 `KeyError` 显示为 `Unknown passage`。[Agent 的 Read 工具](../../src/symposion/agent/tools/read.py) 在可检索语料库中只接受本轮已发现且未读的 ID。

#### 如何读懂 BM25

对照 [retrieval.py](../../src/symposion/knowledge/retrieval.py)。初始化时按英文单词和数字切分正文，统一小写，记录每段的词频、包含各词的段落数及平均段长。查询时将不同词的贡献相加。

~~~text
idf = ln(1 + (N - df + 0.5) / (df + 0.5))
norm = k1 * (1 - b + b * length / avg_length)
contribution = idf * tf * (k1 + 1) / (tf + norm)
~~~

- tf 是某词在当前段落出现的次数。重复越多，新增一次带来的加分越小。
- df 是包含该词的段落数。相对于总段落数 N，越少见的词越能区分段落。
- length 和 avg_length 按词计数。相同词频下，较长段落得到的分数较低。本例取 k1 = 1.2、b = 0.75。

试着比较以下结果。查询去重，任一词命中即可入选，同分按 ID 排序。

~~~bash
symposion search "happiness opinion" --top-k 2
symposion search "opinion opinion"
symposion search "幸福"
~~~

最后一条返回空列表。英文分词器无法直接处理中文，也不做翻译、词形还原或同义词扩展。因此 [run 和 chat 的提示](../../src/symposion/agent/turn_request.py) 要求模型即使遇到中文问题也用英文关键词搜索。

#### 自测

为什么同样搜 opinion，第二段排在第三段前面？打开两个段落，数一数命中次数，比较长度。

<details>
<summary>核对答案</summary>

两个段落都出现两次 opinion，因此词频和 IDF 相同。第二段较短，长度归一化使它得分更高。三个段落足以演示计算，无法据此评价真实检索质量。

</details>

运行 `python3 -m unittest -v tests.knowledge.test_retrieval` 查看[检索测试](../../tests/knowledge/test_retrieval.py)。下一节再把这两个接口变成 Agent 的动作。

### 深入阅读

[BM25 原理与 retrieval.py 源码精读](bm25.md) 逐步复算两次查询，解释为什么加入 infallible 会改变排名。

## Agentic retrieval

[BM25](bm25.md) · [Runtime](../../src/symposion/agent/runtime.py) · [Turn](../../src/symposion/agent/dialogue.py) · [Policy](../../src/symposion/agent/policy.py) · [测试](../../tests/agent/test_agentic_retrieval.py)

在根目录运行 `python3 -m unittest -v tests.agent.test_agentic_retrieval`，用模拟响应检查真实检索、阅读和引用校验。下表给出一种可能的动作顺序。

问题是「确信某种意见错误，是否足以证明压制它是正当的？」试着在每一步预测下一次请求会提供哪些工具。P2、P3 指《论自由》第二章的两个段落。

| 步骤 | 可用工具 | 本次动作 | 状态变化 |
| --- | --- | --- | --- |
| 1 | search | 搜 opinion | 找到 P2、P3，均未读 |
| 2 | search, read | 读 P2 | 可引用 P2 |
| 3 | search, read, answer | 搜 infallible | 再次命中 P3，仍未读 |
| 4 | search, read, answer | 读 P3 | 可引用 P2 和 P3 |
| 5 | search, answer | 提交回答 | 验证两个引用后结束 |

第 3 步演示换词检索。第一次搜索已经发现 P3，因此直接读 P3 也合法，可以节省一次决策。要衡量额外搜索的价值，可以记录它新发现了多少段落，以及这些段落是否最终帮助回答。

### 1. State 保存了什么？

[state.py](../../src/symposion/agent/state.py) 的 State 将 searches 和 observations 分开。前者保存查询和候选预览，包括没有命中的查询。后者保存实际读取的 ID 和正文。每次用 replace 创建新状态，避免修改旧快照。

```text
read_ids   = IDs of completed reads
unread_ids = union of all search result IDs − read_ids
step       = completed searches + completed reads + 1
```

为什么取所有搜索结果的并集？换一个关键词后，Agent 仍可回头阅读之前发现的段落。只有读过全文的段落才能引用。即使一条短预览恰好展示了全文，它也不会自动进入阅读记录。

### 2. Policy 看到哪些动作？

本节跟踪 `symposion run --live` 和 `symposion chat --live` 的 Mill 检索循环。[build_request](../../src/symposion/agent/turn_request.py) 把 State 序列化进请求，附上剩余步数。在这个循环中 search 始终可用。存在未读候选时才加入 read，并将允许的 ID 写进 enum。有阅读记录后才加入 answer，引用数组的候选值只包含已读 ID。

```mermaid
flowchart LR
    S[State] --> P[Build context and tools]
    P --> D[Policy decision]
    D --> Q[Search]
    D --> R[Read]
    D --> A[Answer]
    Q --> B[BM25 candidates]
    R --> T[Full passage]
    B --> S
    T --> S
    A --> V[Validate all citations]
```

加上 `--trace` 后，比较第 2 步与第 3 步的 tools。阅读 P2 后，P2 从 read 的枚举中消失，同时出现在 answer 的引用枚举中。使用 `--live --trace` 会发送 API 请求并显示内容。

### 3. 为什么 Runtime 还要验证？

模型或测试都能产生 Action。run 根据当前 State 再检查一次，即使绕过工具定义也不能读未发现的 ID，或引用只在预览中见过的段落。Answer.citations 保存多个 ID，旧示例的 answer.citation 属性返回第一个。手动构造 Answer 时应传 citations=(key,)，多条则传元组。

| 情况 | 当前处理 |
| --- | --- |
| 英文查询无匹配 | 保存空结果，允许换词继续搜索 |
| 查询没有英文分词器可识别的词 | 终止并报错。中文问题应由 Policy 提炼成英文关键词 |
| 大小写、顺序或重复次数不同但词集合相同 | 判为重复搜索并终止 |
| 重读、越权读取、空引用、重复引用或未读引用 | 终止并报错 |
| 六步用完仍未提交答案 | 报预算耗尽。最后提交也占一步 |

上表对应普通 `run` 和 `chat`。辩论发言使用 `agentic=True`，会[为读取和回答预留步数](tool-execution.md#tool-registry)，并可对非法检索[重新决策一次](tool-execution.md#action-recovery)。

校验只能证明读过，不能证明原文支持结论。执行 `symposion read mill_on_liberty_ch2_p3`，检查它能否独立支持「即使意见是错的，压制它也有害」。P3 主要讨论判断者可能出错，另一个论点还需查看 P2 和更完整的上下文。

### 4. 切换真实模型

请先按[模型适配与项目密钥](agent-loop.md#model-adapter)配置服务商。默认使用 DeepSeek。

```bash
symposion run --live '确信某种观点是错的，就可以压制它吗？'
```

每一步会把问题、已有查询、预览和已读正文发给所选服务商，最多六次请求，可能产生费用。--trace 会把请求内容打印到终端。要与表格中的三段样本对照，可显式加上 `--directory src/symposion/data/mill`。所有搜索都没有命中时不会生成无依据的回答。模型的动作顺序可能与表格不同。

## Ingestion

[导入代码](../../src/symposion/knowledge/ingestion.py) · [书目](../../src/symposion/data/manifest.json) · [测试](../../tests/knowledge/test_ingest.py)

把三段教学样本换成整本书之前，先考虑一个问题。同一段话重新导入后，引用 ID 能否继续指向同一段正文？

### 输入与输出

在项目根目录运行。下载仅补齐缺失文件，默认保留三段教学样本。导入器要求新的输出目录，以免覆盖上一次实验。

```bash
symposion ingest --download
symposion search --directory data/processed/mill "liberty opinion"
```

离线时将以下 Gutenberg UTF-8 纯文本放入 data/raw/mill，然后运行 `symposion ingest`。保留章号、空行和 Gutenberg 结束标记。

| 原著 | 文件名 | 预期章数 |
| --- | --- | ---: |
| [Utilitarianism](https://www.gutenberg.org/cache/epub/11224/pg11224.txt) | utilitarianism.txt | 5 |
| [On Liberty](https://www.gutenberg.org/cache/epub/34901/pg34901.txt) | on_liberty.txt | 5 |
| [The Subjection of Women](https://www.gutenberg.org/ebooks/27083.txt.utf-8) | subjection_of_women.txt | 4 |

只导入一本书可使用 `symposion ingest --book on_liberty --output data/processed/liberty-v1`。可重复提供 --book。--raw 指定其他原文目录。若本地版本与教学样本不同，先核对版本和空行，避免沿用错位的 ID。

### 流水线

~~~mermaid
flowchart LR
    A[Raw TXT] --> B[Chapter detection]
    B --> C[Paragraph blocks]
    C --> D[Long paragraph splitting]
    D --> E[Staged JSONL]
    E --> F[Corpus validation]
    F --> G[Published corpus and manifest]
~~~

1. **定位正文**。取最后一个独立的 CHAPTER I.，跳过《论自由》中重复的目录章号。核对章号顺序并去掉章末注释区和版权尾文。《妇女的屈从》没有独立章名，跳过首段会丢失正文。
2. **切分**。按空行区分段落，合并段内换行。超过 4000 字符时优先在句点和空格处切分，次选空格。字符数不等于模型 token 数。长段分片共用 paragraph，并按顺序追加 _s1、_s2 等 ID 后缀。
3. **校验**。在临时目录写入 JSONL，再用 Corpus 加载检查字段、重复 ID 和索引构建。按书核对已有样本的全部字段。任一步失败都不会发布该次输出。
4. **复现**。输出目录的 manifest.json 记录来源、原始字节的 SHA-256 和各章片段数。对比拓扑实验时应固定原文、分段代码和检索参数。变更分段边界后，数字 ID 可能指向不同文本。

这些规则面向表中三个版本。章末脚注按标记识别，若其他版本把注释放在章中，可能误截后文。章节齐全也无法证明每一段都已保留。首次使用新版本时，应对照原文抽查每章首尾、脚注和长段分片。

### 接入 Agent

完成导入后，`symposion run --live --directory data/processed/mill` 可让模型检索新语料。该命令使用[在线配置](../guides/configuration.md)并可能产生费用。普通搜索无需密钥。

**复习题**：加入另外两本书后，同一个检索词在《论自由》里的 TF 没变，为什么排名还可能变化？

<details>
<summary>核对答案</summary>

加入新书会改变段落总数、词的 DF 和全库平均段长，BM25 的权重随之变化。新段落还会参与竞争。见 [BM25 推导](bm25.md)。

</details>

## Retrieval evaluation

[问题](../../src/symposion/data/mill_v1/queries.jsonl) · [候选与初标](../../src/symposion/data/mill_v1/silver.tsv) · [指标](../../src/symposion/evaluation/shared/metrics.py)

本节通过[检索评测入口](../../src/symposion/evaluation/retrieval/bm25.py)固定英文问题、Mill 语料和 BM25 参数，观察前 K 名里有多少有用证据。没有调用 Agent、改写模型或外部评审 API。需先完成[完整语料导入](#ingestion)。

### 1. 如何构造候选池

三本书分别围绕功利与正义、自由、性别平等设计了 3、4、3 道题。每题用原问题搜索全库取前五，另用主题词扩展查询补充四个未出现的段落，最后从剩余语料抽一个随机段落。扩展词只参与选样。评估时只把 text 交给 BM25。

silver.tsv 记录来源、段落正文摘要值和机器初标。初标由编程助手根据命中句片段和问题意图给出，未逐篇阅读全文，也没有人工确认。随机样本同样可能相关。数据加载时会检查 100 个候选的正文是否变动。候选池外的 339 个段落对每题都是未判定状态。

### 2. 独立复核一题

激活项目虚拟环境后运行 `symposion annotate`，用浏览器打开输出的本地 HTML。每题候选顺序已打乱。先看问题下方的判断目标，再读完整段落，最后按需展开机器建议。

| 分数 | 判断 |
| --- | --- |
| 0 | 仅词汇相同或主题无关，不能支持回答 |
| 1 | 给出背景、前提或间接支持 |
| 2 | 直接回答或提供核心论证 |

优先复核 Q08 和 Q10。Q08 要解释区分天性与社会塑造的困难，仅描写当时女性的行为并不足够。Q10 要解释家庭权力关系如何塑造道德习惯，仅讨论抽象正义原则也不充分。若段落反驳问题中的前提，但直接解释争议，同样可以给 2 分。

评分后自动跳到下一条未评样本。可回退修改或撤销，跳过不等于 0 分。浏览器本地存储可能受隐私设置和文件路径影响，请导出 qrels.tsv 备份。导入可恢复标注。每行依次是问题 ID、段落 ID、等级，用制表符分隔，无表头。

### 3. 独立计算两套结果

```bash
symposion evaluate retrieval --top-k 1 3 5
symposion evaluate retrieval --labels human --reviews ~/Downloads/qrels.tsv --output runs/human-01
```

输出目录必须为新目录。summary.json 是按问题取宏平均的报告，per_query.jsonl 记录每题每个 K 的排序、遗漏的已知相关段落和未判定命中。人工模式只统计 10 个候选全部完成的题目，不用机器分数补齐。比较两套分数时还需对齐参与统计的问题集合。

### 4. 如何手算一个例子

假设候选池只有两个相关段落，等级分别为 2 和 1，前 3 名的等级为 [0, 1, 2]。

- Precision@3 = 2/3。按 K 作分母，即使检索器只返回更少结果。
- 池内 Recall@3 = 2/2。尚未发现的相关段落不计入分母。
- RR@3 = 1/2，首个相关结果位于第二名。对各题取平均得到 MRR@3。
- Hit@3 = 1，至少命中一个等级大于 0 的段落。
- 每名增益为 (2^grade − 1) / log2(rank + 1)。实际 DCG 为 0.631 + 1.5，理想 DCG 为 3 + 0.631，nDCG 约为 0.587。

某题没有正例时 Recall 和 nDCG 未定义，平均时跳过，并在 without_positive 中列出。未判定命中按零增益计分，保留在 unjudged 中。judged_fraction 是实际返回项中已判定的比例。

### 5. 试验结果与限制

首轮机器初标下，Precision@5 为 0.680，池内 Recall@5 为 0.599，nDCG@5 为 0.633。虽然每题第一名都获得了至少 1 分，Q08 和 Q10 的 nDCG@5 分别仅 0.36 和 0.37。首个段落能提供背景，不代表核心论据也排在前面。

原问题的 BM25 前五名全部参与初标，因此前五的判定覆盖率为 100%。这不能证明覆盖了全库相关材料。若要比较新检索器，应先合并不同方法的候选、打乱顺序并重新复核。扩大 K 时也要先检查未判定比例。

## Exercises

Run from the repository root after [CLI setup](../guides/cli-reference.md#quick-start). Commands with `--live` send data to the configured provider and may incur charges.

### Standalone retrieval

Search three bundled Mill passages with `symposion search "opinion"`.
Read a full passage with `symposion read mill_on_liberty_ch2_p3`.
The [lesson](#corpus-and-search) covers scoring and optional
Chapter II imports.

### Agentic retrieval

Run `symposion run --live --trace`. The model chooses a query, inspects
local BM25 results and reads passages before answering. The trace includes
the question and evidence. Keep it private.
See the [walkthrough](#agentic-retrieval).

### Corpus ingestion

Run `symposion ingest --download` to fetch missing Mill texts and build a
new corpus, or omit the flag to use local UTF-8 files in `data/raw/mill`.
Search with `symposion search --directory data/processed/mill "opinion"`.
Use `--directory data/processed/mill` with the live agent to select this corpus.
See [source formats and validation](#ingestion).

---

追问同一问题时，上一轮的引用还有效吗？继续看[多轮对话](conversation.md#multi-turn-conversation)。
