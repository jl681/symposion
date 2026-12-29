# 02.6.1 · Topology Evaluation

[项目计划](../plan.md) · [同轮次对照](47-hybrid-debate.md) · [最初的实验设想](mas-experiment.md)

## 一场实验里什么会变化

一场 trial 给 Epictetus 和 Epicurus 同一道题，各自独立开场一次，再各发言一次。第二轮决定了两位作者能读到什么、要完成什么任务。

| 拓扑 | 第二轮任务 | 额外输入 |
| --- | --- | --- |
| independent | 检查自己的假设，尝试反例 | 无 |
| decentralized | 选择对方的论证节点，提出质疑 | 对方完整开场 |
| centralized | 回应指定争点 | Chair 选择的摘录和任务 |
| hybrid | 在同行论证中回应指定争点 | 对方完整开场和 Chair 任务 |

每场重新创建 Session。两位作者都能回看自己的开场，用自己的语料搜索和阅读，每次发言有 6 个动作的预算。两种带 Chair 的拓扑在开场后多一次主持调用。每场都重新生成开场，因此不同组的检索结果、论证质量、第二轮任务和模型调用次数都可能有差异。

[题集](../src/symposion/data/topology_pilot.json)中，T01 沿用德性与终身痛苦的问题，T02 要在朋友与无辜同事的利益之间取舍，T03 要把原著应用到依赖平台流量的现代工作。每类只有一道题，重复运行可以观察同题波动，扩展到同类其他问题还需要更多题目。

## 如何复跑

先预览顺序和总场数。默认每题一次，下面的配置产生 3 × 4 × 2 = 24 场。每组题目与重复编号对应连续的四场。程序轮换每组的起始拓扑，减轻固定运行顺序的影响。

```sh
symposion evaluate topology --repeat 2
```

真实运行需要[导入两位作者的语料](31-philosopher-corpora.md)并[配置模型](configuration.md)。下方命令会消耗 API 额度。为每批结果选择一个空目录。只跑一道题时可追加 `--probes T01`。

```sh
symposion evaluate topology --live --provider deepseek --model deepseek-flash \
  --repeat 2 --output runs/topology-pilot
```

模型请求出错后，程序保存本场结果并暂停。追加 `--resume` 可接着运行缺少文件的场次，包括程序中断时尚未保存的整场。已落盘的失败场次保留在统计中。续跑时沿用相同代码和参数，程序核对题集、顺序、模型、角色、语料摘要、论证版本和步数。开启新一批实验时使用新目录。

## 如何复核一条结果

1. 从 `config.json` 查找题目、模型、语料摘要和排期。
2. 在 `summary.json` 中查看 `by_topology`，再按 `trials` 里的题号和重复编号找到四份 transcript。中途查看时先核对 recorded 和 planned，避免把尚未执行的场次算成失败。
3. 打开例如 `T01-1-hybrid.jsonl`。根据 assignment 的 source_message 和 source_node 找出原命题，再看接收者第二轮的 target_refs 和论证正文。若对方讨论的是快乐的上限，回应只检查了自己的立场，即使引用 ID 正确，也需要在 02.6.2 中记录答非所问。
4. 对照本轮 citations 对应的原文，逐项核对引文能支持哪些判断。开场和第二轮可能读到不同段落。

## 指标怎么读

- **completion_rate** 按四次发言均成功的场数除以已记录场数。开场或主持失败会使第二轮无法执行。planned_turns、attempted_turns 和 answered 分别统计计划、已启动和成功的作者发言。
- **failure_stages** 每场只计第一次失败的阶段。**completion_after_openings** 以双方都成功开场的场次为分母，保留 Chair 和第二轮失败。分母为零时显示 null。两个指标一起读，可以定位失败发生在消息交换之前还是之后。
- **blocks** 按题号和重复编号列出四组都已有记录的对照。all_opened 表示四组开场均成功，all_completed 表示四组都完成了两轮。这些标记方便筛选可供逐场比较的文本。只看完整对照会偏向较易完成的题目，仍需报告全量失败。
- **first_pass_rate** 用首次结构有效次数除以有首次校验结果的发言数。检索阶段提前结束的发言可能没有这一结果。corrections 与 recovered 记录修正次数和修正成功的发言数。
- **llm_calls、input_tokens、output_tokens、llm_ms** 汇总全部调用，含失败和修正。chair 字段是其中的主持开销。llm_ms 累计模型请求耗时。某次用量缺失时，对应总量显示 null。
- 比较成本时同时查看完成率。提前失败的一场可能只执行开场。不同组的时间和用量合计只有在核对场数及失败情况后才可解释。

[批量运行器](../src/symposion/evaluation/topology/pilot.py)复用各拓扑的运行函数。它与 debate 命令共用 [transcript 格式](../src/symposion/mas/persistence/transcript.py)。02.6.2 评估论证和提问质量，02.6.3 用固定开场或固定总预算进一步检验消息可见性的影响。

## 2026-12-23 首批结果

本地批次 `runs/topology-01` 使用 DeepSeek Flash，每题重复两次。Git 不包含这些历史记录。按上方命令复跑时，后续章节的 `--run` 应指向自己的 `runs/topology-pilot`，详见[批次目录对照](evaluation.md#recorded-batches-and-new-runs)。

24 场共调用模型 517 次，输入 1,376,298 tokens，输出 139,733 tokens，API 请求错误为零。所有 76 份成功的论证图均可重新解析，引用 ID 均能在相应语料中定位。

| 拓扑 | 整场完成 | 双方成功开场后的完成数 | 首次结构通过 | 修正成功 | 完整对照每场平均 tokens |
| --- | ---: | ---: | ---: | ---: | ---: |
| Independent | 3/6 | 3/5 | 10/21 | 9/11 | 74,034 |
| Decentralized | 4/6 | 4/4 | 9/18 | 9/9 | 89,954 |
| Centralized | 4/6 | 4/4 | 9/18 | 9/9 | 71,284 |
| Hybrid | 5/6 | 5/5 | 9/21 | 12/12 | 86,895 |

最后一列只取四组都完成的 T01 第一次、T03 两次，按输入加输出计算，含 Chair 和修正。每组只有三场，开场内容也不同。这批样本适合定位成本和失败来源。后续的[盲评](51-blind-judge.md)和[配对分析](52-quality-improvement.md)另行检验论证质量。

- **T01 完成 7/8 场，T02 完成 1/8 场，T03 完成 8/8 场**。T02 的六次开场失败都出在 Epicurus，五次取证步数不足，一次重复检索。手动查询其语料时，BM25 搜索 justice 返回空，just unjust 能找到第 17 节。历史记录只有动作名，实际用词和失败原因之间的联系还需要单独验证。
- **首次通过 37/78**。开场为 22/42，第二轮为 15/36。41 次修正中，10 次把问题当结论，6 次把问题当前提。39 次修正成功。两次最终失败都在第二遍 Independent 自我质疑，T01 的 Epicurus 和 T02 的 Epictetus 在修正后填写了应为空的 target_refs。
- **追问和回应质量**。76 份成功发言中有 75 份含 question 节点。T03 第二遍 Centralized 的 Epictetus 回应缺少该节点。Hybrid 的 10 份回应都引用了指定目标。盲评还需逐条核对回应内容、保留的限定条件和引文支持。
