[学习目录](README.md) · [上一课](02-llm-policy.md)

# 01.3.1–2 · 从原著段落到 BM25 检索

本课先单独运行知识库。没有 LLM 参与，也没有改变前两课的 Agent。先在仓库根目录试一次。

~~~bash
symposion search "opinion"
symposion read mill_on_liberty_ch2_p3
~~~

第一条命令返回两个候选。第二段排名更高，第三段却明确提出了压制者可能犯错的论证。如果关心这个论点，可以再搜一次 infallible。**排名衡量词项匹配，判断论据是否适用还得读上下文。**

## 01.3.1 · 如何保存证据

打开 [corpus.py](../src/symposion/knowledge/corpus.py) 和 [原始样本](../src/symposion/data/mill/)。每行 JSON 对应一个 Passage。id 用于查找，author、title、chapter、paragraph 和 source_url 用于回溯，text 保存正文。段号从章标题后的第一个正文块开始，按当前电子版空行计数，不能当作跨版本通用编号。

| 样本 | 来源 | 主题 |
| --- | --- | --- |
| mill_utilitarianism_ch2_p2 | [Utilitarianism II](https://www.gutenberg.org/cache/epub/11224/pg11224.txt) | 幸福、快乐与痛苦 |
| mill_on_liberty_ch2_p2、p3 | [On Liberty II](https://www.gutenberg.org/cache/epub/34901/pg34901.txt) | 压制意见与判断的可错性 |

按空行切分能保留段内的句子关系，但段落开头可能承接上文。例如 On Liberty 第二段提到 two hypotheses。仅凭这个段落能确定是哪两个假设吗？缺失的第一段正是当前样本的局限。

联网时可用 [导入脚本](../src/symposion/knowledge/import_mill.py) 扩展两本书的第二章。目标目录必须尚不存在，避免覆盖已有材料。

~~~bash
symposion import-chapter data/mill-expanded
symposion search --directory data/mill-expanded "opinion"
~~~

脚本定位第二章和第三章标题，跳过章名，合并段内换行，再逐条比对内置样本。若段号或文字漂移则停止。脚注、引文也可能形成独立文本块。扩展后文档数量和词频会改变，请勿把不同语料上的分数直接比较。

## 01.3.2 · Search 和 Read 的分工

~~~mermaid
flowchart LR
    Q[English keywords] --> B[BM25]
    B --> H[Ranked IDs and snippets]
    H --> S[Select an ID]
    S --> R[Exact lookup]
    R --> P[Passage with source]
~~~

`symposion search` 默认最多返回 5 条，按第一个匹配词截取预览。`symposion read` 允许直接指定 ID 取完整段落。ID 不存在时，CLI 将 `Corpus.read` 抛出的 `KeyError` 显示为 `Unknown passage`。[Agent 的 Read 工具](../src/symposion/agent/tools/read.py) 在可检索语料库中只接受本轮已发现且未读的 ID。

### 如何读懂 BM25

对照 [retrieval.py](../src/symposion/knowledge/retrieval.py)。初始化时按英文单词和数字切分正文，统一小写，记录每段的词频、包含各词的段落数及平均段长。查询时将不同词的贡献相加。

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

最后一条返回空列表。英文分词器无法直接处理中文，也不做翻译、词形还原或同义词扩展。因此 [run 和 chat 的提示](../src/symposion/agent/turn_request.py) 要求模型即使遇到中文问题也用英文关键词搜索。

### 自测

为什么同样搜 opinion，第二段排在第三段前面？打开两个段落，数一数命中次数，比较长度。

<details>
<summary>核对答案</summary>

两个段落都出现两次 opinion，因此词频和 IDF 相同。第二段较短，长度归一化使它得分更高。三个段落足以演示计算，无法据此评价真实检索质量。

</details>

运行 `python3 -m unittest -v tests.knowledge.test_retrieval` 查看[检索测试](../tests/knowledge/test_retrieval.py)。下一节再把这两个接口变成 Agent 的动作。

## 深入阅读

[BM25 原理与 retrieval.py 源码精读](BM25.md) 逐步复算两次查询，解释为什么加入 infallible 会改变排名。
