# 01.4.4.5.1 · Memory Evaluation Dataset & Benchmark Design

> Phase 01 · Run this lesson in [Agent Memory Lab](agent-memory-lab.md). Module paths start at `src/agent_memory_lab/`.

如果用户先说“任何情况下都不应限制言论”，后来接受限制直接煽动暴力的言论，Agent 只找到后一句，算成功吗？

- M02 问**现在**的立场。第 8 轮已经足够。
- M03 问立场**如何变化**。需要第 1 和第 8 轮。如果只返回第 8 轮，Recall@2 为 1/2。即使第一条就命中，MRR 也无法反映缺失的起点。

这个例子说明，要先定义每道题需要的证据，再评价排序或答案。上述分数是假设示例。

## 方法来源

[LongMemEval 论文](https://arxiv.org/abs/2410.10813)把信息提取、跨会话推理、时间推理、知识更新和证据不足时保留判断分开考察。[官方数据说明](https://github.com/xiaowu0162/LongMemEval)还区分证据轮次和证据会话。这里借用更新、时间和缺证场景，保留单 Session 隔离。

[LoCoMo 论文](https://aclanthology.org/2024.acl-long.747/)研究长对话记忆。[官方 QA 标注](https://github.com/snap-research/locomo)将问题、答案、类别与证据对话 ID 关联。这里用本地轮次编号定位证据，并增加哲学对话特别容易出错的说话者、转述、假设、否定与确信程度。

## 先运行离线检查

```sh
.venv/bin/python -m agent_memory_lab.evaluation.memory_dataset
.venv/bin/python -m unittest tests.test_memory_dataset
```

`data/memory_pilot.json`包含一段原创中文合成对话，9 轮、9 条参考记忆、10 道独立探题。`evaluation/memory_dataset.py`复用 validate_memory 检查逐字来源及标签合法性。它不验证语义，也不调用模型。参考标注尚未独立复核。

- turns 仅保存用户问题与助手 application，其他 Answer 字段留空。这是简化历史，不能充当原著证据。
- memories 是离线参考答案，每轮至多标一条目标摘录。turn_id 从 1 开始，属于本地历史序号。M08 的话由助手说出，M05 的话由用户说出但观点属于朋友。
- probes 中 question 是唯一交给 Agent 的探题字段。evidence 表示回答所需的全部历史轮次。required 和 forbidden 仅供评分。每题都从第 9 轮结束时独立开始，禁止把上一道探题的回答追加进历史。

## 三层实验协议

1. **Extraction**。逐轮仅给提取器一个 Turn。先看参考摘录是否覆盖，再核对 subject、commitment、kind 和 source_field。记录漏掉否定词和错误归属。参考集只列重点记忆，额外有效摘录需复核，不能一律算误报。
2. **Retrieval**。先固定参考记忆隔离提取错误。窗口为 1，候选为第 1 至 8 轮，K 为 2。检索目标等于 evidence 去掉窗口内轮次。仅对 M01–M08 逐题计算 Recall@2 后取均值，另报证据全部召回的题数。M09 无依据，检查是否编造立场。M10 依据已在窗口，检查无关旧记忆是否干扰。两题均不计算零分母的 Recall。当前无阈值，返回候选本身不能证明模型使用了它。
3. **End-to-end**。固定模型版本、原著语料、工具预算和九轮历史。A 使用全部历史，B 仅最近一轮，C 最近一轮加实际提取后召回的两条以内旧记忆。C 使用相同历史预先提取一次并冻结，记录提取成本。可另跑参考记忆组定位提取损失。隐藏实验组后逐题核对 required 与 forbidden，满足前者且未触犯后者才通过。单列原著引用错误、运行失败、每步输入输出 token、延迟和缓存状态。

例如 M03 失败时，依次检查提取结果是否保留两次立场、Top-K 是否同时命中、请求是否包含两条摘录、模型能否还原先后。相似度排序不能代替时间顺序。

这套小样本用于发现具体错误。题目共享一段短历史，不能据此推断长上下文、跨会话或其他哲学家的整体表现。本节只实现数据与校验，三层模型评测留到后续阶段。
