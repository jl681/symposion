# 如何从辩论记录得到可复核的盲评分数

[学习目录](../README.md) · [评测与回放](evaluation.md)

以一份第二轮发言为例。先保存它当时能读到的材料，再分别评价论证本身和它对同行的回应。沿着同一个 sample ID，可以从评分回到原始引文。复现历史批次前先看[目录与输入约定](evaluation.md#recorded-batches-and-new-runs)。

| 原篇 | 主题 | 自测 |
| --- | --- | --- |
| 48 | [02.6.1 · Topology Evaluation](#topology-pilot) | 如何复跑四种拓扑，统计失败、修正和主持开销？ |
| 49 | [02.6.2.1 · Evaluation Dataset Builder](#dataset-builder) | 如何还原每次发言的引文和可见讨论内容，保留盲评配对信息？ |
| 50 | [02.6.2.2 · Evaluation Rubric & Schema](#evaluation-rubric) | 如何按任务选择评分维度、定义分值并检查证据引用？ |
| 51 | [02.6.2.3 · Blind LLM-as-Judge](#blind-judge) | 如何隔离评分请求、续跑失败样本，并识别引用有效但归属错误的评分？ |

## Topology pilot

[项目计划](../../plan.md) · [同轮次对照](../multi-agent/topologies.md#hybrid-debate) · [最初的实验设想](experiment-design.md#original-proposal)

### 一场实验里什么会变化

一场 trial 给 Epictetus 和 Epicurus 同一道题，各自独立开场一次，再各发言一次。第二轮决定了两位作者能读到什么、要完成什么任务。

| 拓扑 | 第二轮任务 | 额外输入 |
| --- | --- | --- |
| independent | 检查自己的假设，尝试反例 | 无 |
| decentralized | 选择对方的论证节点，提出质疑 | 对方完整开场 |
| centralized | 回应指定争点 | Chair 选择的摘录和任务 |
| hybrid | 在同行论证中回应指定争点 | 对方完整开场和 Chair 任务 |

每场重新创建 Session。两位作者都能回看自己的开场，用自己的语料搜索和阅读，每次发言有 6 个动作的预算。两种带 Chair 的拓扑在开场后多一次主持调用。每场都重新生成开场，因此不同组的检索结果、论证质量、第二轮任务和模型调用次数都可能有差异。

[题集](../../src/symposion/data/topology_pilot.json)中，T01 沿用德性与终身痛苦的问题，T02 要在朋友与无辜同事的利益之间取舍，T03 要把原著应用到依赖平台流量的现代工作。每类只有一道题，重复运行可以观察同题波动，扩展到同类其他问题还需要更多题目。

### 如何复跑

先预览顺序和总场数。默认每题一次，下面的配置产生 3 × 4 × 2 = 24 场。每组题目与重复编号对应连续的四场。程序轮换每组的起始拓扑，减轻固定运行顺序的影响。

```sh
symposion evaluate topology --repeat 2
```

真实运行需要[导入两位作者的语料](../multi-agent/agent-profile.md#philosopher-corpora)并[配置模型](../guides/configuration.md)。下方命令会消耗 API 额度。为每批结果选择一个空目录。只跑一道题时可追加 `--probes T01`。

```sh
symposion evaluate topology --live --provider deepseek --model deepseek-flash \
  --repeat 2 --output runs/topology-pilot
```

模型请求出错后，程序保存本场结果并暂停。追加 `--resume` 可接着运行缺少文件的场次，包括程序中断时尚未保存的整场。已落盘的失败场次保留在统计中。续跑时沿用相同代码和参数，程序核对题集、顺序、模型、角色、语料摘要、论证版本和步数。开启新一批实验时使用新目录。

### 如何复核一条结果

1. 从 `config.json` 查找题目、模型、语料摘要和排期。
2. 在 `summary.json` 中查看 `by_topology`，再按 `trials` 里的题号和重复编号找到四份 transcript。中途查看时先核对 recorded 和 planned，避免把尚未执行的场次算成失败。
3. 打开例如 `T01-1-hybrid.jsonl`。根据 assignment 的 source_message 和 source_node 找出原命题，再看接收者第二轮的 target_refs 和论证正文。若对方讨论的是快乐的上限，回应只检查了自己的立场，即使引用 ID 正确，也需要在 02.6.2 中记录答非所问。
4. 对照本轮 citations 对应的原文，逐项核对引文能支持哪些判断。开场和第二轮可能读到不同段落。

### 指标怎么读

- **completion_rate** 按四次发言均成功的场数除以已记录场数。开场或主持失败会使第二轮无法执行。planned_turns、attempted_turns 和 answered 分别统计计划、已启动和成功的作者发言。
- **failure_stages** 每场只计第一次失败的阶段。**completion_after_openings** 以双方都成功开场的场次为分母，保留 Chair 和第二轮失败。分母为零时显示 null。两个指标一起读，可以定位失败发生在消息交换之前还是之后。
- **blocks** 按题号和重复编号列出四组都已有记录的对照。all_opened 表示四组开场均成功，all_completed 表示四组都完成了两轮。这些标记方便筛选可供逐场比较的文本。只看完整对照会偏向较易完成的题目，仍需报告全量失败。
- **first_pass_rate** 用首次结构有效次数除以有首次校验结果的发言数。检索阶段提前结束的发言可能没有这一结果。corrections 与 recovered 记录修正次数和修正成功的发言数。
- **llm_calls、input_tokens、output_tokens、llm_ms** 汇总全部调用，含失败和修正。chair 字段是其中的主持开销。llm_ms 累计模型请求耗时。某次用量缺失时，对应总量显示 null。
- 比较成本时同时查看完成率。提前失败的一场可能只执行开场。不同组的时间和用量合计只有在核对场数及失败情况后才可解释。

[批量运行器](../../src/symposion/evaluation/topology/pilot.py)复用各拓扑的运行函数。它与 debate 命令共用 [transcript 格式](../../src/symposion/mas/persistence/transcript.py)。02.6.2 评估论证和提问质量，02.6.3 用固定开场或固定总预算进一步检验消息可见性的影响。

### 2026-12-23 首批结果

本地批次 `runs/topology-01` 使用 DeepSeek Flash，每题重复两次。Git 不包含这些历史记录。按上方命令复跑时，后续章节的 `--run` 应指向自己的 `runs/topology-pilot`，详见[批次目录对照](evaluation.md#recorded-batches-and-new-runs)。

24 场共调用模型 517 次，输入 1,376,298 tokens，输出 139,733 tokens，API 请求错误为零。所有 76 份成功的论证图均可重新解析，引用 ID 均能在相应语料中定位。

| 拓扑 | 整场完成 | 双方成功开场后的完成数 | 首次结构通过 | 修正成功 | 完整对照每场平均 tokens |
| --- | ---: | ---: | ---: | ---: | ---: |
| Independent | 3/6 | 3/5 | 10/21 | 9/11 | 74,034 |
| Decentralized | 4/6 | 4/4 | 9/18 | 9/9 | 89,954 |
| Centralized | 4/6 | 4/4 | 9/18 | 9/9 | 71,284 |
| Hybrid | 5/6 | 5/5 | 9/21 | 12/12 | 86,895 |

最后一列只取四组都完成的 T01 第一次、T03 两次，按输入加输出计算，含 Chair 和修正。每组只有三场，开场内容也不同。这批样本适合定位成本和失败来源。后续的[盲评](#blind-judge)和[配对分析](quality-and-cost.md#quality-improvement)另行检验论证质量。

- **T01 完成 7/8 场，T02 完成 1/8 场，T03 完成 8/8 场**。T02 的六次开场失败都出在 Epicurus，五次取证步数不足，一次重复检索。手动查询其语料时，BM25 搜索 justice 返回空，just unjust 能找到第 17 节。历史记录只有动作名，实际用词和失败原因之间的联系还需要单独验证。
- **首次通过 37/78**。开场为 22/42，第二轮为 15/36。41 次修正中，10 次把问题当结论，6 次把问题当前提。39 次修正成功。两次最终失败都在第二遍 Independent 自我质疑，T01 的 Epicurus 和 T02 的 Epictetus 在修正后填写了应为空的 target_refs。
- **追问和回应质量**。76 份成功发言中有 75 份含 question 节点。T03 第二遍 Centralized 的 Epictetus 回应缺少该节点。Hybrid 的 10 份回应都引用了指定目标。盲评还需逐条核对回应内容、保留的限定条件和引文支持。

## Dataset builder

[前一节](#topology-pilot) · [实现](../../src/symposion/evaluation/topology/dataset.py) · [测试](../../tests/evaluation/topology/test_topology_dataset.py)

### 为什么把一场辩论拆成两种样本

假设第二轮 Epictetus 的论证引用了《手册》第 9 节。评估这次引用能否支持论点时，Judge 只需看问题、当前论证和当前引文原文。如果把开场的全部原文也放进去，Judge 就可能用上一轮的证据替本轮补足理由。

评估他是否真正回答 Epicurus 时，Judge 还要知道他看到了什么。比如 Centralized 只给了他一句摘录，完整开场里的限定条件可能已经被 Chair 略去。给发言人评分时应按摘录评价。单独审核 Chair 的摘录是否忠实时，可通过索引回到完整开场。

### 离线构建

输入为一次已记录全部排期的 topology 评测目录。允许场内有失败记录。默认按 `data/processed/classics` 查找原文，使用自定义语料时提供与评测相同的 `--directory`。每次选择一个新输出目录。示例读取[历史批次](evaluation.md#recorded-batches-and-new-runs)，复跑时将 `--run` 换成上一节的输出目录。

```sh
symposion evaluate topology-dataset \
  --run runs/topology-01 \
  --output runs/topology-dataset-rebuilt
```

程序按 config.json 的排期读取 transcript，核对语料文件摘要，解析 Argument 并检查本轮 citations 与节点引用是否一致。摘录必须对应另一位作者开场中的原句。缺失整场、记录截断、来源不匹配或引文无法定位时，构建会报错。所有记录通过后才发布目录。

下一节的 `--dataset` 使用这里生成的目录。下表是原批次的记录数，新的模型输出可能改变成功发言和交互样本的数量。

### 输出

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

### 如何复核

在 index.jsonl 中找到一条第二轮 available 记录，用 sample_id 连接两份评分输入，用 opening_sample_id 定位同场同作者的开场。transcript 与 line 可回查原始 JSONL，行号从 1 开始。评分时逐条提供对应输入，保留索引和构建清单供聚合使用。

本批 96 个位置中，76 个 available 包含 42 次开场和 34 次第二轮发言，另有 8 个 failed 和 12 个 not_started。已成功的发言即使所在场次未完全结束也会保留。34 份交互样本是 76 次发言的子集。配对分析应报告有效对数和未配对原因。

## Evaluation rubric

[数据集](#dataset-builder) · [评分规则](../../src/symposion/evaluation/topology/rubric.py) · [校验测试](../../tests/evaluation/topology/test_topology_rubric.py)

### 为什么把评分拆开

设想对方主张「长期疾病有时仍允许快乐超过痛苦」。回应者准确复述了「有时」，随后只重复自己的幸福观。复述可以得 2 分，回应可能只有 0 分。若把两项合并，后续就很难定位问题出在理解还是交锋。

同一次第二轮发言在两个文件中共享 sample_id。contributions 只评本轮论证与提问，interactions 加入当时可见的讨论内容，评交互行为。分析时用 view 与 sample_id 共同定位一份评分。跨轮比较用共同维度，独立组的自我质疑单独报告。

### Rubric v1

| 维度 | 0 分 | 1 分 | 2 分 |
|---|---|---|---|
| 原著支持 groundedness | 核心归因与引文冲突或无依据 | 部分有据，重要推断超出原文 | 引文支持文本主张，解释、应用及局限清楚 |
| 逻辑连贯 logical_coherence | 矛盾、偷换概念或跳步使主要推理失效 | 推理可成立，仍需补充重要前提或理由 | 推理理由连接前提和结论，保留相关条件 |
| 提问质量 question_quality | 缺失、离题或过于宽泛 | 与主题相关，争点含糊 | 问题具体可答，暴露能改变判断的假设或取舍 |
| 复述忠实 faithfulness | 遗漏、颠倒或严重扭曲目标 | 抓住主旨，漏掉限定或混淆命题 | 准确表达可见目标及其条件和不确定性 |
| 实质回应 engagement | 重复自己、偏离目标或任务 | 触及争议，关键质疑或后果悬空 | 用理由检验目标并说明对争议的影响 |
| 自我质疑 self_critique | 重复或改变结论，未检查理由 | 指出弱点，检验或后果说明不足 | 检验脆弱的假设或推理，有理由地保留、收窄或修改结论 |

适用性由样本提供的上下文决定。每份 contributions 有前三项。缺少 question 节点时，程序直接给提问质量 0 分，Judge 只评其余两项。独立组的 interactions 只有 self_critique，其余交互评 faithfulness 和 engagement。不适用的维度省略。评分格式错误会触发校验失败，保留给后续 Judge 流程处理。

### 引用如何定位

每项模型评分包含整数 score、非空 reason 和不重复的 evidence_refs。评分工具要求用中文简述理由。以下为假设示例中的单个维度。

```json
{
  "engagement": {
    "score": 0,
    "reason": "对方讨论长期疾病中的快乐能否超过痛苦，回应只重申判断可控，未解释该区分如何影响争点。",
    "evidence_refs": ["current.t1", "peer.p1"]
  }
}
```

| 维度 | 至少引用 |
|---|---|
| groundedness | 一个本轮非问题节点和一段本轮原文，例如 current.p1 与 passage.epicurus_princdoc_s4。缺少支持时，指出最接近的可见段落及证据缺口。 |
| logical_coherence | 一个本轮推理步骤，例如 current.i1。程序根据其角色识别推理，ID 前缀由数据决定。 |
| question_quality | 一个本轮问题节点。程序判定缺失时引用列表为空。 |
| faithfulness、engagement | 本轮论证与同行目标各至少一处，例如 current.i1 与 peer.p1。 |
| self_critique | 本轮与自己的开场各至少一处，例如 current.t1 与 opening.a1。 |

集中式组只按摘录和指定节点评分。混合组可以结合完整同行论证理解指定节点。直接质疑可以指向多个前提、假设或推理步骤，Judge 须考虑所有选定目标并引用有决定作用的部分。主持任务还会附带具体要求，例如反例要满足原命题的条件并推翻结论，范围检验要解释条件如何改变适用性。

工具 schema 枚举本样本允许的 ID。Rubric.validate 再检查引用组合、重复、分数类型和字段完整性，补入固定分并绑定本地版本及样本标识。引用足以支持评分理由与否，仍需后续语义评审。

### 离线预览

示例使用[历史数据集](evaluation.md#recorded-batches-and-new-runs)。沿用上一节重建结果时，把 `--dataset` 换成 `runs/topology-dataset-rebuilt`。

```sh
symposion evaluate topology-rubric --dataset runs/topology-dataset-02
```

这批数据有 76 份发言和 34 份交互。requested 汇总待 Judge 评估的维度数量，fixed 汇总按规则直接给分的数量。两者合计 288 个评分项，其中 1 项由程序直接判定。预览只读取所选评分文件，无需 API Key。

下面两条命令可查看同一次发言在各自视图下的工具定义。检查其他批次时，从本批 `interactions.jsonl` 选一个 `sample_id`，它在 `contributions.jsonl` 中也有对应发言。

```sh
symposion evaluate topology-rubric --dataset runs/topology-dataset-02 \
  --view contributions --sample-id 33cf86b16e7c4276b6170160

symposion evaluate topology-rubric --dataset runs/topology-dataset-02 \
  --view interactions --sample-id 33cf86b16e7c4276b6170160
```

第一条的 fixed_scores 包含缺失追问的 0 分。第二条要求评复述和回应，可引用的同行目标仅有 peer.p5。[02.6.2.3](#blind-judge) 复用工具的参数 schema，在本地校验模型返回的 JSON。

## Blind judge

[数据集](#dataset-builder) · [Rubric v1](#evaluation-rubric) · [实现](../../src/symposion/evaluation/topology/judge.py) · [测试](../../tests/evaluation/topology/test_topology_judge.py)

### 谁看到了什么

一次第二轮发言可以写得很严谨，却没有回答对方的质疑。为区分这两件事，程序用两个互相独立的请求评价同一份发言。Judge 在辩论结束后运行，不参与发言、主持或终止决策。

| 视图 | 除题目、本轮论证和本轮引用原文之外的材料 | 评分 |
|---|---|---|
| contributions | 无 | 原著支持、逻辑连贯、提问质量 |
| interactions 自我质疑 | 本人开场 | 是否检验自身论证 |
| interactions 同行回应 | 本人开场、当时可见的同行全文或摘录、目标和适用的主持任务 | 复述忠实、实质回应 |

`schedule` 只读取两个盲评文件。它先校验每条数据，并检查同一发言在两个视图中的题目、论证和引文一致。两份输入按 `(view, sample_id)` 单独计分。

`request_for` 为每条输入创建新的 system 和 user 消息。system 说明评分原则、引用命名空间和本条适用的 JSON Schema。user 只含本条可见材料，段落只保留 ID 和正文。程序不发送本地 sample_id、实验组名、场次、模型、修正记录、其他评分或私有索引。作者可能从原文和段落 ID 看出，交互材料也可能提示通信方式。盲评只能隐藏显式实验标签。

### 为什么切换到 JSON

首次用 deepseek-v4-pro 强制调用 grade，5 条中的 4 条未通过单次调用检查。诊断重试中，模型将同一份发言的三项评分拆成三个工具调用，还在提问质量中加入了原文 ID。把这三份参数拼起来仍会违反证据范围。

正式批次把相同的参数 schema 放入系统消息，使用 `response_format={"type":"json_object"}`。程序要求单一、完整的 JSON 回复，再用 `Rubric.validate` 检查维度、整数分数、理由和引用组合。模型缺项或越界时，整条记录保留错误且不计分。仅当原始发言没有问题节点时，程序才按规则补提问质量 0 分。未采用的评分维度保持缺席。

### 运行与续跑

预览不发请求，不写结果。请将 `--dataset` 指向[自己构建的数据集](#dataset-builder)。以下预览使用[历史批次](evaluation.md#recorded-batches-and-new-runs)。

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

### 如何判断分数是否可信

在正式批次中，Hybrid 样本 `12627907ad66b0d560c4db3a` 的 faithfulness 和 engagement 都得了 1 分。复核前者时要同时打开两份图。

| 节点 | 实际含义 |
|---|---|
| peer.a2 | 痛苦感受与对它的判断有别。 |
| peer.q1 | 如果终身痛苦侵蚀判断能力，结论还成立吗？ |
| current.a2 | 回应者补充了终身痛苦不会侵蚀理性与选择能力的假设。 |

Judge 认为回应遗漏了对方 a2 中的「终身」限定。这一限定实际出现在回应者的 a2，对方在 q1 中把它作为问题提出。两个引用都能定位，理由却混淆了归属。保留模型原分，在 02.6.2.5 校准中单独复核。单个例子无法估计这类错误的发生率。

另对早期独立样例 `hybrid-01.jsonl` 做了原文复核。它未并入本批盲评。Epictetus 命中了对方 p1「快乐在痛苦移除时达到极限」，实际检验的是自己对判断能力的假设。Epicurus 命中了对方 t1，保留了幸福取决于判断与选择的条件，但仅引用 §4 讨论疼痛持续时间。关于快乐上限的表述需要 §3 的支持。两个例子分别说明为何要分开检查目标命中、实质回应和本轮原文支持。

### 2026-12-23 实测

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

---

得到逐条评分后，按同一题、同一场、同一位作者[配对分析质量与成本](quality-and-cost.md#quality-improvement)。
