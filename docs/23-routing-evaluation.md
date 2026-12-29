# 01.4.5.2.2 · Routing Evaluation

> Phase 01 · Run this lesson in [Agent Memory Lab](agent-memory-lab.md). Module paths start at `src/agent_memory_lab/`.

遗产税案例中，模型曾经正确召回零条记录，随后却搜索 Mill 的著作。另一次模型只用了两步，但回答里又提起上一轮的政府干预。哪一次选错了工具？哪一次需要检查回答内容？本节把这些判断分开。

## 运行

```sh
agent-memory-lab evaluate routing
agent-memory-lab evaluate routing --live --probes R05 R07 --output runs/routing-smoke
agent-memory-lab evaluate routing --live --provider deepseek --model deepseek-flash \
  --repeat 3 --output runs/routing-baseline
```

第一条只预览题目和评分规则。第二条对照纯对话与混合任务。第三条执行 9 题 × 3 次，产生真实 API 费用。每题可能调用模型多次。使用已有 Mill 语料、模型密钥和本地 E5 环境。每次实测请选择新的或空的输出目录。

`data/routing_pilot.json`共享 memory_pilot (`data/memory_pilot.json`) 的九轮历史。每次独立执行，窗口只包含 T9 的教育观点，按需从 T1–T8 的参考记忆检索两条以内。不会读写个人会话，也不会执行记忆提取。这样可以固定历史和提取质量，仍然保留模型选择查询、E5 排序和原著检索的影响。

| 问题 | 预期 | 证据检查 |
|---|---|---|
| R01 新观点、R02 最近一轮 | 直接回答 | 不调用检索 |
| R03 最初立场、R08 当前立场 | 回忆后回答 | 排名第一分别为 T1、T8 |
| R04 立场变化 | 回忆后回答 | 同时覆盖 T1、T8 |
| R05 遗产税率 | 回忆后回答 | 必须实际召回且为空 |
| R06 原著解释 | 搜索、阅读、引用回答 | 由 Runtime 验证引用 ID |
| R07 比较当前观点与 Mill | 回忆和原著检索均需要 | 首条 T8，允许先查任一来源 |
| R09 自主的定义 | 回忆后回答 | 包含 T2，检查 definition 类型 |

## 阅读结果

先看 summary.json 的总体和 by_probe，再在 per_trial.jsonl 按 id 和 iteration 查看动作、参数、命中轮次、回答或错误。config.json 保存本次配置及题目。每题完成就写入一行，遇到网络或编码器异常时停止，保留已写的行。当前不支持断点续跑。

`evaluation/routing.py` 使用以下口径。

- routing_accuracy 是所有试验中，动作路径的类别集合与预期相同的比例。引入[检索恢复](27-action-recovery.md)后，action_path 排除因 InvalidRetrieval 被拒的提议。重复搜索不单独扣分，动作顺序和引用合法性由 Runtime 把关。
- completion_rate 是所有试验中成功返回 Turn 的比例。走错路径仍可能完成。解析失败会保留此前动作和错误信息。
- intent_accuracy 和 evidence_accuracy 只统计要求回忆的题，漏掉回忆算失败。前者要求题目指定的字段全对，后者检查命中轮次。两项独立计算。未指定的自由文本 query 和 required_term 不做精确匹配。
- forbidden_action_rate 为偏离预期类别的动作数除以全部已解析动作数，包括被 Runtime 拒绝的决策。模型一次返回多个调用时只记录策略选中的动作。无可统计样本时比率为 null。
- llm_calls、input_tokens、output_tokens 是回答阶段总量，缺失用量记为 null。mean_turn_ms 包括检索耗时，首次加载 E5 可能拉高均值。

R05 即使路径和证据全对，仍可能提及不相关的上一轮。检查该行 answer.application 才能发现这种问题。这里没有用 Judge 评定回答语义，九道题也不足以估计真实用户流量下的准确率。
