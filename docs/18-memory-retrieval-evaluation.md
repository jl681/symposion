# 01.4.4.5.3 · Memory Retrieval Evaluation

> Phase 01 · Run this lesson in [Agent Memory Lab](agent-memory-lab.md). Module paths start at `src/agent_memory_lab/`.

给定同一道探题，排序器能把所需的原文排到前 K 条吗？本节只看检索结果。模型是否读懂假设和否定，留到回答评测。

## 两组输入

A 组使用[试验集](16-memory-evaluation.md)的参考记忆。B 组读取[提取评测](17-extraction-evaluation.md)的 per_turn.jsonl，只将 accepted 放进候选池。每轮都要有记录，空数组表示提取器确实没有留下候选。缺行表示实验数据不完整，程序会停止。两组都排除最近一轮，模拟窗口大小为 1 的聊天。

先检查输入，不加载模型。

```sh
agent-memory-lab evaluate memory-retrieval --check-only --extracted runs/extraction-pilot/per_turn.jsonl
```

再在能正常运行 E5 的终端执行。省略 --extracted 可单独测 A 组。默认 K=2，可用 --top-k 1 再跑一次并指定新的输出目录。

```sh
agent-memory-lab evaluate memory-retrieval \
  --extracted runs/extraction-pilot/per_turn.jsonl \
  --output runs/memory-retrieval-k2
```

评测器 (`evaluation/memory_retrieval.py`)复用聊天的 retrieve_memories。两组共享本次进程里的问题向量和原文向量，不访问聊天数据库，不调用 DeepSeek。same_ranker_inputs 表示按顺序输入 E5 的原文列表相同。当前模型只编码 quote，所以仅改变 kind 不会改变相似度。若原文相同但轮次来源不同，评分仍可能不同。

## 怎么读分数

打开 summary.json 比较两组，再从 per_probe.jsonl 找到某个 probe 的两行，按 hits 的顺序查看 similarity、credited 和 missed。判定命中要求轮次、来源字段和逐字原文一致。一个目标只计一次，重复项仍占排名位置。B 组漏提的目标仍在分母里。严格匹配可能低估标点或摘录范围不同的有效记忆。

以 M03 为例，目标是第 1 和第 8 轮。下表是手算示例。

| Top 2 | Precision@2 | Recall@2 | RR@2 | 完整召回 |
|---|---:|---:|---:|---|
| 8, 1 | 1 | 1 | 1 | 是 |
| 8, 4 | 0.5 | 0.5 | 1 | 否 |
| 4, 8 | 0.5 | 0.5 | 0.5 | 否 |
| 4, 6 | 0 | 0 | 0 | 否 |

- precision 等于命中数除以 K，即使返回不足 K 条也使用 K。
- recall 等于命中数除以需要的旧记忆数。
- RR 是首个命中名次的倒数，前 K 条没有命中则为 0。mrr 是各题 RR 的均值。
- complete 是全部目标都找到的题数，分母为 scored。前面三项均按题取平均。

只对 M01–M08 计分。M09 缺少历史依据，M10 仅需近期对话，两题保留排名供检查。当前没有相关性阈值，即使返回旧记忆也不能据此断定模型会编造观点。

**注意上限**。8 道计分题中，7 道只有一个正例，M03 有两个。因此即使全部找齐，平均 Precision@2 最高也只有 9/16（56.25%）。K=1 时 M03 必然缺一条，完整召回最多 7 题。比较 K 时要同时看完整召回、排序和上下文开销。
