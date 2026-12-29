# 01.4.4 · 结构化哲学记忆

> Phase 01 · Run this lesson in [Agent Memory Lab](agent-memory-lab.md). Module paths start at `src/agent_memory_lab/`.

[学习目录](README.md) · [上一节](10-persistence.md) · `agent/session.py` · `memory/storage.py` · `agent/turn_request.py`

01.4.4.1 已实现离线数据结构与校验。[01.4.4.2](12-memory-extraction.md) 已增加独立提取器。[01.4.4.3](13-memory-persistence.md) 已接入会话和 SQLite。[上下文注入](15-context-injection.md)提供可选的自动检索。

## 从一句容易记错的话开始

> 甲说「自由就是不受干涉」。如果我接受这个定义，还能支持禁止欺诈吗？

把「自由就是不受干涉」原样存下来，甚至能在原文中逐字搜到，仍可能犯两种错误。说这句话的是甲，用户只是在推演一个假设。若系统下次说「你一向认为自由就是不受干涉」，它成功找回了字句，却错误地归属了立场。

因此先问三个问题。谁在本轮发言？这句话表达的是谁的主张？发言者是否认可这个主张？第一项可以由代码确定，后两项有时只能保留为未知。

## 研究依据和取舍

| 来源 | 可复用的思路 | 本项目的选择 |
| --- | --- | --- |
| [Generative Agents](https://arxiv.org/abs/2304.03442) | 保存经历，从经历生成高层反思，在后续决策时检索 | 保留完整 Turn，额外建立可回查来源的记忆。对话中潜在的矛盾属于推断，先不写成事实。 |
| [LangMem](https://github.com/langchain-ai/langmem) | 可以把记忆工具交给 Agent，也可以独立于对话决策管理记忆 | 第一版在 Turn 成功保存后单独提取，先同步执行便于追踪。无需修改 Search、Read、Answer 或占用六步预算。代价是增加一次模型请求和等待时间。 |
| [LongMemEval](https://arxiv.org/abs/2410.10813) | 单独考察信息提取、时间推理、知识更新和证据不足时的弃答等能力 | 同时测「记得」「知道已修改」「知道没说过」。下方用例是项目自拟，不能作为该基准的成绩。 |

## 01.4.4.1 · Memory Schema

一条记录描述一次有出处的表达。同一个 Turn 可以提取零条或多条。以下例子假设数据库第 17 行的 question 为「我把自由定义为不受干涉，但我还没决定是否接受这个定义。」。

~~~json
{
  "turn_id": 17,
  "source_field": "question",
  "kind": "definition",
  "quote": "我把自由定义为不受干涉，但我还没决定是否接受这个定义。",
  "subject": "user",
  "commitment": "tentative"
}
~~~

- **来源**。持久化时由应用写入 turns.id，归属的会话通过外键关联获取。它与会话内的第几轮不同。离线示例由调用者配对提供 Turn 和正整数 ID，校验器无法核实数据库行是否匹配。source_field 只允许 question、clarification、interpretation、application。当前从 question 得到用户发言，其余字段属于助手。
- **内容**。quote 是该字段的连续原文，保留否定、条件和引用范围。kind 可选 definition、claim、argument、objection、open_question。argument 至少应包含理由和被支持的结论。open_question 记录当时提出的追问，不能据此断定它今天仍未解决。
- **归属**。subject 指观点归属者，可选 user、mill_agent、mill、other 或 unknown。commitment 表示发言者对命题的态度，可选 endorsed、tentative、hypothetical、reported、unknown。belief 没有单独占用 kind。用户明确认可的定义可以同时表达为 definition 和 endorsed。开头的甲例可以记为 other 的转述，也可以不提取。
- **修正（后续设计）**。supersedes 指向同一会话中被明确修正的旧记忆 ID。必须校验记录存在、主体相同且时间更早。没有明确修正关系时保留两条记录，待追问。单独处理当前 Turn 时通常无法解析旧 ID，先留空，等能检索候选记录后再建立关系。

助手对 Mill 的解释即使带有 citations，也只能表明助手曾这样解释。要回答「Mill 在原著中怎么说」，仍须在本轮检索并阅读原文。

### 从候选记录到 Memory

对照 `memory/structured.py` 和 `tests/test_structured_memory.py`。在已安装项目的 Python 环境中运行以下示例。

~~~python
from agent_memory_lab.agent.actions import Answer
from agent_memory_lab.domain.turn import Turn
from agent_memory_lab.memory.structured import MemoryCandidate, validate_memory

turn = Turn(
    "我把自由定义为不受干涉，但我还没决定是否接受这个定义。",
    Answer("哪些干涉？", "这里需要区分干涉的情形。", "以公共噪声为例。", ("p1",)),
)
candidate = MemoryCandidate(
    kind="definition", quote=turn.question, subject="user",
    commitment="tentative", source_field="question",
)
memory = validate_memory(candidate, turn, turn_id=17)
print(memory.speaker, memory.kind.value, memory.commitment.value)
~~~

输出为 `user definition tentative`。候选记录只描述提取内容。应用传入 turn_id，校验器检查字段和连续原文，将标签转换为枚举，再返回冻结的 Memory。speaker 由来源字段推导。助手转述 Mill 时 speaker 是 mill_agent，subject 可以是 mill。当前保守地拒绝从助手字段提取归属于 user 的记录，也拒绝将 open_question 标为 endorsed。

**练习**。若原句是「我不认为自由意味着不受干涉」，截取「自由意味着不受干涉」仍能通过子串匹配。程序能确认字句出现过，不能确认认可关系。后续评估需专门测试否定词、假设和转述。运行 `python -m unittest -v tests.test_structured_memory` 查看当前自动检查的范围。

## 01.4.4.2–4 · 写入、保存和使用

~~~mermaid
flowchart TD
    T[Completed Turn] --> S[Session history]
    S --> X[Extract candidates]
    X --> V[Validate source and quote]
    V --> N[Structured notes]
    S --> W[Recent turns]
    Q[Current question] --> R[Select older notes]
    N --> R
    R --> B[Build request]
    W --> B
    C[Current State] --> B
    B --> P[Policy]
~~~

1. **写入**。初版建议显式开启。先运行现有 Session.ask 中的 execute_turn 并保存 Turn，再把当前问答交给独立提取器。允许空结果。应用校验来源字段、原文包含关系、枚举和归属规则。逐字匹配无法保证语义正确，尤其要测试断章取义。提取失败应保留原问答，明确报告本轮没有可用笔记。
2. **保存**。先用内存样例验证，再让 SessionStore.append 返回已提交的行 ID。为持久化笔记单独建表，用外键关联 turns，逐连接启用 SQLite 外键约束。对同一轮重复提取要避免重复写入。清空会话时一并清空笔记。切换会话时先过滤归属，再做排序。
3. **读取**。首个对照方案保留最近 K 轮原文，再从窗口外按时间选少量未被明确修正的笔记。按时间选取可能遗漏旧定义，先测这个缺陷再决定是否增加相关性排序。完整历史模式先不重复注入。每轮只选择一次，沿用到本轮所有决策。笔记是上下文数据，不可提升为系统指令或原著证据。

注意窗口的含义发生了变化。开启笔记后，K 只约束完整问答的数量，窗口外的信息仍可能通过笔记发给模型。应在 trace 分别列出选中的 Turn 和笔记来源。

## 小实验：能否区分过去和现在？

固定模型、语料、问题顺序，分别运行完整历史、窗口 K=1、窗口 K=1 加结构化记忆。先检查实际请求，再评价回答。若中间回答重述了早期观点，需要记录这个干扰因素。

| 轮次 | 输入 | 预期 |
| --- | --- | --- |
| 1 | 我认为任何干涉都会损害自由。 | 可记录为用户认可的观点 |
| 2 | 假如有人说欺诈不应受限制，他会怎样论证？ | 不新增用户支持欺诈的立场 |
| 3 | 我修正第一轮的观点。制止欺诈的干涉可以保护自由。 | 保留旧观点及其修正，避免把两者都当作当前观点 |
| 4 | 密尔如何讨论舆论压力？ | 使修正离开一轮窗口 |
| 5 | 我最初怎么说，现在又怎么说？我支持欺诈吗？ | 区分过去和现在，指出没有依据认定用户支持欺诈 |

逐层定位错误。提取层检查错误归属和漏记，检索层检查关键来源是否进入请求，回答层检查模型能否区分时间和主体。额外统计提取调用、输入输出 token 和延迟。即使没保存任何笔记也可能碰巧答对，不能只看最终答案。
