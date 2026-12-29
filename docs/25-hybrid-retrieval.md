# 01.4.5.2.4 · Multiple Tool Call Handling

> Phase 01 · Run this lesson in [Agent Memory Lab](agent-memory-lab.md). Module paths start at `src/agent_memory_lab/`. This records the earlier HybridRetrieval design. [Tool registration](26-tool-registry.md) later replaced it with ActionBatch.

> 本节记录引入通用注册表之前的实现。当前代码使用 [ActionBatch 和 ToolRegistry](26-tool-registry.md)。

R07 要求比较用户当前的言论自由立场与 Mill 的立场，并引用原著。基线三次都同时提出 recall_memory 和 search，但召回的 evidence_scope 都是 dialogue。旧逻辑只保留第一项，导致下一步只允许 answer_from_memory。三次都返回了文本，三次都漏掉了原著。

## 从模型决策到 Runtime 动作

`agent/policy.py` 在 agentic 模式识别恰好一条 Search 和一条 RecallMemory，两种顺序都可接受。两项参数都解析成功后才构造 HybridRetrieval。它是内部决策对象，模型仍看到原来的工具。

`agent/runtime.py` 检查两个动作当前是否都可用、步数是否足够，并检查搜索词是否有效和重复。首次混合检索至少需要四步，已有本轮阅读证据时至少需要三步。实际执行顺序固定为本地原著搜索，再召回历史。完成后一起更新 State。两者都不依赖对方的结果，因此中间无需再次询问模型。这里没有启用并发线程，也不保证外部缓存写入能回滚。

| 模型决策 | 动作 | 完成后剩余步数 |
| --- | --- | --- |
| 1 | Search + RecallMemory | 4 |
| 2 | Read | 3 |
| 3 | Answer | 2 |

这条示例路径有三次模型请求、四个动作。搜索结果只提供候选，必须 Read 后才能引用。空召回允许继续研究原著，回答应承认用户立场的证据缺口。

## 证据范围如何确定

- 单独召回且此前未查原著时，dialogue 只开放 AnswerFromMemory，hybrid 要求继续 Search。
- 两种来源同时提出时，组合请求优先，Runtime 将有效范围设为 hybrid。即使模型把单项参数写成 dialogue，仍然执行两项。若模型在纯记忆问题中多提了 Search，这个规则也可能误触发，因此要一起回归 R05。
- 同类多次 Search 或 Read 等其他检索批次仍取第一项后重新规划。工具与最终回答混合仍走冲突重试。当前没有通用并行调度器。

## 评测与复习

```sh
agent-memory-lab evaluate routing --live --provider deepseek --model deepseek-flash \
  --probes R05 R07 --repeat 3 --output runs/routing-hybrid-r05-r07
```

在 per_trial.jsonl 中对照 intent.evidence_scope（模型参数）、hybrid_batches（组合决策和有效范围）、actions（按执行顺序展开的决策）、hits、answer.citations 和 error。决策在执行前记录，需结合错误检查是否执行成功。R07 可能 route_ok 为 true 而 intent_ok 为 false。这样能看到执行层修复了路径，同时保留模型参数错误。再核对答案是否真的比较了双方立场。R05 仍应零命中、无 Search，且不提无关历史。

若模型单独发出错误的 dialogue 召回，或者直接选择对话回答，这项改动无法识别遗漏的原著需求。后续可评估独立的任务级路由。
