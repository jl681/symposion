# 01.4.5.2.5 · Tool Registry & Generic Execution Policy

R07 曾经需要手写 HybridRetrieval，专门处理 Search 和 RecallMemory 的组合。现在模型仍然调用普通工具，程序根据每个工具的声明构造 ActionBatch。学习这一节时可以先问自己，如果增加一个查术语的工具，哪些判断属于工具本身，哪些判断可以复用？

[Agent Memory Lab](agent-memory-lab.md) 保留 R07 的对话召回实验。Symposion 默认注册 `search`、`read` 和 `answer`。普通 `run` 和 `chat` 每步执行一个动作。下文的批量执行适用于 `agentic=True` 的发言者，如 MAS 辩论中的 [PhilosopherAgent](../src/symposion/agent/philosopher.py)。辩论记忆在生成回答前由 MAS 按发言者权限选取。

## 注册一个工具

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

## 一次决策的执行过程

1. [ToolRegistry](../src/symposion/agent/tools/registry.py) 同时按工具名和 Action 类型索引。两者都必须唯一。[内置工具](architecture.md#speaker-tools)各自声明参数，`ToolSpec.schema(state)` 根据当前 State 生成模型可见的定义。例如 Read 只能选择已经发现、尚未读过的 ID。
2. [available_actions](../src/symposion/agent/execution.py) 检查剩余步数和 requires。unread 表示有候选原文，evidence 表示已读过原文，新工具可用 result:definition 要求上例的结果已经存在。
3. [Policy](../src/symposion/agent/policy.py) 将参数解码成 Action。默认构造器只接受非空字符串参数。需要数字、列表、可空值或更严格的类型检查时，注册 decode(args, retrieval) 并校验输入。模型收到的 JSON Schema 不能替代本地校验。
4. [Execution Policy](../src/symposion/agent/execution.py) 检查不同工具是否均为 read_only、显式声明 batch_safe、没有 terminal 且 writes 互不重叠。按注册顺序组合。重复调用同一种可合并工具只保留第一项再规划。不兼容的不同工具触发冲突处理。
5. [Runtime](../src/symposion/agent/runtime.py) 对照本步允许的动作再次检查，先执行所有 validate，再依次调用 handler。每个 handler 读取同一份旧 State，返回声明范围内的字段更新。所有结果合并后才进入下一次决策。terminal 工具单独返回 Answer。

## 如何判断两项工具能否合并

| 请求 | 判断依据 |
| --- | --- |
| Search + LookupTerm | 分别写 searches 和 tool_results，可合并。 |
| Search + Read | Read 必须在本批开始前就有合法的未读候选。不能读取同批 Search 尚未发现的原文。 |
| 两个工具都写 tool_results | 当前按顶层字段判断冲突。即使写不同子键也不合并。 |
| Search + Answer | Answer 为终止动作，必须单独提交。 |

一次模型决策可产生多个动作。每个动作占一步。批次还需预留所有成员 reserve 中要求最多的后续步数。首次 Search 至少预留 Read 和 Answer 两步，因此 Search + LookupTerm 至少需要四步。该检查不保证一定能检索到有效原文。

## 扩展边界

read_only 指业务数据的外部副作用，writes 指对本轮 State 的更新。查询可以更新本地缓存。声明依赖开发者如实填写，handler 必须避免原地修改输入。当前没有并发执行和外部事务回滚。新增工具若涉及新的权限、持久化资源或跨轮依赖，还需要相应的资源检查和存储设计。终止工具目前统一使用 Answer。

阅读[测试](../tests/agent/test_tool_registry.py)可以看到如何通过模拟模型，在不调用网络的情况下验证新工具从注册到执行、结果回传及依赖检查的完整过程。
