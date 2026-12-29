# 01.4.5.2.3 · Output Validation & Self-Correction

[Phase 01 路由实验](23-routing-evaluation.md)中，R06 的三次基线试验都进入了 Search 和 Read。第 1、3 次在解析最终回答时失败，旧日志只记录了文本字段校验失败，无法判断具体字段。这个案例说明工具选择正确之后，输出协议仍可能导致整轮失败。

## 区分字段存在与内容非空

`symposion run` 和 `symposion chat` 的 [answer 工具](../src/symposion/agent/tools/answer.py)要求提交全部字段。interpretation 必须包含有意义的文本（程序能检查的下限是去掉空白后非空）。clarification 和 application 没有合适内容时填写空字符串。缺失字段、null、额外字段和空引用列表仍然无效。`chat` 显示时跳过空段落，`run` 保留完整的 JSON 字段。[Agent Memory Lab](agent-memory-lab.md) 中的对话工具 answer_from_memory 仍要求非空文本。

## 一次修正发生在哪里

1. [Policy](../src/symposion/agent/policy.py) 将参数交给工具的解码器。普通 `answer` 缺少必要文本时抛出 `InvalidAnswer`，例如 `Expected nonempty answer.interpretation`。
2. [Dialogue](../src/symposion/agent/dialogue.py) 仅在 agentic 模式且已开放 answer 时捕获这类错误。[correction_request](../src/symposion/agent/recovery.py) 在同一决策中保留原问题、历史、已读原文和剩余步数，给模型提供具体错误并只开放 answer。模型根据证据重新生成，原失败输出不进入历史。
3. 第二次解析仍失败或改选其他工具就停止。无效回答没有执行，修正请求消耗一次 LLM 调用，没有额外的 Runtime 动作。多工具冲突的原有重试机制独立计算。
4. [Runtime](../src/symposion/agent/runtime.py) 对初次和修正后的回答执行相同的引用检查。普通 Mill 聊天会拒绝重复或未读的引用。辩论在模型决策中预检引用，校验失败时可以请求一次修正。

普通 `run` 和 `chat` 未开启 `agentic`，不会自动修正。辩论发言开启了这一模式。例如 Search → Read → 无效 Answer → 修正成功，一共 4 次模型调用，3 个执行步骤。只有最终通过的回答可用于后续存储。引用 ID 合法仍不能保证原文支持模型的解释。

## 和 Baseline 比较

Run this paid benchmark from [Agent Memory Lab](agent-memory-lab.md#command-and-source-map) with a configured provider and corpus.

```sh
agent-memory-lab evaluate routing --live --provider deepseek --model deepseek-flash \
  --probes R06 --repeat 3 --output runs/routing-answer-r06
```

对照原 summary.json 的 by_probe.R06，检查 completion_rate、llm_calls、输入输出 Token 和每轮错误。在新结果中，correction_trials 统计触发修正的试验数，corrected_answers 统计修正后成功返回的试验数。per_trial.jsonl 的 corrections 保存首次失败原因，error 记录最终失败。若没有触发修正，实测只能证明该批请求未遇到需修正的错误。

三次重复适合检查行为。模型输出具有随机性，且本次同时改变字段要求和错误恢复，无法仅凭前后差异推断每项改动的独立收益。
