# 交流改善了论证吗？代价是多少？

[学习目录](../README.md) · [评测与回放](evaluation.md)

同一批运行有两个不同的分母。质量变化需要同一位作者有可配对的前后发言，成本则要计入未能完成的尝试。先看配对样本能支持什么判断，再把失败、修正和主持请求计入总量。评分来源见[评测方法](evaluation-methodology.md#blind-judge)。

| 原篇 | 主题 | 自测 |
| --- | --- | --- |
| 52 | [02.6.2.4 · Quality Improvement Analysis](#quality-improvement) | 如何按同场同作者配对，比较自我质疑与三种交流结构的前后变化？ |
| 53 | [02.6.3.1 · Cost Analysis](#cost-analysis) | 如何区分成功场次平均用量与含失败的摊销成本，定位主持和第二轮开销？ |

在 `topology-01` 的 24 场尝试中，16 场完成。只看完成场次，平均每场用 79,512 tokens。计入失败尝试后，每完成一场实际摊到 94,752 tokens。质量对照的限制更严，四组都完成时每种拓扑只剩 6 对发言，无法据此给架构排出稳定名次。

## Quality improvement

[盲评](evaluation-methodology.md#blind-judge) · [配对分析](../../src/symposion/evaluation/topology/quality.py) · [测试](../../tests/evaluation/topology/test_topology_quality.py)

### 交流之后，论证有没有变好？

这批数据没有显示出跨维度的一致提升。四种拓扑都完成的场次中，Decentralized 的提问质量平均提升最多，Hybrid 的原著支持和逻辑均分持平，Independent 自我质疑的原著支持略有提升。Centralized 的三项均分均下降。每种拓扑只有 6 对可比发言，结果用于定位值得复核的现象，无法据此判断拓扑的因果效果。

### 复现

以下使用[原批次的三个目录](evaluation.md#recorded-batches-and-new-runs)。分析自己的数据时，`--run` 指向辩论记录，`--dataset` 指向该批次生成的样本，`--judge` 指向[盲评](evaluation-methodology.md#blind-judge)保存的评分。程序会核对样本与评分请求是否匹配。

```sh
symposion evaluate topology-quality \
  --dataset runs/topology-dataset-02 \
  --judge runs/topology-judge-02 \
  --run runs/topology-01 \
  --output runs/topology-quality-new
```

全程离线。省略 `--output` 可直接查看完整 JSON。指定时使用新目录，生成 `summary.json` 和 `pairs.jsonl`。可选的 `--run` 会核对原始 transcript 摘要、发言位置和样本 ID，汇总结构修正原因。此次分析使用了该选项，结果保存在 `runs/topology-quality-01`。

### 如何配对

1. 复用盲评请求摘要和 Rubric v1 校验。按 `(view, sample_id)` 找唯一通过的评分。116 次调用中有 6 次无效尝试，得到 76 份发言评分与 34 份交互评分。
2. 用私有索引按题号、重复编号、拓扑和作者连接两轮，核对 opening_sample_id 和第二轮可见的本人开场。每个计划配对保留一行，包含两轮的分数、状态、修正次数和缺失追问标记。原始理由可按两轮样本 ID 回查 Judge 的 results.json。
3. 仅对两轮都有发言评分的作者计算 Δ = 第二轮分数 − 开场分数。三项共同指标各自计算。缺失评分不补零，缺少问题节点按原始规则给提问质量 0 分。交互指标只有第二轮，单独报告，缺少交互评分不会取消已知的发言变化。
4. `all_pairs` 使用每组所有有效配对。`matched` 只纳入同题同次、四种拓扑的两位作者都具备两轮评分的场次。`delta_vs_independent` 等于相同子集中该组的平均 Δ 减去自我质疑组的平均 Δ。0–2 是有序等级，均分差仅作描述，同时查看升、平、降次数和开场满分数。

### 四组完整的对照

6 个题号与重复编号组合中，仅 T01 第一次和 T03 两次完整。每组 3 场、6 对发言，同场两位作者共享题目和讨论环境。表内为开场均分 → 第二轮均分，括号内为平均 Δ，按未舍入值计算。

| 拓扑 | 原著支持 | 逻辑连贯 | 提问质量 |
|---|---|---|---|
| Independent | 1.50 → 1.67 (+0.17) | 1.83 → 1.67 (−0.17) | 1.83 → 1.83 (0) |
| Decentralized | 1.67 → 1.67 (0) | 1.83 → 1.67 (−0.17) | 1.67 → 2.00 (+0.33) |
| Centralized | 1.67 → 1.33 (−0.33) | 2.00 → 1.50 (−0.50) | 2.00 → 1.17 (−0.83) |
| Hybrid | 1.83 → 1.83 (0) | 1.83 → 1.83 (0) | 1.83 → 2.00 (+0.17) |

- Decentralized 有 2 次追问提升、4 次持平。Hybrid 有 1 次提升、5 次持平。两组第二轮追问都达满分，提升幅度不同与起点有关。
- Hybrid 的原著支持和逻辑各有 1 升、4 平、1 降。相对 Independent 的逻辑变化为 +0.17，来自自我质疑组均分下降。Hybrid 自身的平均逻辑分没有提高。
- Centralized 的逻辑和提问开场均有 6 次满分，只有持平或下降的空间。T03 两次 Epictetus 回应的提问质量均为 0。第一次有 q1，Judge 认为它暗示答案、缺乏决策帮助。第二次没有问题节点，程序给 0。第一次的实质回应仍获 2 分，说明完成主持任务与帮助用户继续思考可以分离。

### 全部可用配对

48 个计划配对中 34 个可用。6 个作者开场失败，同场另外 6 个作者虽有开场但第二轮未启动，另有 2 个作者自我质疑失败。保留同场另一位作者成功的第二轮。T02 的 3 对仅来自 Hybrid 和 Independent，未进入完整对照。

| 拓扑 | 配对 | 原著支持 Δ | 逻辑 Δ | 提问 Δ | 复述均分 | 回应均分 | 自我质疑均分 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Independent | 8/12 | +0.125 | −0.125 | −0.125 | — | — | 1.750 |
| Decentralized | 8/12 | 0 | −0.125 | +0.250 | 1.875 | 1.500 | — |
| Centralized | 8/12 | −0.375 | −0.500 | −0.750 | 1.500 | 1.750 | — |
| Hybrid | 10/12 | −0.200 | −0.100 | +0.100 | 1.500 | 1.900 | — |

Hybrid 的原著支持 Δ 从完整对照的 0 变为全量的 −0.20。不同题目覆盖、开场分数和 Judge 的归属偏差都可能影响结果。后续实验分别核对了[成本](#cost-analysis)和[固定开场与证据](controlled-experiments.md#fixed-openings-and-evidence)。抽查评分时仍需注意 [Judge 的误判样例](evaluation-methodology.md#blind-judge)。

### 结构修正如何影响测量

历史 41 次修正中，10 次将问题当结论、6 次将问题当前提。T01 与 T02 第二次的两条自我质疑在修正后仍带有同行引用。现行[请求构造](../../src/symposion/agent/turn_request.py)明确把问题节点排除在推理之外。[回应规则](../../src/symposion/mas/communication/response.py)在自我质疑的初次与修正 schema 中设置 `target_refs.maxItems=0`，也提示仅收到主持摘录的作者提出聚焦问题。

这些调整已做离线测试，实际对完成率和提问质量的影响需新批次验证。历史发言和盲评分数保持原样。

## Cost analysis

[配对质量](#quality-improvement) · [成本分析实现](../../src/symposion/evaluation/topology/costs.py) · [测试](../../tests/evaluation/topology/test_topology_costs.py)

### 一场讨论需要多少 tokens？

在 `topology-01` 的 24 场实验中，DeepSeek Flash 发出 517 次模型请求，完成 16 场。输入 1,376,298 tokens，输出 139,733 tokens，共 1,516,031 tokens。以下三个平均数回答不同问题。

| 问题 | 计算 | tokens |
|---|---|---:|
| 每启动一场消耗多少？ | 全部用量 ÷ 24 | 63,168 |
| 完成的场次本身平均消耗多少？ | 1,272,186 ÷ 16 | 79,512 |
| 计入全部失败，为每场完成的讨论付出多少？ | 全部用量 ÷ 16 | 94,752 |

8 场失败消耗 243,845 tokens，占 16.1%。6 场在开场阶段停止，共 124,794。另 2 场在自我质疑阶段失败，共 119,051。后一组的数字包含成功开场和同场另一位作者的用量。摊销结果描述这批任务的实际开销，后续若只重跑失败的发言，成本会不同。

| 拓扑 | 完成 | 每次启动 | 仅完成场次平均 | 失败场次合计 | 含失败的每场完成用量 |
|---|---:|---:|---:|---:|---:|
| Independent | 3/6 | 60,850 | 74,034 | 142,998 | 121,700 |
| Decentralized | 4/6 | 62,596 | 85,026 | 35,475 | 93,895 |
| Centralized | 4/6 | 55,402 | 73,061 | 40,168 | 83,103 |
| Hybrid | 5/6 | 73,824 | 83,548 | 25,204 | 88,588 |

Independent 的单场完成用量比 Hybrid 低，但这批任务中它完成的场次更少，计入失败后的每场完成用量更高。每组仅有 6 次尝试，且有 6 次失败发生在交流之前。各组完成率差异无法直接归因于通信方式。

### 相同题号和重复编号下，开销从哪里来？

全部 24 场按阶段合计为开场 605,851、主持 23,487、第二轮 886,693 tokens。未开始的阶段没有调用。下表进一步限定在四种拓扑都完成的 T01 第一次、T03 两次。每组 3 场，以下用量和耗时均按场平均，命中率按全部输入 tokens 加权。各列独立四舍五入。

| 拓扑 | 开场 | 主持 | 第二轮 | 总计 | 调用次数 | 累计模型秒数 | 输入缓存命中率 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Independent | 29,758 | 0 | 44,276 | 74,034 | 25.0 | 64.52 | 23.2% |
| Decentralized | 26,485 | 0 | 63,469 | 89,954 | 25.0 | 63.06 | 23.3% |
| Centralized | 28,386 | 2,738 | 40,159 | 71,284 | 25.0 | 64.17 | 25.6% |
| Hybrid | 26,221 | 2,423 | 58,250 | 86,895 | 26.7 | 59.90 | 27.3% |

Hybrid 比 Centralized 每场多用 15,611 tokens。按未舍入值拆分，开场少约 2,165，Chair 少约 315，第二轮多 18,091。Chair 自身占两组总量的 2.79% 和 3.84%。第二轮有两个可观察的差异。

- 3 场合计，Hybrid 第二轮调用 41 次，Centralized 调用 35 次。
- Hybrid 第二轮平均每次输入 4,027 tokens，Centralized 为 3,126。3 场输入共多 55,694，输出少 1,421。

上述数据能定位差异发生的阶段。全文可见性、开场、原著检索和修正都会影响请求。历史记录只保留整轮合计，因此无法分离某次重试或某段上下文的精确成本。41 次发言修正中 39 次恢复，相关用量已计入所属阶段。累计模型耗时为各次请求等待时间之和，不含本地处理，也无法代表并发运行时用户的实际等待时间。

### 质量和成本一起看

`quality_comparison` 只在四组、双方两轮均有发言评分时计算。若盲评未完成，其样本可能少于 `matched`。本批两者覆盖相同的 12 场，各组有 6 对发言。质量变化按第二轮减开场计算，评分范围为 0–2。

| 拓扑 | 每场 tokens | 原著支持 Δ | 逻辑 Δ | 提问 Δ |
|---|---:|---:|---:|---:|
| Independent | 74,034 | +0.17 | −0.17 | 0 |
| Decentralized | 89,954 | 0 | −0.17 | +0.33 |
| Centralized | 71,284 | −0.33 | −0.50 | −0.83 |
| Hybrid | 86,895 | 0 | 0 | +0.17 |

Centralized 在这个子集中用量最低，三项平均分都下降。Hybrid 的原著支持和逻辑均分持平。开场满分比例不同，T02 没有完整对照，且 Judge 有已知归属偏差。保留逐维变化，暂不把三项合并为单位 token 收益。

完整对照的单场用量介于 59,291 和 98,655 之间，中位数 82,973。若以 80,000 作为参考线，12 场中有 7 场超过它。历史超线次数不能预测新一批运行的失败次数。后续[同预算实验](controlled-experiments.md#equal-token-budget)在固定开场的通信消融上分别比较了历史回放和逐次扣减。

### 复现与读数

只需辩论记录即可复算成本。追加[同一批次](evaluation.md#recorded-batches-and-new-runs)的盲评数据与评分目录，可核对 transcript 摘要并关联质量。全程离线，无需 API Key。

```sh
symposion evaluate topology-costs --run runs/topology-01

symposion evaluate topology-costs \
  --run runs/topology-01 \
  --dataset runs/topology-dataset-02 \
  --judge runs/topology-judge-02 \
  --output runs/topology-costs-new
```

本次使用 `runs/topology-costs-01`。指定输出时需新目录。省略输出时完整报告写到终端。

- `summary.json` 的 overall 和 by_topology 含 all_attempts、completed、failed、matched 四种口径。每组的 total 包含输入、输出、缓存命中和未命中、请求次数、请求错误与累计模型毫秒数。stages 分列开场、Chair 和第二轮。tokens_per_completion 将全部尝试的开销摊到完成场次上。
- `trials.jsonl` 每行对应一个 transcript。按 probe、iteration、topology 复核完成状态、失败阶段、修正、分阶段用量和作者分数变化。输入排期或用量与原报告不一致时中止。
- 正式 Judge 使用 deepseek-v4-pro，116 次调用共 359,788 tokens。其中 6 次无效输出消耗 23,216，已包含在总数中。Judge 独立列示，未计入辩论组。早期接口试跑另见[盲评记录](evaluation-methodology.md#blind-judge)。
- 如需估算金额，可分别提供 `--rates HIT MISS OUTPUT` 和 `--judge-rates HIT MISS OUTPUT`，依次为每百万缓存命中输入、未命中输入、输出 tokens 的同币种单价。未提供费率、缺少所需用量或没有完成场次时，相应估算或比值为 null。缓存命中仍计入 token 预算。

---

为区分开场差异、消息可见性与预算的影响，下一组实验从[同一对开场](controlled-experiments.md#fixed-openings-and-evidence)开始。
