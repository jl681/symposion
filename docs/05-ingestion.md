# 01.3.4 · 从 Gutenberg 原著到可检索语料

[目录](README.md) · [导入代码](../src/symposion/knowledge/ingestion.py) · [书目](../src/symposion/data/manifest.json) · [测试](../tests/test_ingest.py)

上一课的 Agent 能查阅已有段落。这里要解决另一个问题：同一段话重新导入后，引用 ID 能否继续指向同一段正文？

## 输入与输出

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

## 流水线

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

## 接入 Agent

完成导入后，`symposion run --live --directory data/processed/mill` 可让模型检索新语料。该命令使用上一课的在线配置并可能产生费用。离线脚本依赖固定排名，仍使用教学样本。普通搜索无需密钥。

**复习题**：加入另外两本书后，同一个检索词在《论自由》里的 TF 没变，为什么排名还可能变化？

<details>
<summary>核对答案</summary>

加入新书会改变段落总数、词的 DF 和全库平均段长，BM25 的权重随之变化。新段落还会参与竞争。见 [BM25 推导](BM25.md)。

</details>
