# 01.4.4.5.5 · 运行指标与成本分析

> Phase 01 · Run this lesson in [Agent Memory Lab](agent-memory-lab.md). Module paths start at `src/agent_memory_lab/`.

本节用已有三组结果做策略对照。Window 和 Recall 的差异是增加了检索摘录；Full 和 Recall 的差异还包括历史长度与表示形式。三组不能单独证明某个标签的价值。字段消融和扩大样本留在 Agent Memory Lab 的 `TODO.md`。

## 离线复算

在项目根目录运行以下命令。只读取 config.json 和逐题检查点，不调用模型、不覆盖评分、不加载 E5。缺少案例会报错，避免只统计成功案例。

```sh
agent-memory-lab evaluate costs runs/memory-only
agent-memory-lab evaluate costs runs/memory-answers
```

下表来自同一段 9 轮合成对话的 10 道题，每组各做一次。通过数沿用原始 Judge，未做人工修正。耗时为每题答题阶段的墙钟时间，包含工具循环，不含提前执行的检索、提取和后续评审。

| 模式 | 历史策略 | 通过/尝试 | 模型调用 | 输入 | 输出 | 平均 ms | 中位 ms |
|---|---|---:|---:|---:|---:|---:|---:|
| 纯记忆 | Full | 10/10 | 10 | 4950 | 546 | 523 | 426 |
| 纯记忆 | Window | 3/10 | 10 | 1440 | 381 | 470 | 423 |
| 纯记忆 | Recall | 9/10 | 10 | 2617 | 423 | 473 | 438 |
| 工具对话 | Full | 3/10 | 39 | 64411 | 2438 | 2070 | 1907 |
| 工具对话 | Window | 1/10 | 47 | 73610 | 2952 | 2353 | 2201 |
| 工具对话 | Recall | 2/10 | 42 | 67315 | 2712 | 2332 | 2168 |

纯记忆模式中，Recall 比 Full 少用 2333 个输入 Token，约 47.1%。相比 Window，多用 1177 个输入 Token，Judge 多判通过 6 题。Recall 的平均耗时更短，但中位数比 Full 略高。不能据此推断线上延迟改善。

工具对话中，21 个失败案例合计发出 84 次请求，占 128 次请求的 65.6%。每次决策都会重发上下文，工具观察也在增长。Window 的调用次数和总输入均最高。由于成功的题目集合不同，不能据此给记忆策略排序。failed_turn_usage 已包含在组总量里，不要重复加总。纯记忆模式同时更改了提示词和工具权限，不能用两表之差推断单个工具的影响。

## 如何估价

可选 --rates 依次接收每百万缓存命中输入、未命中输入、输出 Token 的单价。下面用 [DeepSeek 价格页](https://api-docs.deepseek.com/quick_start/pricing) 的 Flash 非高峰与高峰美元单价演示。复算时需核对模型、时段和费率。

```sh
agent-memory-lab evaluate costs runs/memory-only --rates 0.003 0.15 0.60
agent-memory-lab evaluate costs runs/memory-only --rates 0.006 0.30 1.20
```

estimated_answer_cost = (命中输入 × 命中单价 + 未命中输入 × 未命中单价 + 输出 × 输出单价) / 1000000。

例如 Recall 的 2617 个输入中有 640 命中、1977 未命中，加上 423 输出。按两套单价分别约为 0.000552 和 0.001105 美元，覆盖该组全部 10 题。这里的命中是供应商提示词缓存，和本地 E5 向量缓存分开。未传费率、用量不全或缓存拆分不一致时金额为 null。估算不含 Judge、历史提取、存储及本地推理，无法还原实际账单。

## 采集未来运行数据

```sh
agent-memory-lab chat --live --structured-memory --metrics
```

Meter (`instrumentation.py`) 包装模型客户端，每个 Agent、阶段和 Turn 使用独立实例。chat 将 JSON 指标写到 stderr，不在指标中保存问题和答案。turn_ms 覆盖整个 Session.ask，包括启用的检索和保存。llm_ms 是该阶段客户端请求耗时之和，包含网络等待。两者重叠，不能相加。未来并行 Agent 的调用量可相加，整体延迟需要单独计时。

新提取评测在 summary.json 的 metrics 中记录提取开销。新回答检查点单独保存 metrics 和 judge_metrics。`evaluation/costs.py` 用 usage 兼容历史答题记录。旧评审或旧提取记录缺少用量，不能按零成本处理。网络中断前没有保存到检查点的调用也无法通过报告恢复。
