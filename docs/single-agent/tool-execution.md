# 从任务目标到工具执行与纠错

[学习目录](../README.md) · [单次发言的架构](../architecture/single-agent.md)

用「比较我的观点和 Mill 的原著」检查一次执行。先列出两类证据，再看工具依赖如何限制动作、错误如何触发重试，最后核对答案。历史 R06、R07 来自 [Agent Memory Lab](../archive/agent-memory-lab.md#r07-walkthrough)，当前辩论发言者沿用通用执行机制。

| 原篇 | 主题 | 自测 |
| --- | --- | --- |
| 28 | [01.4.5.3.1 · Task Intent Schema & Goal Representation](#task-intent) | 如何判断一轮回答还缺少哪些证据？ |
| 26 | [01.4.5.2.5 · Tool Registry & Generic Execution Policy](#tool-registry) | 新工具如何声明依赖、结果和批量执行能力？ |
| 27 | [01.4.5.2.6 · Action Validation & Recovery](#action-recovery) | 非法检索动作如何在同一步重新决策？ |
| 24 | [01.4.5.2.3 · Output Validation & Self-Correction](#answer-validation) | 如何在不重复检索的情况下修正无效回答？ |

## Task intent

如果用户问“把我刚才的观点和 Mill 的看法对照一下，并引用他的原著”，一次 Search 只能找到书中的段落。即使最后的引用合法，回答也可能漏掉用户的观点。TaskIntent 用来描述整轮所需的证据，GoalCheck 则记录每一步还缺什么。

### 目标由哪些信息组成

[State](../../src/symposion/agent/state.py) 中的 question 保留用户原话。调用方可以另行提供 [TaskIntent](../../src/symposion/agent/intent.py)。当前没有独立的模型分类器。下例使用 Python 接口定义目标，普通 `symposion chat` 没有传入 `TaskIntent` 的命令行选项。

```python
from symposion.agent.intent import TaskIntent

intent = TaskIntent.from_dict({
    "task_type": "compare",
    "evidence_scope": "hybrid",
    "dialogue_source": "recent",
    "needs_clarification": False,
})
```

| 字段 | 描述 |
| --- | --- |
| task_type | remember 记录新观点，recall 回顾近期对话，explain 解释，compare 比较，discuss 讨论 |
| evidence_scope | dialogue 对话，corpus 原著，hybrid 两者都需要 |
| dialogue_source | none 无需对话，current 当前输入，recent 当前可见的历史 |
| needs_clarification | 是否仍需澄清。这里只标记，不会自动追问 |

`TaskIntent.from_dict` 校验字段组合。仅需原著的任务使用 none，remember 要求 current，recall 要求 recent。任务标签本身不会写入数据库或启用新工具。这里的 hybrid 表示需要两种证据，与 [Hybrid 辩论拓扑](../multi-agent/topologies.md#hybrid-debate) 含义不同。

### 目标与记忆检索

原来的 [R07](../archive/agent-memory-lab.md#r07-walkthrough) 需要寻找窗口以外的旧立场。`older` 和 `RecallMemory` 随这项实验移到 [Agent Memory Lab](../archive/agent-memory-lab.md)。Symposion 的辩论由 [MAS Runtime](../../src/symposion/mas/runtime.py) 在发言前按权限和预算选择记忆。发言者仍需从自己的原著取得引用。

### 离线观察证据缺口

在 Symposion 根目录运行 `python3 -m unittest -v tests.agent.test_task_intent`。对照缺失历史和未读原文两种情况。

| 观察时点 | pending 待满足条件 | evidence_gaps 证据缺口 |
| --- | --- | --- |
| 搜索后、阅读前 | read_corpus、answer | 无历史时为 missing_history |
| 读取原文后 | answer | 无历史时仍为 missing_history |
| 提交合法引用后 | 空 | 有历史时为空，否则仍为 missing_history |

[请求构造](../../src/symposion/agent/turn_request.py) 在指定目标后附上检查结果。`Session(agentic=True)` 的 ask 方法接受 `task_intent=intent` 和 `metrics=True`，可查看最终 goal_check。下一轮需重新指定。

### 检查边界

- pending 记录尚未满足的条件。只有 Search 结果时仍需 Read。最终引用应当非空、无重复且全部来自本轮已读段落。
- evidence_gaps 记录缺少的输入。即使缺少近期历史，当前检查也不会阻止提交答案。
- 两项为空只能说明观察到所需步骤和材料。示例使用占位答案，恰好说明这项检查无法判断用户观点是否相关、回答是否真的完成了比较。

[单元测试](../../tests/agent/test_task_intent.py) 覆盖字段校验、目标保护、证据缺口、调用计数和跨轮隔离。

## Tool registry

`GoalCheck` 可以指出缺什么，能否在同一步补齐则取决于动作之间的依赖。比较以下两种情况。

| 请求 | 批次开始时的证据 | 执行判断 |
| --- | --- | --- |
| 搜索新词，同时阅读此前发现的 P1 | P1 在未读候选内 | 可按工具声明与预算检查是否合并 |
| 搜索新词，同时阅读这次搜索才会找到的 P2 | P2 尚未出现 | 先搜索，再根据新候选决定是否读取 |

[R07](../archive/agent-memory-lab.md#hybrid-retrieval) 曾经需要手写 HybridRetrieval，专门处理 Search 和 RecallMemory 的组合。现在模型仍然调用普通工具，程序根据每个工具的声明构造 ActionBatch。学习这一节时可以先问自己，如果增加一个查术语的工具，哪些判断属于工具本身，哪些判断可以复用？

[Agent Memory Lab](../archive/agent-memory-lab.md) 保留 R07 的对话召回实验。Symposion 默认注册 `search`、`read` 和 `answer`。普通 `run` 和 `chat` 每步执行一个动作。下文的批量执行适用于 `agentic=True` 的发言者，如 MAS 辩论中的 [PhilosopherAgent](../../src/symposion/agent/philosopher.py)。辩论记忆在生成回答前由 MAS 按发言者权限选取。

### 注册一个工具

下面是可运行的注册示例。用小词典演示扩展接口，默认会话没有启用这个工具。

```python
from dataclasses import dataclass
from symposion.agent.session import Session
from symposion.agent.tools import ToolSpec
from symposion.agent.turn_request import build_request
from symposion.agent.state import State

@dataclass(frozen=True)
class LookupTerm:
    term: str

def lookup(state, action, context):
    glossary = {"liberty": "freedom from restraint"}
    value = glossary.get(action.term.casefold(), "Unknown term")
    return {"tool_results": {**state.tool_results, "definition": value}}

session = Session(agentic=True)
session.registry.register(ToolSpec(
    name="lookup_term",
    action=LookupTerm,
    description="Look up an English term in the local glossary.",
    properties=lambda state: {"term": {"type": "string"}},
    handler=lookup,
    writes=frozenset({"tool_results"}),
    read_only=True,
    batch_safe=True,
))
request = build_request(State("Define liberty"), "fixture",
                        agentic=True, registry=session.registry)
assert "lookup_term" in [t["function"]["name"] for t in request["tools"]]
```

每个 Session 默认复制一份注册表。只修改这个会话不会影响其他会话。用 session.ask 发起请求时会沿用这份注册表。直接调用 execute_turn 也可以传入 registry。注册操作在内存中生效，不会保存到 SQLite。工具结果只留在当前 Turn 的 State，需能被 JSON 序列化。

### 一次决策的执行过程

1. [ToolRegistry](../../src/symposion/agent/tools/registry.py) 同时按工具名和 Action 类型索引。两者都必须唯一。[内置工具](../architecture/overview.md#speaker-tools)各自声明参数，`ToolSpec.schema(state)` 根据当前 State 生成模型可见的定义。例如 Read 只能选择已经发现、尚未读过的 ID。
2. [available_actions](../../src/symposion/agent/execution.py) 检查剩余步数和 requires。unread 表示有候选原文，evidence 表示已读过原文，新工具可用 result:definition 要求上例的结果已经存在。
3. [Policy](../../src/symposion/agent/policy.py) 将参数解码成 Action。默认构造器只接受非空字符串参数。需要数字、列表、可空值或更严格的类型检查时，注册 decode(args, retrieval) 并校验输入。模型收到的 JSON Schema 不能替代本地校验。
4. [Execution Policy](../../src/symposion/agent/execution.py) 检查不同工具是否均为 read_only、显式声明 batch_safe、没有 terminal 且 writes 互不重叠。按注册顺序组合。重复调用同一种可合并工具只保留第一项再规划。不兼容的不同工具触发冲突处理。
5. [Runtime](../../src/symposion/agent/runtime.py) 对照本步允许的动作再次检查，先执行所有 validate，再依次调用 handler。每个 handler 读取同一份旧 State，返回声明范围内的字段更新。所有结果合并后才进入下一次决策。terminal 工具单独返回 Answer。

### 如何判断两项工具能否合并

| 请求 | 判断依据 |
| --- | --- |
| Search + LookupTerm | 分别写 searches 和 tool_results，可合并。 |
| Search + Read | Read 必须在本批开始前就有合法的未读候选。不能读取同批 Search 尚未发现的原文。 |
| 两个工具都写 tool_results | 当前按顶层字段判断冲突。即使写不同子键也不合并。 |
| Search + Answer | Answer 为终止动作，必须单独提交。 |

一次模型决策可产生多个动作。每个动作占一步。批次还需预留所有成员 reserve 中要求最多的后续步数。首次 Search 至少预留 Read 和 Answer 两步，因此 Search + LookupTerm 至少需要四步。该检查不保证一定能检索到有效原文。

### 扩展边界

read_only 指业务数据的外部副作用，writes 指对本轮 State 的更新。查询可以更新本地缓存。声明依赖开发者如实填写，handler 必须避免原地修改输入。当前没有并发执行和外部事务回滚。新增工具若涉及新的权限、持久化资源或跨轮依赖，还需要相应的资源检查和存储设计。终止工具目前统一使用 Answer。

阅读[测试](../../tests/agent/test_tool_registry.py)可以看到如何通过模拟模型，在不调用网络的情况下验证新工具从注册到执行、结果回传及依赖检查的完整过程。

## Action recovery

[Phase 01 路由实验](../archive/agent-memory-lab.md#routing-evaluation)中，R06 和 R07 在 V2 共执行六次，其中三次因 Read 参数不合法而终止。旧记录缺少当时的候选集合，无法判断具体属于重复阅读还是从未发现。新版本分别记录这两种情况。

### 同一个 Step 可以有两次决策

假设 Search 找到 P1、P2，Step 2 已读 P1，Step 3 又请求 P1。

| 阶段 | 结果 |
| --- | --- |
| Step 3 第一次决策 | 校验器返回 repeated_read，尚未调用阅读工具 |
| 反馈 | 模型获知已有原文，Read 的参数枚举仍只包含 P2 |
| Step 3 第二次决策 | 模型可改读 P2、在预算允许时重新搜索或直接引用 P1 回答 |

若直接回答，整轮共有 4 次 LLM 调用和 3 个执行动作。被拒的决策消耗推理费用，State、观察记录和剩余动作预算保持不变。即便下一次决策成功，同一 Turn 后续也没有第二次检索恢复机会。

在当前 Symposion 辩论中，已持有原文又触发 repeated_read 时，[TurnRecovery](../../src/symposion/agent/recovery.py) 会把这次重新决策限制为 Answer。上表展示的是 Phase 01 路由实验的处理方式。

当前使用论证草稿的双人辩论还有一条[检索收尾规则](../architecture/multi-agent.md#what-happens-when-retrieval-stalls)。用完一次重规划后，如果再次因重复搜索或阅读被拒，发言者可以用本轮已读原文回答，也可以因证据不足放弃作答。此时不会再执行检索。

### 职责边界

- [Search](../../src/symposion/agent/tools/search.py) 和 [Read](../../src/symposion/agent/tools/read.py) 将可恢复的问题标记为 InvalidRetrieval。repeated_read 是已读，undiscovered_read 是未被本轮搜索发现，unavailable_read 是已有候选但当前不能 Read。重复搜索和不含英文检索词的查询分别为 repeated_search 和 invalid_query。
- [Runtime](../../src/symposion/agent/runtime.py) 只在执行前的计划和校验阶段处理这种异常。若批次中的一个参数无效，整批均不运行。重新决策时不会自动补执行被丢弃的其他工具。
- [TurnRecovery](../../src/symposion/agent/recovery.py) 在 agentic 模型路径中只给下一次请求附加固定错误提示。模型返回的未知 ID 不拼到系统指令。可用动作继续由 Execution Policy 决定。普通 `symposion run` 和 `symposion chat` 未开启 `agentic`，不会自动重试。
- [Answer 修正](#answer-validation) 只允许重新生成 Answer。检索恢复允许改选合法动作。这两项与多工具冲突重试独立计数。未读引用、工具执行阶段的异常、无可用步骤等不会触发这次恢复。

### 验证 V2 的失败案例

Run this paid benchmark from [Agent Memory Lab](../archive/agent-memory-lab.md#command-and-source-map) with a configured provider and corpus.

```sh
agent-memory-lab evaluate routing --live --provider deepseek --model deepseek-flash \
  --probes R06 R07 --repeat 3 --output runs/routing-recovery
```

对照 routing-v2/summary.json 的 by_probe.R06、by_probe.R07。比较相同题目的完成率和 LLM 调用数。replan_trials 统计发起检索重规划的试验数，completed_after_replan 统计其中最终完成的次数，rejection_counts 按原因统计所有拒绝（包括第二次失败）。没有触发重规划时无法仅据完成率判断它是否有效。

per_trial.jsonl 的 rejections 保存 step、code、passage_id、read_ids、unread_ids、被拒的动作和是否重试。actions 仍记录所有解析出的提议，forbidden_action_rate 继续覆盖这些提议。action_path 排除因 InvalidRetrieval 拒绝的整批提议，用于 route_ok，避免未运行的 RecallMemory 被计作混合任务已覆盖。它仍可能包含因其他异常而未完成的动作，需对照 completed 和 error。聊天模式的 --metrics 仅在 rejected_actions 中列出错误代码。

离线复习可阅读[恢复测试](../../tests/agent/test_action_recovery.py)，其中用固定回复复现了同一步改选动作、整批拒绝、预算约束和再次失败。

## Answer validation

[Phase 01 路由实验](../archive/agent-memory-lab.md#routing-evaluation)中，R06 的三次基线试验都进入了 Search 和 Read。第 1、3 次在解析最终回答时失败，旧日志只记录了文本字段校验失败，无法判断具体字段。这个案例说明工具选择正确之后，输出协议仍可能导致整轮失败。

### 区分字段存在与内容非空

`symposion run` 和 `symposion chat` 的 [answer 工具](../../src/symposion/agent/tools/answer.py)要求提交全部字段。interpretation 必须包含有意义的文本（程序能检查的下限是去掉空白后非空）。clarification 和 application 没有合适内容时填写空字符串。缺失字段、null、额外字段和空引用列表仍然无效。`chat` 显示时跳过空段落，`run` 保留完整的 JSON 字段。[Agent Memory Lab](../archive/agent-memory-lab.md) 中的对话工具 answer_from_memory 仍要求非空文本。

### 一次修正发生在哪里

1. [Policy](../../src/symposion/agent/policy.py) 将参数交给工具的解码器。普通 `answer` 缺少必要文本时抛出 `InvalidAnswer`，例如 `Expected nonempty answer.interpretation`。
2. [Dialogue](../../src/symposion/agent/dialogue.py) 仅在 agentic 模式且已开放 answer 时捕获这类错误。[correction_request](../../src/symposion/agent/recovery.py) 在同一决策中保留原问题、历史、已读原文和剩余步数，给模型提供具体错误并只开放 answer。模型根据证据重新生成，原失败输出不进入历史。
3. 第二次解析仍失败或改选其他工具就停止。无效回答没有执行，修正请求消耗一次 LLM 调用，没有额外的 Runtime 动作。多工具冲突的原有重试机制独立计算。
4. [Runtime](../../src/symposion/agent/runtime.py) 对初次和修正后的回答执行相同的引用检查。普通 Mill 聊天会拒绝重复或未读的引用。辩论在模型决策中预检引用，校验失败时可以请求一次修正。

普通 `run` 和 `chat` 未开启 `agentic`，不会自动修正。辩论发言开启了这一模式。例如 Search → Read → 无效 Answer → 修正成功，一共 4 次模型调用，3 个执行步骤。只有最终通过的回答可用于后续存储。引用 ID 合法仍不能保证原文支持模型的解释。

### 和 Baseline 比较

Run this paid benchmark from [Agent Memory Lab](../archive/agent-memory-lab.md#command-and-source-map) with a configured provider and corpus.

```sh
agent-memory-lab evaluate routing --live --provider deepseek --model deepseek-flash \
  --probes R06 --repeat 3 --output runs/routing-answer-r06
```

对照原 summary.json 的 by_probe.R06，检查 completion_rate、llm_calls、输入输出 Token 和每轮错误。在新结果中，correction_trials 统计触发修正的试验数，corrected_answers 统计修正后成功返回的试验数。per_trial.jsonl 的 corrections 保存首次失败原因，error 记录最终失败。若没有触发修正，实测只能证明该批请求未遇到需修正的错误。

三次重复适合检查行为。模型输出具有随机性，且本次同时改变字段要求和错误恢复，无法仅凭前后差异推断每项改动的独立收益。

---

把同一套执行规则用于两位发言者时，哪些状态需要隔离？见[角色与语料](../multi-agent/agent-profile.md#agent-profiles)。
