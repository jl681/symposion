# 02.6.2.3 · Blind LLM-as-Judge

[数据集](49-evaluation-dataset.md) · [Rubric v1](50-evaluation-rubric.md) · [实现](../src/symposion/evaluation/topology/judge.py) · [测试](../tests/evaluation/topology/test_topology_judge.py)

## 谁看到了什么

一次第二轮发言可以写得很严谨，却没有回答对方的质疑。为区分这两件事，程序用两个互相独立的请求评价同一份发言。Judge 在辩论结束后运行，不参与发言、主持或终止决策。

| 视图 | 除题目、本轮论证和本轮引用原文之外的材料 | 评分 |
|---|---|---|
| contributions | 无 | 原著支持、逻辑连贯、提问质量 |
| interactions 自我质疑 | 本人开场 | 是否检验自身论证 |
| interactions 同行回应 | 本人开场、当时可见的同行全文或摘录、目标和适用的主持任务 | 复述忠实、实质回应 |

`schedule` 只读取两个盲评文件。它先校验每条数据，并检查同一发言在两个视图中的题目、论证和引文一致。两份输入按 `(view, sample_id)` 单独计分。

`request_for` 为每条输入创建新的 system 和 user 消息。system 说明评分原则、引用命名空间和本条适用的 JSON Schema。user 只含本条可见材料，段落只保留 ID 和正文。程序不发送本地 sample_id、实验组名、场次、模型、修正记录、其他评分或私有索引。作者可能从原文和段落 ID 看出，交互材料也可能提示通信方式。盲评只能隐藏显式实验标签。

## 为什么切换到 JSON

首次用 deepseek-v4-pro 强制调用 grade，5 条中的 4 条未通过单次调用检查。诊断重试中，模型将同一份发言的三项评分拆成三个工具调用，还在提问质量中加入了原文 ID。把这三份参数拼起来仍会违反证据范围。

正式批次把相同的参数 schema 放入系统消息，使用 `response_format={"type":"json_object"}`。程序要求单一、完整的 JSON 回复，再用 `Rubric.validate` 检查维度、整数分数、理由和引用组合。模型缺项或越界时，整条记录保留错误且不计分。仅当原始发言没有问题节点时，程序才按规则补提问质量 0 分。未采用的评分维度保持缺席。

## 运行与续跑

预览不发请求，不写结果。请将 `--dataset` 指向[自己构建的数据集](49-evaluation-dataset.md)。以下预览使用[历史批次](evaluation.md#recorded-batches-and-new-runs)。

```sh
symposion evaluate topology-judge --dataset runs/topology-dataset-02
```

接下来用默认评审模型 deepseek-v4-pro 试评最多 5 条，使用新目录。试评和续跑都会消耗 API 额度。

```sh
symposion evaluate topology-judge --dataset runs/topology-dataset-02 \
  --judge-model deepseek-v4-pro --live --workers 5 --limit 5 \
  --output runs/topology-judge-new
```

核对 `summary.json` 后，如需评完其余样本，使用同一个目录续跑。

```sh
symposion evaluate topology-judge --dataset runs/topology-dataset-02 \
  --judge-model deepseek-v4-pro --live --workers 5 --resume \
  --output runs/topology-judge-new
```

程序先从每种输入结构各取一条。本批前五条覆盖单次发言及四类交互。limit 控制本次最多发送的请求数，workers 控制每批并发数，默认串行。单条校验失败后继续下一条。请求失败时先收完当前批次，再停止。续跑会重试失败项和未评分项，保留此前的调用成本。请勿同时启动两个进程写入同一目录。

| 文件 | 复核方法 |
|---|---|
| config.json | 核对模型、Rubric 版本、数量及请求摘要。修改输入、提示词、评分 schema 或模型后需另开目录。 |
| results.json | 每次尝试一条记录，含本地定位键和用量。通过校验的记录有 grades，失败的记录有 error_type 和 error。每次写入后原子替换文件。 |
| summary.json | graded、failed、pending 按每个键的最新状态统计。请求与校验错误、耗时、用量累计所有尝试。缺失用量时对应总数为 null，reported_usage 只统计有完整输入输出计数的尝试。并发时 llm_ms 是各次耗时之和。 |

## 如何判断分数是否可信

在正式批次中，Hybrid 样本 `12627907ad66b0d560c4db3a` 的 faithfulness 和 engagement 都得了 1 分。复核前者时要同时打开两份图。

| 节点 | 实际含义 |
|---|---|
| peer.a2 | 痛苦感受与对它的判断有别。 |
| peer.q1 | 如果终身痛苦侵蚀判断能力，结论还成立吗？ |
| current.a2 | 回应者补充了终身痛苦不会侵蚀理性与选择能力的假设。 |

Judge 认为回应遗漏了对方 a2 中的「终身」限定。这一限定实际出现在回应者的 a2，对方在 q1 中把它作为问题提出。两个引用都能定位，理由却混淆了归属。保留模型原分，在 02.6.2.5 校准中单独复核。单个例子无法估计这类错误的发生率。

另对早期独立样例 `hybrid-01.jsonl` 做了原文复核。它未并入本批盲评。Epictetus 命中了对方 p1「快乐在痛苦移除时达到极限」，实际检验的是自己对判断能力的假设。Epicurus 命中了对方 t1，保留了幸福取决于判断与选择的条件，但仅引用 §4 讨论疼痛持续时间。关于快乐上限的表述需要 §3 的支持。两个例子分别说明为何要分开检查目标命中、实质回应和本轮原文支持。

## 2026-12-23 实测

`runs/topology-judge-02` 使用 `runs/topology-dataset-02` 和 deepseek-v4-pro。首轮 106/110 通过，4 条交互评分引用不合规。原请求重试后恢复 2 条。最后 2 条按维度列明允许的引用组后通过。当前版本的 `--resume` 对有校验失败记录的样本直接附加这段提示，记为 `repair=reference_groups_v1`。提示只重申已有约束，未包含旧分数、旧理由或其他样本。config 中的摘要覆盖初始请求。

| 维度 | 0 分 | 1 分 | 2 分 | 合计 |
|---|---:|---:|---:|---:|
| groundedness | 1 | 24 | 51 | 76 |
| logical_coherence | 0 | 18 | 58 | 76 |
| question_quality | 2 | 10 | 64 | 76 |
| faithfulness | 0 | 10 | 16 | 26 |
| engagement | 1 | 5 | 20 | 26 |
| self_critique | 0 | 2 | 6 | 8 |

288 项中有 287 项由模型判定，另 1 项为缺失追问的固定 0 分。正式批次共 116 次调用，输入 329,345、输出 30,443 tokens。早期工具试跑 `runs/topology-judge-01` 另有 6 次收到用量的请求，共 23,313 tokens，另有一次 DNS 失败。试跑数据单独保留。只用正式批次做后续配对分析。

这些分布描述 Judge 的打分倾向。各任务的可见信息、评分维度和可用样本数不同。02.6.2.4 将按同场同作者配对，报告两轮变化和未配对原因。
