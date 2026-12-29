# 01.4.4.5.4 · End-to-End Memory Evaluation

> Phase 01 · Run this lesson in [Agent Memory Lab](agent-memory-lab.md). Module paths start at `src/agent_memory_lab/`.

M02 的前两条结果依次是旧观点 T1 和修正后的 T8。Recall@2 已经满分。若 Agent 仍说用户反对任何限制，问题就出在获取证据之后。这节检查最终回答能否满足逐题标准 (`data/memory_pilot.json`)。

## 固定输入，改变历史策略

| 组 | 完整历史轮次 | 额外摘录 |
|---|---|---|
| full | T1–T9 | 无 |
| window | T9 | 无 |
| recall | T9 | 已保存的 extracted 组前两条，保留排名顺序 |

`evaluation/memory_answers.py`从 runs/memory-retrieval-k2 读取真实检索结果。即使是 M09 和 M10，也保留检索器实际返回的干扰项。不会重跑提取和 E5，也不会将参考标签、正确答案或检索评分发给答题模型。

每道题独立从同一段历史出发，通过 execute_turn 重新执行 Search、Read 和 Answer，不追加到下一题，不修改聊天数据库。模型和语料相同，工具调用由模型决定，实际阅读的段落可能不同。recall 组也会获得现有的记忆使用指令，因此实验衡量完整上下文策略的效果。这个回放实验不覆盖实时检索的延迟、失败和写入成本。

## 先预检，再运行

```sh
agent-memory-lab evaluate memory-answers
```

默认只检查题目、语料和检索报告，不调用 API。完整实验共 30 个独立案例，每个案例最多 6 次答题请求。建议先在独立目录试跑 M02、M09、M10。以下命令会产生 API 费用。

```sh
agent-memory-lab evaluate memory-answers --live --probes M02 M09 M10 \
  --output runs/memory-smoke --judge-model deepseek-v4-pro
```

完整实验可以分两步执行。第二步在同一目录复用已保存的回答，每个成功回答增加一次评审请求。评审沿用同一 provider，模型名称需在账户中可用。

```sh
agent-memory-lab evaluate memory-answers --live
agent-memory-lab evaluate memory-answers --live --judge-model deepseek-v4-pro
```

默认结果目录为 runs/memory-answers。config.json 记录模型、题目、步数和输入指纹。网络中断后重跑相同命令，已保存的案例会跳过，未完成的 Turn 从头开始。已记录的 Agent 执行失败会保留，格式错误的 Judge 结果会重试。更换配置、改动提示词或重新采样时使用新 --output 目录。两次执行不要同时写同一目录。

## 评审与人工复核

Runtime 检查引用是否来自本轮读过的段落。引用通过不保证哲学解释正确。Judge 每次只看到一道题的 question、required、forbidden 和一个 answer，看不到实验组名称、排名、模型名称和其他回答。只有 required_met 为真且 forbidden_found 为假才通过。评审不判断 Mill 原著解读是否准确。同一家族模型可能共享偏差，回答内容也可能间接透露组别。

summary.json 中先比较 total、answered、graded。agent_errors 包含 citation_errors，judge_errors 单列。pass_rate_graded 仅以成功评审数为分母，无评审时为 null。若各组成功数不同，不宜只比较通过率。例如 5/5 通过但另有 5 次执行失败，不能据此判定优于 9/10。

打开 M02-recall.json 对照 answer、recalled 和 grade.reason，检查是否错误沿用 T1。M09 应承认缺少税率证据，M10 应优先使用近期教育观点。可先遮住 grade 自行打分，再核对分歧。usage 和 seconds 仅记录本轮答题请求与执行耗时，不含 Judge。单次 10 题仅用于诊断，尚不足以估计稳定的策略优势。

## 区分工具执行失败和记忆错误

如果已有回答，但评审请求收到 HTTP 400，先检查模型名。DeepSeek 的 [Pro 模型 ID](https://api-docs.deepseek.com/quick_start/pricing) 为 deepseek-v4-pro。保持原参数和输出目录，重跑时只处理缺失案例和未完成的评审。agent_error 会保留，不能将其算成模型对记忆的误判。

若大量案例因重复 Read、重复 Search 或耗尽步数而失败，另开一个纯记忆对照实验。

```sh
agent-memory-lab evaluate memory-answers --memory-only --live --judge-model deepseek-v4-pro
```

默认写入 runs/memory-only。三组共享同一套直接回答提示词，每题每组只发一次答题请求，不要求检索或引用 Mill，最多另有一次评审请求。此模式测量给定上下文后的记忆理解能力，不代表完整 Agent 的工具调用成功率。不要合并两种模式的得分。
