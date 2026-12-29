# 02.6.2.2 · Evaluation Rubric & Schema

[数据集](49-evaluation-dataset.md) · [评分规则](../src/symposion/evaluation/topology/rubric.py) · [校验测试](../tests/evaluation/topology/test_topology_rubric.py)

## 为什么把评分拆开

设想对方主张「长期疾病有时仍允许快乐超过痛苦」。回应者准确复述了「有时」，随后只重复自己的幸福观。复述可以得 2 分，回应可能只有 0 分。若把两项合并，后续就很难定位问题出在理解还是交锋。

同一次第二轮发言在两个文件中共享 sample_id。contributions 只评本轮论证与提问，interactions 加入当时可见的讨论内容，评交互行为。分析时用 view 与 sample_id 共同定位一份评分。跨轮比较用共同维度，独立组的自我质疑单独报告。

## Rubric v1

| 维度 | 0 分 | 1 分 | 2 分 |
|---|---|---|---|
| 原著支持 groundedness | 核心归因与引文冲突或无依据 | 部分有据，重要推断超出原文 | 引文支持文本主张，解释、应用及局限清楚 |
| 逻辑连贯 logical_coherence | 矛盾、偷换概念或跳步使主要推理失效 | 推理可成立，仍需补充重要前提或理由 | 推理理由连接前提和结论，保留相关条件 |
| 提问质量 question_quality | 缺失、离题或过于宽泛 | 与主题相关，争点含糊 | 问题具体可答，暴露能改变判断的假设或取舍 |
| 复述忠实 faithfulness | 遗漏、颠倒或严重扭曲目标 | 抓住主旨，漏掉限定或混淆命题 | 准确表达可见目标及其条件和不确定性 |
| 实质回应 engagement | 重复自己、偏离目标或任务 | 触及争议，关键质疑或后果悬空 | 用理由检验目标并说明对争议的影响 |
| 自我质疑 self_critique | 重复或改变结论，未检查理由 | 指出弱点，检验或后果说明不足 | 检验脆弱的假设或推理，有理由地保留、收窄或修改结论 |

适用性由样本提供的上下文决定。每份 contributions 有前三项。缺少 question 节点时，程序直接给提问质量 0 分，Judge 只评其余两项。独立组的 interactions 只有 self_critique，其余交互评 faithfulness 和 engagement。不适用的维度省略。评分格式错误会触发校验失败，保留给后续 Judge 流程处理。

## 引用如何定位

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

## 离线预览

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

第一条的 fixed_scores 包含缺失追问的 0 分。第二条要求评复述和回应，可引用的同行目标仅有 peer.p5。[02.6.2.3](51-blind-judge.md) 复用工具的参数 schema，在本地校验模型返回的 JSON。
