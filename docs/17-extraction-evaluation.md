# 01.4.4.5.2 · Memory Extraction Evaluation

> Phase 01 · Run this lesson in [Agent Memory Lab](agent-memory-lab.md). Module paths start at `src/agent_memory_lab/`.

[上一节](16-memory-evaluation.md)的 10 道探题用来测读取和回答。这里评估写入质量，单位是 9 个历史 Turn。每次只发送一个完整 Turn，参考记忆、后续对话和评分规则都留在本地。

## 运行

```sh
.venv/bin/python -m unittest tests.test_extraction_evaluation
agent-memory-lab evaluate extraction --live --output runs/extraction-pilot
```

第一条用模拟数据离线检查评分器。第二条按项目 .env 设置调用 DeepSeek，完整运行需要 9 次模型请求，可能产生费用。可用 --model 覆盖模型。输出目录必须尚不存在。省略 --output 时仅打印摘要和逐轮状态。网络或工具格式错误会终止本次评测，不生成完整报告，也不记为模型漏提。重新运行会从第一轮开始。

## 阅读报告

`evaluation/extraction.py`调用现有 extract_memories，再按聊天流程逐条 validate_memory 并去重。结果不写入聊天数据库，也不加载 E5。

先看 summary.json，再查 per_turn.jsonl 的 reference、accepted、rejected 和 label_errors。先对齐同一轮、同一来源字段和完全一致的原文，再比较 subject、commitment、kind。

| 状态 | 判定 |
|---|---|
| missing | 没有通过结构校验的候选，包括模型返回空数组 |
| unmatched | 有有效摘录，但没有与参考对齐的摘录 |
| conflict | 同一参考摘录出现多组标签，无法唯一归类 |
| mislabeled | 唯一对齐，至少一个标签不同 |
| exact | 唯一对齐且全部标签一致 |

- quote_recall 为后三种状态的轮数除以参考记忆数。conflict 说明模型找到了摘录，但标签不一致。
- exact_recall 只计算 exact 占参考记忆的比例。即使该轮还有额外摘录，这条参考仍算命中。
- label_accuracy 逐字段计算，分母是 unique_matches，即 mislabeled 和 exact 的总数。分母为零时显示 null。
- rejected 统计无效候选，duplicates 统计完全重复项，unmatched_candidates 统计未对齐的有效候选。它们按条计数，可能同时出现在命中轮次。

## 为什么还要看原文

第 6 轮是“我不赞成为了提高效率而取消申诉权。”。只截取“赞成为了提高效率而取消申诉权。”仍可通过逐字校验，含义却反转了。反过来，仅省略句末句号也会导致严格匹配失败。两者都可能是 unmatched，复核时应分开记录。

参考集每轮只标一个重点，额外摘录可能合理。例如第 7 轮除了助手的定义，用户的提问也可能被保留。未复核这些候选前不报告语义 Precision 或 F1。比较不同模型时，应同时看严格召回率、冲突数和逐条错误，避免用少数成功对齐的标签准确率代表整体效果。
