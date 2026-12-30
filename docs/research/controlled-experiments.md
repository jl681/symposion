# 控制开场、通信条件与 Token 预算

[学习目录](../README.md) · [评测与回放](evaluation.md)

先让四种拓扑共享开场和原文，再让涉及主持的条件复用指派，最后给每场相同额度。每一步都改变了可回答的研究问题。对照[原始批次](quality-and-cost.md#quality-improvement)时，单独报告完成率与可配对的样本数。

| 原篇 | 主题 | 自测 |
| --- | --- | --- |
| 54 | [02.6.3.2 · Fixed Opening & Evidence](#fixed-openings-and-evidence) | 如何跨拓扑复用一对开场和各自的原文，同时隔离收件箱和盲评？ |
| 55 | [02.6.3.3 · Communication Ablation](#communication-ablation) | 共享一次主持指派后，怎样分别比较全文可见性与自主选题？ |
| 56 | [02.6.3.4 · Equal Budget Evaluation](#equal-token-budget) | 每场可用的 token 相同时，哪些辩论能交付，哪些成绩可以比较？ |

## Fixed openings and evidence

[成本分析](quality-and-cost.md#cost-analysis) · [固定输入](../../src/symposion/evaluation/topology/fixed.py) · [调度](../../src/symposion/mas/runtime.py) · [测试](../../tests/evaluation/topology/test_topology_fixed.py)

### 为什么要固定两项输入

旧实验中，四种拓扑分别检索原著、生成开场。T02 的 8 场有 6 场在开场失败，双方还没交流。即使都成功，开场论证、论证强弱和第二轮能看到的原文也可能不同。

现在比较的问题是，给定同一对开场和各自同一组原文，改变交流方式后，第二轮的论证质量和成本如何变化？自主检索的端到端表现仍由原基线衡量。

### 如何确定共同起点

1. 按题号和重复编号分组。只读取原排期内各 transcript 的前两行。选择按排期第一对双方均成功的开场，保留同场配对。后续轮次的成败和盲评分数均不参与选择。
2. 原样保留两份 StructuredAnswer，包括论证节点、推理和引用顺序。第二轮向每位作者提供自己开场引用过的全部原文，按首次引用顺序去重。历史记录没有完整的已读未引用段落，选用引文是可复现的限制，可能缩小反驳空间。
3. 记录所有开场失败，包括已经选出完整开场之后的失败。某组没有完整开场时保留空缺，涉及该组的运行在模型请求前停止。损坏的输入直接报错。
4. manifest.json 包含原排期来源文件名、两行开场的摘要、原开场用量、论证、原文、模型、角色、语料摘要和整份输入的 SHA-256。每次运行先校验所选组和本地语料。SHA-256 用于检测内容变化。

从 topology-01 得到以下 6 组。表中数字是各自原著的段落编号，来源列仅供审计，模型看不到该标签。

| 题目 | 重复 | 开场来源 | Epictetus | Epicurus |
|---|---:|---|---|---|
| T01 | 1 | Independent | 1, 5, 2, 19 | 4 |
| T01 | 2 | Hybrid | 1, 10 | 3, 4 |
| T02 | 1 | Hybrid | 1, 5, 9 | 5, 20 |
| T02 | 2 | Independent | 1, 5, 9 | 5 |
| T03 | 1 | Centralized | 1, 16 | 6, 7, 3 |
| T03 | 2 | Decentralized | 1, 5 | 7, 11, 6 |

### 一场固定输入实验

例如 T02 第一次的开场来自 Hybrid。运行 Independent 时，两个全新的 Session 分别恢复自己的 Turn，各自私下检验论证。运行 Centralized 时，调度器把这两份开场交给 Chair，作者只收到指派和摘录。Decentralized 收到完整同行开场，Hybrid 同时收到完整同行开场和指派。原实验里的收件箱、旧指派和第二轮答案均不重放。

四组中 Epictetus 都能使用《手册》第 1、5、9 节。Epicurus 都能使用《主要准则》第 5、20 条。AgentContext 只携带当前作者的段落 ID。运行时从该作者的 Corpus 读取原文，写入 State.observations。模型只可调用 answer，修正时继续使用同一证据。允许选择其中一部分引用。同行发言仍属于讨论材料。

### 复现固定开场实验

生成固定输入和预览均可离线完成。将 `--run` 指向[自主检索基线](evaluation-methodology.md#topology-pilot)，选择新输出目录。已有 `runs/topology-fixed-01` 时直接执行第二条。两步都要能读取原批次对应的语料，自定义路径用 `--directory` 指定。

```sh
symposion evaluate topology-freeze \
  --run runs/topology-01 \
  --output runs/topology-fixed-01

symposion evaluate topology --fixed-inputs runs/topology-fixed-01
```

真实运行会消耗 API 额度。可用 --probes T02 只选一题，--repeat 1 只取第一次。省略时使用清单中的全部题目和重复次数。续跑在同一命令末尾加 --resume，保留已记录的失败。

```sh
symposion evaluate topology \
  --fixed-inputs runs/topology-fixed-01 \
  --provider deepseek --model deepseek-flash \
  --live --output runs/topology-replay-01
```

省略 --fixed-inputs 可继续运行自主检索基线。两种模式使用不同输出目录。

### 如何解读结果

- **完成率**。开场来自历史成功样本，replayed_turns 单列，attempted_turns 和 answered 仅统计新发言。固定组的完成率以已有完整开场为条件。不能从中推断 T02 的开场检索已经改善。
- **成本**。复用开场的本轮调用与 token 用量为零。topology-costs 单列 source_openings_excluded，6 组选中开场的历史用量为 68 次调用、145,313 tokens。新请求中再次传递历史和原文的输入开销仍照常统计。
- **盲评**。同题同次同作者的开场在四组中共享一个样本 ID 和一次评分。所有第二轮均成功时，96 条发言记录对应 12 份开场、48 份回应和 48 份交互，共 108 个评分任务。保留每场的索引和配对关系。
- **验证范围**。本节使用上述 6 组真实开场和模拟模型输出，核对了 24 场中的 48 份作者请求与 12 份主持请求及续跑。这里的核对只覆盖执行流程。
- **剩余变量**。Centralized 和 Hybrid 仍分别请求 Chair，第二轮任务要求也存在差别。后续[通信消融](#communication-ablation)统一了指派与回应要求，并对真实生成的回应做了盲评。

## Communication ablation

[固定输入](#fixed-openings-and-evidence) · [实验控制与配对](../../src/symposion/evaluation/topology/ablation.py) · [请求构造](../../src/symposion/agent/turn_request.py) · [测试](../../tests/evaluation/topology/test_topology_ablation.py)

### 一次只改变一个条件

上一版即使锁定开场和原文，仍有两个问题。Centralized 与 Hybrid 各自请求 Chair，可能拿到不同的争点。Decentralized 要求反驳，其他组却可以限定甚至保留对方的主张。这样就难以区分信息量、争点选择和任务要求的影响。

这次沿用 T01、T02、T03 各两组固定开场，统一检验一条前提或假设在什么条件下成立。每位作者只能引用自己的固定原文，以结构化论证回应，并提出恰好一个追问。每次发言允许一次结构修正。修正时仍使用同一组原文和争点约束。

| 组别 | 能看见的同行内容 | 谁选择争点 | 实验用途 |
|---|---|---|---|
| Independent | 无 | 作者检视自己的论证 | 私下自评基线 |
| Decentralized | 完整开场论证图 | 作者在回应时自选 | 自主选择 |
| Centralized | 指定节点的逐字摘录 | Chair | 仅摘录 |
| Hybrid | 完整开场论证图 | 同一个 Chair 指派 | 两项比较的共同参照 |

- **可见性**用 Hybrid 减 Centralized。双方接到同一个节点 ID 与 scope 问题。请求只在完整论证图和单个节点摘录之间切换。
- **选题策略**用 Hybrid 减 Decentralized。两者看到相同的同行论证图。前者收到指定节点，后者可以从同一候选集合中选择一个节点。两种策略可能选中同一项，因此同时记录选题重合次数。

为对齐两组能选择的内容，候选仅限 premise 和 assumption。所有同行回应都提交一个 target_refs，私下自评提交空列表。旧 transcript 中 Decentralized 的第二轮仍以 objection 标记路由。受控实验传给模型的三个同行任务都标为 response，使用同一份指令。默认辩论和不带消融开关的固定输入实验保持各自行为。

### 怎样避免第二次指派

每组第一场需要 Chair 的实验把决策保存到对应的 `<题号>-<重复编号>-assignment.json` 文件，例如 `T01-1-assignment.json`。恢复任务时按开场摘要校验，重新从原始节点核对摘录。不把 Chair 的分析理由送给作者。指派失败也持久化，两个需要指派的条件同时缺失，不能重新抽一次来挑选成功样本。

- 真实消耗按每组一次 Chair 计费。原始账目把费用记在先运行的那一场，另一场记录复用。
- 比较独立运行每种策略的开销时，用 standalone_mean_tokens。两个需要 Chair 的条件各包含完整指派开销。将这两项相加会重复计算。开场的历史生成成本仍然单列。
- 盲评不提供组名、运行顺序、选择者或 Chair 理由。全文组使用相同的评分字段。摘录组的复述忠实度只针对可见限定条件，不能据此判断作者是否保留了不可见的上下文。
- 以题号、重复编号和作者为单位逐维配对。报告两边都有效的样本数、均分差及高、平、低次数。独立组只评分自我质疑和共同维度。分数范围为 0–2。每个问题只有两组开场，同场两位作者也共享题目和材料，不能把所有观察当作独立实验。

### 复现通信消融

以下命令以[冻结的 6 组开场](#fixed-openings-and-evidence)为起点，输出使用新目录。辩论和盲评分别消耗模型额度。两条命令都可以去掉 `--live` 预览。中断后给相应的模型命令追加 `--resume`。辩论保留失败场次，盲评续跑会跳过已通过校验的记录。

```sh
symposion evaluate topology --fixed-inputs runs/topology-fixed-01 \
  --communication-ablation --provider deepseek --model deepseek-flash \
  --live --output runs/topology-ablation-01
```

辩论排期完成后，离线构建评分样本。

```sh
symposion evaluate topology-dataset --run runs/topology-ablation-01 \
  --output runs/ablation-dataset-01
```

需要新评分时，运行付费盲评。

```sh
symposion evaluate topology-judge --dataset runs/ablation-dataset-01 \
  --judge-model deepseek-v4-pro --live --workers 8 --output runs/ablation-judge-01
```

已有三份配套记录时，可直接离线分析质量和成本。

```sh
symposion evaluate topology-quality --run runs/topology-ablation-01 \
  --dataset runs/ablation-dataset-01 --judge runs/ablation-judge-01 \
  --output runs/ablation-quality-01

symposion evaluate topology-costs --run runs/topology-ablation-01 \
  --dataset runs/ablation-dataset-01 --judge runs/ablation-judge-01 \
  --output runs/ablation-costs-01
```

质量报告的 contrasts.visibility 和 contrasts.selection 各自包含全批与按题分组的结果。pairs.jsonl 保留逐位作者的目标、成绩与缺失原因。成本报告的 shared_chair 列出本批主持总开销。

### 2026-12-23 · DeepSeek Flash 实测

24 场中 23 场完整完成，第二轮成功发言 47/48。6 组开场共生成 6 份主持指派。核对两种送达方式时，两位作者各自收到相同的指定目标和 scope 问题。自主选择与主持指派在 T01、T02 各有 3/4 次重合，在 T03 为 0/4，合计 6/12。重合按同一题、同一次、同一位作者面对的同一份同行开场计算。

| 组别 | 完成场次 | 首次通过的回应 | 修正成功 / 尝试 | 每场第二轮 tokens | 每场独立运行 tokens |
|---|---:|---:|---:|---:|---:|
| Independent | 6/6 | 6/12 | 6/6 | 11,907 | 11,907 |
| Decentralized | 6/6 | 5/12 | 7/7 | 15,235 | 15,235 |
| Centralized | 5/6 | 7/12 | 4/5 | 11,625 | 14,378 |
| Hybrid | 6/6 | 9/12 | 3/3 | 12,222 | 14,976 |

按每组全部 6 场计算，含失败消耗，数字独立四舍五入。Flash 实际调用 75 次，包括 48 次作者初答、21 次修正和 6 次 Chair 指派。输入 243,665、输出 78,785，共 322,450 tokens，其中 Chair 占 16,519。复用开场的历史生成用量 145,313 另计。Hybrid 虽增加主持开销，但比 Decentralized 少 4 次修正，本批独立运行均值很接近。不能将均值差解释为稳定的节省。

**结构复测**。21 次初答错误中，19 次涉及论证图，2 次涉及追问数量。未发现自评错误引用同行或问题节点进入推理的显式报错。唯一失败是 T03 第二次 Centralized 的 Epicurus，首次有节点未支撑论题，修正后未满足恰好一个追问的约束。错误记录无法区分缺少追问和存在多个追问。保留失败，未追加第三次回答。

**T02** 的 8 场均完成。它使用两组历史成功开场，无法据此判断自主检索失败率是否下降。第二轮的 16 次发言中 10 次经过修正才通过。后续分析需要考虑结构修正同时影响成本和内容。

### DeepSeek Pro 盲评与配对结果

本批没有观察到全文或主持指派在各维度上一致占优。每项 0–2 分。下表给出第二轮分数的配对均差，括号内依次为 Hybrid 更高、持平、更低的次数。每对使用同一位作者的同一份开场，所以比较第二轮得分与比较相对开场的变化在共同维度上等价。

| 维度 | 全文 − 摘录，固定 Chair 指派，11 对 | 指派 − 自选，固定全文，12 对 |
|---|---:|---:|
| 原著支持 | +0.18（4 / 5 / 2） | −0.08（2 / 7 / 3） |
| 逻辑连贯 | 0.00（2 / 7 / 2） | −0.08（2 / 7 / 3） |
| 追问质量 | +0.18（2 / 9 / 0） | 0.00（0 / 12 / 0） |
| 复述忠实度 | −0.36（0 / 7 / 4） | −0.17（2 / 7 / 3） |
| 回应针对性 | −0.09（3 / 3 / 5） | −0.08（3 / 5 / 4） |

**同行上下文的作用随题目变化。** 同一指派下，全文组在 T02 的回应针对性平均高 0.75 分，在 T03 低 1 分。T03 仅有 3 对有效回应，三对的复述忠实度也都低 1 分。摘录与全文给 Judge 提供的条件不同，全文还可能暴露更多需要保留的限定条件。不能据此推断删掉上下文就会改善理解。

| 题目 | 全文 − 摘录，忠实度 / 针对性 | 指派 − 自选，忠实度 / 针对性 |
|---|---:|---:|
| T01 德性与痛苦 | 0.00 / −0.25 | +0.50 / 0.00 |
| T02 诚实与忠诚 | −0.25 / +0.75 | −0.25 / +0.25 |
| T03 关注度与收入 | −1.00 / −1.00 | −0.75 / −0.50 |

**私下自评也能改善逻辑。** 在四组都完整的 5 个区组中，每组 10 个作者配对的逻辑连贯均分都比开场高 0.30。三个同行组的回应针对性均为 1.20。Independent 自我质疑均分 1.50，使用独立量表。这个对照提醒我们，第二轮提升可能来自再次审视自己的论证。

#### 评分可信度与成本

12 份去重开场和 47 份回应产生 59 项发言评分，另有 47 项互动评分。一次回应失败少了两项。deepseek-v4-pro 的 106 项均通过结构与证据 ID 校验。120 次尝试中有 13 次校验失败、1 次 DNS 失败。119 次返回用量的请求合计输入 381,238、输出 28,983，共 410,221 tokens。成本报告在 reported_usage 单列已知用量，含失败的总用量保留为空。与 Flash 合计已报告 732,671 tokens，未计历史开场。

**发现一次节点归属错误。** T02 第二次 Hybrid 的 Epicurus（ff551491674967d12578813f）中，peer.a1 讨论失业和受罚是否属于可控结果，current.a1 假设失业的损失可以承受和修复。Judge 把后者说成对方的假设。两个 ID 都合法，校验无法发现语义错配。保留原始评分，列入 02.6.2.5 人工校准。作为敏感性检查，仅排除这对互动评分，全文相对摘录的忠实度差为 −0.30，针对性差为 −0.20（10 对）。指派相对自选的两项差值为 −0.09 和 0.00（11 对）。样本量和评分误差都限制了结论。

## Equal token budget

[通信消融](#communication-ablation) · [用量计量](../../src/symposion/instrumentation.py) · [批量运行](../../src/symposion/evaluation/topology/pilot.py) · [预算报告](../../src/symposion/evaluation/topology/budget.py)

### 研究问题

给每种拓扑相同的 token 额度，有多少场能完整交付两位作者的回应？在都能交付的题目上，哪种交流方式更能改善论证？前一个问题决定后一个问题的可比范围。

02.6.3.3 的 24 场按独立运行口径计算，单场中位数为 38,699 tokens。实测前按 5,000 向上取整到 40,000，另用历史数据检查相邻的 35,000 和 45,000 两档。历史数据参与选预算，回放只用于检查覆盖率的敏感性。真实复测沿用同样的 3 道题和 6 对开场，重新生成指派与回应。

### 如何计量

- 每场独立计入两份冻结开场的历史输入与输出、适用的完整 Chair 指派、两位作者的初答和修正。输入包含重复上下文与缓存命中。一个 token 计一个单位，费用和时延另计。
- 每组开场仅实际请求一次 Chair。复用指派时仍扣同等预算。历史开场与重复指派不重复计入新增用量。Judge 单列。
- 每次发送前检查余额，返回后按提供方报告的实际用量扣减。恰好用完时接受本次输出。超限时保留消耗、丢弃这次输出，禁止后续请求。用量缺失时停止并记录未知。这个规则限制能用于辩论的输出，最后一次请求仍可能产生超额费用。
- 历史回放按整场已知成本判断能否交付。旧记录没有逐次用量，无法重建提前停止所节省的费用。实际停止过的记录只能按原预算评估。
- 盲评覆盖所有有效发言。预算报告仅纳入两位都完成且符合预算的整场，失败场次仍在完成率分母中。四组共同对照要求同题、同次四场均完成。两两比较只要求涉及的两场都完成，按作者配对，缺失分数不填零。

### 2026-12-23 · DeepSeek Flash

| 每组 6 场 | 回放 35,000 | 回放 40,000 | 回放 45,000 | 实测 40,000 | 实测超限 | 实测独立运行均值 |
|---|---:|---:|---:|---:|---:|---:|
| Independent | 3 | 4 | 6 | 3 | 3 | 36,695 |
| Decentralized | 3 | 3 | 5 | 4 | 2 | 37,652 |
| Centralized | 1 | 2 | 5 | 2 | 3 | 38,170 |
| Hybrid | 2 | 3 | 5 | 2 | 4 | 40,202 |
| 合计完成 | 9 | 12 | 21 | 11 | 12 | — |

**题目影响很大。** T01、T02、T03 实测分别完成 4/8、1/8、6/8。T02 第一次的开场已用 30,867，后续仅余 9,133 tokens，四组全部超限。T01 第二次 Centralized 在修正后仍不满足恰好一个追问的要求，是唯一的非预算失败。

**发言顺序值得进一步控制。** 两人顺序固定，共用余额。12 次超限中，11 次发生在后发言的 Epicurus，另一次发生在 Epictetus 修正时，随后 Epicurus 无法发出请求。角色和顺序同时变化，无法把差异归因于作者。后续可在相同输入下交换顺序。

**用量核对。** 本批共 74 次 Flash 请求，47 次初答消耗 212,824 tokens，21 次修正消耗 89,377，6 次 Chair 指派消耗 16,429。合计新增 318,630 tokens。超出接受上限的部分合计 24,690，已经包含在消耗中。复用的 6 对开场历史成本合计 145,313，未再次发送生成请求。

### 盲评与可比范围

deepseek-v4-pro 对 12 份去重开场和 34 份有效回应给出 46 项发言评分，另有 34 项互动评分。共 85 次请求，5 次未通过引用校验，续跑后 80 项均有效。输入 273,744、输出 20,421，共 294,165 tokens。加上 Flash，本次新增 612,795 tokens。评分通过结构校验仍可能存在语义归属错误。

34 份回应中，12 份来自未完成的辩论。预算内的 11 场提供 22 份可比较回应。只有 T03 第一次四组都完成。四组共同对照限于这一题的两位作者，以下是第二轮相对开场的均分变化（0–2 分）。

| 组别 | 原著支持 | 逻辑连贯 | 追问质量 |
|---|---:|---:|---:|
| Independent | +0.50 | 0.00 | 0.00 |
| Decentralized | 0.00 | −0.50 | 0.00 |
| Centralized | 0.00 | −0.50 | −0.50 |
| Hybrid | 0.00 | −0.50 | −0.50 |

**两两对照**沿用 02.6.3.3 的方向，正值表示 Hybrid 分数较高。可见性比较仅剩 2 个作者配对，Hybrid 相对 Centralized 的复述忠实度低 0.50、回应针对性低 1.00。选题策略比较有 4 个作者配对，Hybrid 相对 Decentralized 的两项分数分别高 0.25、0.50。样本构成不同，不能把两列相加或据此排出稳定名次。

**结论**。在这个额度下，Decentralized 完成场次最多。其余结构仍有可用回应，但完整对照不足，无法判定哪种结构最能提高质量。历史回放从 40,000 增至 45,000 时，完整对照从 2 组增至 4 组。扩大覆盖率的后续实验可以先验证这一档，同时轮换作者顺序。新一批采用重新生成的回答和指派，不能将两批差异全部归因于预算。

### 复现等预算对照

历史回放只读[通信消融](#communication-ablation)的记录和评分。只看预算覆盖率时可同时省略 `--dataset` 和 `--judge`。以下命令首次运行时使用新的输出目录。

```sh
symposion evaluate topology-budget --run runs/topology-ablation-01 \
  --budgets 35000 40000 45000 --dataset runs/ablation-dataset-01 \
  --judge runs/ablation-judge-01 --output runs/budget-replay-01
```

真实复测沿用冻结输入。去掉 `--live` 可预览剩余额度。含 `--live` 的两条命令会消耗 API 额度。中断后对相应命令添加 `--resume`，保持原目录与预算。已记录的超限场次不会重新生成。不同题次可并行，同一题次的四种策略保持原定顺序。

```sh
symposion evaluate topology --fixed-inputs runs/topology-fixed-01 \
  --communication-ablation --token-budget 40000 --workers 6 \
  --provider deepseek --model deepseek-flash --live --output runs/topology-budget-01
```

离线构建这批回答的盲评样本。

```sh
symposion evaluate topology-dataset --run runs/topology-budget-01 \
  --output runs/budget-dataset-01
```

如需比较质量，单独运行付费盲评。

```sh
symposion evaluate topology-judge --dataset runs/budget-dataset-01 \
  --judge-model deepseek-v4-pro --live --workers 8 --output runs/budget-judge-01
```

离线复核逐次扣减结果。此处额度已经记录在本批配置中，省略 `--budgets`。

```sh
symposion evaluate topology-budget --run runs/topology-budget-01 \
  --dataset runs/budget-dataset-01 --judge runs/budget-judge-01 \
  --output runs/budget-analysis-01
```

预算分析的 summary.json 按额度列出完成率、超额用量、四组对照与两两分差。trials.jsonl 逐场列出历史开场用量、独立运行用量与新增用量。使用同样的 `--run`、`--dataset` 和 `--judge` 运行 [topology-costs](quality-and-cost.md#cost-analysis) 可查看各阶段用量和评分成本，运行 [topology-quality](quality-and-cost.md#quality-improvement) 可追踪未完成场次内的单条回应。

---

查看[实验回放](evaluation.md#debate-replay-ui)，把分数、发言和用量放回同一场讨论中复核。
