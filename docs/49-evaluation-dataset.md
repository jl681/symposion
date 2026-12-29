# 02.6.2.1 · Evaluation Dataset Builder

[前一节](48-topology-evaluation.md) · [实现](../src/symposion/evaluation/topology/dataset.py) · [测试](../tests/evaluation/topology/test_topology_dataset.py)

## 为什么把一场辩论拆成两种样本

假设第二轮 Epictetus 的论证引用了《手册》第 9 节。评估这次引用能否支持论点时，Judge 只需看问题、当前论证和当前引文原文。如果把开场的全部原文也放进去，Judge 就可能用上一轮的证据替本轮补足理由。

评估他是否真正回答 Epicurus 时，Judge 还要知道他看到了什么。比如 Centralized 只给了他一句摘录，完整开场里的限定条件可能已经被 Chair 略去。给发言人评分时应按摘录评价。单独审核 Chair 的摘录是否忠实时，可通过索引回到完整开场。

## 离线构建

输入为一次已记录全部排期的 topology 评测目录。允许场内有失败记录。默认按 `data/processed/classics` 查找原文，使用自定义语料时提供与评测相同的 `--directory`。每次选择一个新输出目录。示例读取[历史批次](evaluation.md#recorded-batches-and-new-runs)，复跑时将 `--run` 换成上一节的输出目录。

```sh
symposion evaluate topology-dataset \
  --run runs/topology-01 \
  --output runs/topology-dataset-rebuilt
```

程序按 config.json 的排期读取 transcript，核对语料文件摘要，解析 Argument 并检查本轮 citations 与节点引用是否一致。摘录必须对应另一位作者开场中的原句。缺失整场、记录截断、来源不匹配或引文无法定位时，构建会报错。所有记录通过后才发布目录。

下一节的 `--dataset` 使用这里生成的目录。下表是原批次的记录数，新的模型输出可能改变成功发言和交互样本的数量。

## 输出

| 文件 | topology-01 记录数 | 用途 |
|---|---:|---|
| contributions.jsonl | 76 | 单次发言评分。每行有 sample_id、question、argument、evidence。evidence 包含本轮引用的段落原文与书目字段。 |
| interactions.jsonl | 34 | 第二轮交互评分。包含相同的当前发言字段、own_opening 及下表列出的可见内容。 |
| index.jsonl | 96 | 私有索引。按排期保留每个发言位置的状态、场次、作者、阶段、来源文件和可用的行号。 |
| manifest.json | 1 份 | 私有构建清单。保存格式版本、计数、模型、语料与 transcript 的 SHA-256 摘要。 |

| 组别 | 第二轮数量 | 除自己开场之外的讨论材料 |
|---|---:|---|
| Independent | 8 | 无，评价自我质疑 |
| Decentralized | 8 | peer_argument、target_refs |
| Centralized | 8 | peer_excerpt、source_node、challenge |
| Hybrid | 10 | peer_argument、target_refs、source_node、challenge。可用 source_node 在对方图中定位原句。 |

评分输入按不含可读组别的 sample_id 排序，隐藏运行顺序、组别、成本、修正日志和 Chair 的内部理由。交互 task 的内容仍可能提示通信方式。可见范围由 transcript 和当时的通信规则重建，实际网络请求与未引用的 Read 全文未归档。

## 如何复核

在 index.jsonl 中找到一条第二轮 available 记录，用 sample_id 连接两份评分输入，用 opening_sample_id 定位同场同作者的开场。transcript 与 line 可回查原始 JSONL，行号从 1 开始。评分时逐条提供对应输入，保留索引和构建清单供聚合使用。

本批 96 个位置中，76 个 available 包含 42 次开场和 34 次第二轮发言，另有 8 个 failed 和 12 个 not_started。已成功的发言即使所在场次未完全结束也会保留。34 份交互样本是 76 次发言的子集。配对分析应报告有效对数和未配对原因。
