# Agent Memory Lab handoff and experiment archive

[Documentation](../README.md) · [Architecture](../architecture/overview.md) · [CLI reference](../guides/cli-reference.md) · [实验索引](#phase-01-experiments) · [R07 复盘](#r07-walkthrough)

Use **Symposion** to follow a debate or inspect one speaker's turn. Use **Agent Memory Lab** to study how a chat remembers a user's changing views. The projects run independently.

| I want to… | Project and entry point | What persists |
| --- | --- | --- |
| Follow a Mill question through search, reading and citation | Symposion · [`symposion chat --live --trace`](../architecture/single-agent.md) | Completed turns until reset or exit. `--window-size K` limits the history sent on each request. |
| Inspect what a speaker could see or resume a debate | Symposion · [`symposion debate`](../guides/cli-reference.md#named-debate-sessions) or the [workspace](../guides/user-guide.md#memory-inspector) | Named debates commit whole rounds to `data/sessions/debates.sqlite3` by default. |
| Reopen a Mill conversation, extract quotes or search older statements | Agent Memory Lab · `agent-memory-lab chat` | New named chats use the lab's own `data/sessions/agent-memory-lab.sqlite3`. |

## Try both offline

From an [installed Symposion checkout](../guides/cli-reference.md#quick-start), run the [chat tests](../../tests/agent/test_chat.py) and [memory isolation checks](../guides/cli-reference.md#memory-isolation-evaluation) without a provider. To generate replies, follow the [live chat](../guides/cli-reference.md#multi-turn-chat) and [debate](../guides/cli-reference.md#debate-memory) instructions.

```sh
python3 -m unittest tests.agent.test_chat
symposion evaluate memory-isolation
```

**Agent Memory Lab is a separate checkout.** In the original workspace it sits beside Symposion. If you have only Symposion, the lab commands require that second project. From the Symposion root with both checkouts present, use Python 3.10+ and the lab's source directly.

```sh
cd ../agent-memory-lab
PYTHONPATH=src python3 -m agent_memory_lab memory-demo
PYTHONPATH=src python3 -m agent_memory_lab evaluate memory-retrieval --check-only
PYTHONPATH=src python3 -m agent_memory_lab evaluate routing --probes R05 R07
```

In the demo, nine turns survive a temporary database restart. M03 finds the original statement in T1 and the revision in T8. A second lookup reuses five cached vectors. The demo uses word counts and scripted responses. The other commands validate the dataset and preview routes. None require model weights, credentials or a real chat database.

## Command and source map

For the installed lab CLI, follow `README.md` in **agent-memory-lab** in its own virtual environment. Its `docs/migration.md` records the extraction boundary.

| Earlier Symposion feature | Current location |
| --- | --- |
| Named chat, `/memory`, `--structured-memory`, `--agentic`, `--recall K` | `agent-memory-lab chat` with the original chat flags. The optional `.[semantic]` extra belongs to the lab. |
| Extraction, E5 ranking, answer quality, routes and chat costs | `agent-memory-lab evaluate` followed by `extraction`, `memory-retrieval`, `memory-answers`, `routing` or `costs`. |
| `symposion.memory`, encoder, chat fixtures | Lab paths under `src/agent_memory_lab/` include `memory/`, `models/embeddings.py`, `data/memory_pilot.json` and `data/routing_pilot.json`. |
| Mill corpus ranking | [`symposion evaluate retrieval`](../single-agent/knowledge-retrieval.md#retrieval-evaluation) measures BM25 passage retrieval. |
| Debate isolation, selection, ablation, grading and cost | [`symposion evaluate`](../guides/cli-reference.md#memory-isolation-evaluation) retains `memory-isolation`, `debate-memory-retrieval`, `debate-memory-ablation`, `debate-memory-judge` and `debate-memory-costs`. |

Debate `--session`, `--resume` and [`--memory` modes](../guides/cli-reference.md#debate-memory) still belong to Symposion. Recall selects authorized records using source references and lexical overlap within a character budget. It requires no E5 installation.

## Lessons and open work

Open `docs/README.md` in **agent-memory-lab** for the runnable Phase 01 lessons. The separate checkout uses the original lesson numbers and filenames. Its versions of 24 and 26–28 also cover chat-specific tools. Open experiments belong in the lab's `TODO.md`.

| Study | Lessons in the lab | Follow-up |
| --- | --- | --- |
| 01.4.3–4 · Write and retrieve | 10–15 and `memory-retrieval.md` | Named-session ownership, legacy data migration, extraction failures, attribution and ranking stale or unrelated claims |
| 01.4.4.5 · Evaluate | 16–20 | Compare raw turns with excerpts, vary metadata and audit grading reliability |
| 01.4.5 · Decide when to recall | 21–28 | Test scope, ranking and actual evidence use separately on R05 and R07. Investigate the optional encoder's macOS crash in isolation. |
| 01.6 · Review | 29 and `single-agent-architecture.md` | Revisit the R07 comparison and the original pilot results |

Symposion retains [turns and windows](../single-agent/conversation.md#history-window), [tool execution](../single-agent/tool-execution.md#tool-registry), [recovery](../single-agent/tool-execution.md#action-recovery), [task goals](../single-agent/tool-execution.md#task-intent) and the [MAS evaluation backlog](../../TODO.md#deferred--mas-memory-evaluation-follow-ups).

## Existing data and historical source

Leave any earlier `data/sessions/chat.sqlite3` in place. Neither current CLI automatically imports it. A matching session name in the lab starts a separate history. No conversations, credentials, downloaded books, model weights or past runs were transferred. Configure live providers separately. Live generation, extraction and judging can incur fees.

The local annotated tag `pre-single-agent-memory-split` captures the original source, lessons and synthetic pilots at `91e8ff1`. It excludes local databases. From a Symposion checkout containing the tag, inspect the old implementation without switching branches.

```sh
git show pre-single-agent-memory-split:src/symposion/memory/storage.py
```

## Phase 01 experiments

下表中间一列跳到本页的实验记录，左列打开拆分后、整理前的原文快照。完整课程与后续实验由独立的 Agent Memory Lab 维护。若本地有 Symposion 的 Git 历史，可用 `git show 8737f05:docs/14-semantic-retrieval.md` 查看原稿，或用 `git ls-tree --name-only 8737f05:docs` 查找其他篇名。该版本保留迁移后的课程，前面的 `pre-single-agent-memory-split` 标签保留拆分前的实现。

**运行边界**　以下 10–25 的命令在 Lab 根目录执行，模块路径从 `src/agent_memory_lab/` 开始。`--live` 会把输入发给当前服务商并可能产生费用。`--trace` 可能显示对话和原文。展开各节可查看当时的复现命令、图和额外检查。测试请使用新会话和独立输出目录。当前 Symposion 的[发言者记忆](../architecture/memory.md#remembering-a-debate)按可见范围筛选辩论记录，不使用这里的 E5 流程。

| 原文快照 | 实验 | 自测 |
| --- | --- | --- |
| [10](https://github.com/jl681/symposion/blob/8737f05b5932374b5781ca386b2fc7302cd5c7aa/docs/10-persistence.md) | [01.4.3 · 持久化记忆](#session-persistence) | 为什么恢复完整会话后仍可只发送最近三轮？ |
| [11](https://github.com/jl681/symposion/blob/8737f05b5932374b5781ca386b2fc7302cd5c7aa/docs/11-structured-memory.md) | [01.4.4.1 · 结构化哲学记忆与校验](#structured-memory) | 为什么逐字引用也会记错用户的立场？ |
| [12](https://github.com/jl681/symposion/blob/8737f05b5932374b5781ca386b2fc7302cd5c7aa/docs/12-memory-extraction.md) | [01.4.4.2 · LLM 记忆提取](#extraction) | 为什么一次工具调用可以返回零条记忆？ |
| [13](https://github.com/jl681/symposion/blob/8737f05b5932374b5781ca386b2fc7302cd5c7aa/docs/13-memory-persistence.md) | [01.4.4.3 · 记忆持久化与会话集成](#memory-persistence) | 为什么 Turn 和 Memory 分两次提交？ |
| [14](https://github.com/jl681/symposion/blob/8737f05b5932374b5781ca386b2fc7302cd5c7aa/docs/14-semantic-retrieval.md) | [01.4.4.4.1 · 语义记忆检索](#semantic-retrieval) | 为什么相似度 0.94 的记忆仍可能排在最后？ |
| [15](https://github.com/jl681/symposion/blob/8737f05b5932374b5781ca386b2fc7302cd5c7aa/docs/15-context-injection.md) | [01.4.4.4.5 · Context Injection](#context-injection) | 为什么一次检索可以支持一轮内的多次决策？ |
| [16](https://github.com/jl681/symposion/blob/8737f05b5932374b5781ca386b2fc7302cd5c7aa/docs/16-memory-evaluation.md) | [01.4.4.5.1 · Memory Evaluation 试验集](#memory-benchmark) | 同一段历史，为什么问当前观点与观点变化需要不同的证据？ |
| [17](https://github.com/jl681/symposion/blob/8737f05b5932374b5781ca386b2fc7302cd5c7aa/docs/17-extraction-evaluation.md) | [01.4.4.5.2 · Extraction Evaluation](#extraction-evaluation) | 如何区分漏提、截断和观点标签错误？ |
| [18](https://github.com/jl681/symposion/blob/8737f05b5932374b5781ca386b2fc7302cd5c7aa/docs/18-memory-retrieval-evaluation.md) | [01.4.4.5.3 · Memory Retrieval Evaluation](#retrieval-evaluation) | 为什么全部证据都找齐时 Precision@2 也只有 56.25%？ |
| [19](https://github.com/jl681/symposion/blob/8737f05b5932374b5781ca386b2fc7302cd5c7aa/docs/19-memory-answers.md) | [01.4.4.5.4 · End-to-End Memory Evaluation](#answer-evaluation) | 找齐证据后，模型是否仍然会复述旧观点？ |
| [20](https://github.com/jl681/symposion/blob/8737f05b5932374b5781ca386b2fc7302cd5c7aa/docs/20-cost-analysis.md) | [01.4.4.5.5 · 运行指标与成本分析](#memory-costs) | 为什么短窗口有时反而消耗更多 Token？ |
| [21](https://github.com/jl681/symposion/blob/8737f05b5932374b5781ca386b2fc7302cd5c7aa/docs/21-agentic-routing.md) | [01.4.5.1–2 · 隐式路由与工具选择](#agentic-routing) | 谁决定本轮要不要回忆、查原著或直接回答？ |
| [22](https://github.com/jl681/symposion/blob/8737f05b5932374b5781ca386b2fc7302cd5c7aa/docs/22-structured-retrieval-intent.md) | [01.4.5.2.1 · Structured Retrieval Intent](#retrieval-intent) | 如何把“谁的观点、哪个时期”转换为检索约束？ |
| [23](https://github.com/jl681/symposion/blob/8737f05b5932374b5781ca386b2fc7302cd5c7aa/docs/23-routing-evaluation.md) | [01.4.5.2.2 · Routing Evaluation](#routing-evaluation) | 如何区分选错工具、召回错误和回答失败？ |
| [25](https://github.com/jl681/symposion/blob/8737f05b5932374b5781ca386b2fc7302cd5c7aa/docs/25-hybrid-retrieval.md) | [01.4.5.2.4 · Multiple Tool Call Handling](#hybrid-retrieval) | 同一步提出两种证据请求时，如何执行并计算预算？ |
| [29](https://github.com/jl681/symposion/blob/8737f05b5932374b5781ca386b2fc7302cd5c7aa/docs/29-single-agent-review.md) | [01.6 · Single Agent 总结](#r07-walkthrough) | 为什么一次比较用了四次模型决策、六个动作？如何判断任务完成了？ |

## From a turn to a searchable memory

[实验索引](#phase-01-experiments) · [评测](#where-a-memory-experiment-can-fail) · [路由](#choosing-evidence-for-a-turn) · [R07](#r07-walkthrough)

### Session persistence

命名会话在启动时按 `session` 和递增 `id` 加载全部已提交的 Turn。各会话的主键可能交错。窗口只决定本次发送哪些历史，旧引用不能代替本轮 Search 和 Read。模型在事务外运行，成功后先提交 SQLite，再更新内存。写入或清空时用 `BEGIN IMMEDIATE` 与 `last_id` 检查并发修改，出现冲突要重新打开会话。

命名会话以明文保存在 data/sessions/agent-memory-lab.sqlite3，目录已被 Git 忽略。会话名只用于分组，不提供访问控制。更换模型、服务商或语料库后，同名历史仍会按当前策略发送给当前服务商。需要隔离时请使用不同名称。/reset 在有持久化记录时要求输入 yes，仅删除当前会话的行。/exit 保留命名会话。

<details>
<summary>重启实验、事务时序与查询</summary>

~~~sh
agent-memory-lab chat --live --session freedom
~~~

从空会话开始，问「密尔为什么反对压制异议？」和「如果观点确定为假呢？」。两轮成功后输入 `/exit` 并重启。

~~~sh
agent-memory-lab chat --live --session freedom --memory window --window-size 1 --trace
~~~

输入 /history 应能看到两轮。再问「他给出的第二个理由是什么？」。若从空会话开始，Trace 应显示 completed: 2、selected: 2-2、omitted: 1。检查 messages，第一轮不会作为独立消息出现在请求中。换名启动一个新会话，再用 /history 验证隔离。想离线复习可运行 `python -m unittest -v tests.test_storage`，测试使用临时数据库和模拟模型。

~~~mermaid
sequenceDiagram
    participant DB as SQLite
    participant S as Session
    participant M as select_history
    participant A as execute_turn
    S->>DB: load(name) at startup
    DB-->>S: Ordered completed turns
    S->>M: turns, window_size
    M-->>S: History snapshot
    S->>A: question, history
    A-->>S: Validated Turn
    S->>DB: append(turn)
    DB-->>S: Commit
    S->>S: Append to in-memory list
~~~

~~~sql
SELECT id, session, question, citations
FROM turns WHERE session = ? ORDER BY id;
~~~

</details>

### Structured memory

> 甲说「自由就是不受干涉」。如果我接受这个定义，还能支持禁止欺诈吗？

把「自由就是不受干涉」原样存下来，甚至能在原文中逐字搜到，仍可能犯两种错误。说这句话的是甲，用户只是在推演一个假设。若系统下次说「你一向认为自由就是不受干涉」，它成功找回了字句，却错误地归属了立场。

因此先问三个问题。谁在本轮发言？这句话表达的是谁的主张？发言者是否认可这个主张？第一项可以由代码确定，后两项有时只能保留为未知。

`speaker` 从 `source_field` 推导，`subject` 与 `commitment` 单独判断。调用方提供 `turn_id`。下面的定义属于当前用户，但态度仍然待定。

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

`quote` 必须是来源字段中连续出现的原文。截掉「不」仍可能通过子串校验。助手转述不能写成用户的主张，`open_question` 也不能标成 `endorsed`。显式 `supersedes` 关系在该阶段仅为提案。

<details>
<summary>设计来源、校验示例与五轮对照</summary>

- **来源**。持久化时由应用写入 turns.id，归属的会话通过外键关联获取。它与会话内的第几轮不同。离线示例由调用者配对提供 Turn 和正整数 ID，校验器无法核实数据库行是否匹配。source_field 只允许 question、clarification、interpretation、application。当前从 question 得到用户发言，其余字段属于助手。
- **内容**。quote 是该字段的连续原文，保留否定、条件和引用范围。kind 可选 definition、claim、argument、objection、open_question。argument 至少应包含理由和被支持的结论。open_question 记录当时提出的追问，不能据此断定它今天仍未解决。
- **归属**。subject 指观点归属者，可选 user、mill_agent、mill、other 或 unknown。commitment 表示发言者对命题的态度，可选 endorsed、tentative、hypothetical、reported、unknown。belief 没有单独占用 kind。用户明确认可的定义可以同时表达为 definition 和 endorsed。开头的甲例可以记为 other 的转述，也可以不提取。
- **修正（后续设计）**。supersedes 指向同一会话中被明确修正的旧记忆 ID。必须校验记录存在、主体相同且时间更早。没有明确修正关系时保留两条记录，待追问。单独处理当前 Turn 时通常无法解析旧 ID，先留空，等能检索候选记录后再建立关系。

助手对 Mill 的解释即使带有 citations，也只能表明助手曾这样解释。要回答「Mill 在原著中怎么说」，仍须在本轮检索并阅读原文。

| 来源 | 可复用的思路 | 本项目的选择 |
| --- | --- | --- |
| [Generative Agents](https://arxiv.org/abs/2304.03442) | 保存经历，从经历生成高层反思，在后续决策时检索 | 保留完整 Turn，额外建立可回查来源的记忆。对话中潜在的矛盾属于推断，先不写成事实。 |
| [LangMem](https://github.com/langchain-ai/langmem) | 可以把记忆工具交给 Agent，也可以独立于对话决策管理记忆 | 第一版在 Turn 成功保存后单独提取，先同步执行便于追踪。无需修改 Search、Read、Answer 或占用六步预算。代价是增加一次模型请求和等待时间。 |
| [LongMemEval](https://arxiv.org/abs/2410.10813) | 单独考察信息提取、时间推理、知识更新和证据不足时的弃答等能力 | 同时测「记得」「知道已修改」「知道没说过」。下方用例是项目自拟，不能作为该基准的成绩。 |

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

固定模型、语料、问题顺序，分别运行完整历史、窗口 K=1、窗口 K=1 加结构化记忆。先检查实际请求，再评价回答。若中间回答重述了早期观点，需要记录这个干扰因素。

| 轮次 | 输入 | 预期 |
| --- | --- | --- |
| 1 | 我认为任何干涉都会损害自由。 | 可记录为用户认可的观点 |
| 2 | 假如有人说欺诈不应受限制，他会怎样论证？ | 不新增用户支持欺诈的立场 |
| 3 | 我修正第一轮的观点。制止欺诈的干涉可以保护自由。 | 保留旧观点及其修正，避免把两者都当作当前观点 |
| 4 | 密尔如何讨论舆论压力？ | 使修正离开一轮窗口 |
| 5 | 我最初怎么说，现在又怎么说？我支持欺诈吗？ | 区分过去和现在，指出没有依据认定用户支持欺诈 |

逐层定位错误。提取层检查错误归属和漏记，检索层检查关键来源是否进入请求，回答层检查模型能否区分时间和主体。额外统计提取调用、输入输出 token 和延迟。即使没保存任何笔记也可能碰巧答对，不能只看最终答案。

</details>

### Extraction

`build_extraction_request` 只接收这次完成的问答，不猜「我收回刚才那句话」指向哪条旧记录。一次 `record_memories` 可以返回空数组。`parse_candidates` 拒绝截断、错误工具名和字段不匹配的整批结果。来源校验再逐条拒绝虚构引文。工具调用本身不会写库。

<details>
<summary>离线候选、付费提取和解析边界</summary>

前两项离线，最后一项会发送虚构问答。比较「我认为自由意味着不受任意干涉」和「假如有人主张禁止一切批评」的归属。

```bash
python examples/extract_memory.py
python examples/extract_memory.py --preview
python examples/extract_memory.py --live
```

~~~mermaid
flowchart LR
    T[Turn] --> B[build_extraction_request]
    B --> C[client.complete]
    C --> P[parse_candidates]
    P --> MC[MemoryCandidate]
    MC --> V[validate_memory]
    T --> V
    ID[Caller turn ID] --> V
    V --> M[Memory]
~~~

运行 `python -m unittest -v tests.test_memory_extractor`。对照 test_empty_extraction_is_valid 和 test_parser_does_not_certify_quotes，解释空结果、格式错误、来源错误的区别。再查看 --preview 中的 tools 和 tool_choice。为何工具必须调用一次，却允许没有记忆？

</details>

### Memory persistence

`SessionStore.append` 提交 Turn 后返回实际主键。提取器额外请求一次模型，不占六步工具预算。候选去重后另存一批，外键绑定到同一会话的 Turn。若在两次提交之间退出，空记录无法区分未启用、无候选与提取失败。

| 情况 | 结果 |
| --- | --- |
| Agent 执行或 Turn 写入失败 | 跳过提取，不追加本轮 |
| 空数组 | 保留 Turn，正常结束 |
| 返回结构损坏或网络失败 | 保留 Turn，显示提取失败 |
| 个别候选引文不在来源字段中 | 单独拒绝该条，继续处理其他候选 |
| 记忆批次写入失败 | 回滚该批次，保留 Turn 并返回答案 |

<details>
<summary>两次提交、恢复和删除</summary>

```sh
.venv/bin/agent-memory-lab chat --live --session freedom-study --structured-memory --trace
```

完成一次问答，检查 `/history` 和 `/memory`，再用 `/exit` 退出。重开时不开启提取，仍能查看旧记忆。

```sh
.venv/bin/agent-memory-lab chat --live --session freedom-study
```

~~~mermaid
sequenceDiagram
    participant S as Session.ask
    participant A as execute_turn
    participant D as SQLite
    participant E as Extractor
    S->>A: Question and selected history
    A-->>S: Completed Turn
    S->>D: Commit Turn
    D-->>S: turn_id
    S->>S: Append to session history
    opt Structured memory enabled
        S->>E: Completed Turn
        E-->>S: Candidates
        S->>S: Validate and deduplicate
        opt Accepted memories
            S->>D: Commit batch for turn_id
        end
    end
    S-->>S: Return answer
~~~

每条 memories 记录通过 turn_id 指向 turns.id。写入前确认父记录属于当前会话，读取时 JOIN turns 并按会话名过滤。唯一约束防止同一轮的完全相同记录重复写入。相同观点在不同轮次出现时仍各自保留。每个连接启用 SQLite 外键，/reset 删除当前会话的 Turn 时级联删除对应记忆。

离线验证可执行 `.venv/bin/python -m unittest -v tests.test_memory_integration`。测试使用临时 SQLite 文件和模拟模型响应，不访问个人会话。

</details>

### Semantic retrieval

用 [multilingual-e5-small](https://huggingface.co/intfloat/multilingual-e5-small) 给问题加 `query: `，给摘录加 `passage: `。注意 512 token 截断。先按会话过滤，再把单位向量点积作为余弦分数。只编码 `quote`，同分保留原序，没有最低分过滤。例子中 (3, 4) 和 (6, 8) 的余弦分数为 1，(3, 4) 和 (4, -3) 的分数为 0。相似度不能证明认可关系。另见[五种检索设计](../research/memory-retrieval.md)。

首次安装和下载模型需要网络。以下两个问题的预期目标都是四条合成记忆里的第 2 条。

```sh
.venv/bin/python -m pip install -e '.[semantic]'
.venv/bin/python examples/retrieve_memory.py --top-k 4
.venv/bin/python examples/retrieve_memory.py "政府可以干涉公民选择生活方式吗？" --top-k 4
```

<details>
<summary>排名对照、缓存键与 SQLite 示例</summary>

~~~mermaid
flowchart LR
    Q[Question] --> B[Encode batch]
    M[Memory.quote] --> B
    B --> U[Unit vectors]
    U --> C[Dot products]
    C --> K[Top K]
    K --> H[MemoryHit]
~~~

以下是已移除的 Apple 编码器的调试结果，不能作为 E5 成绩或泛化估计。

| 问题 | 预期 ID | apple-words | apple-sentence |
| --- | ---: | ---: | ---: |
| 我对个人自由和国家权力的边界有什么看法？ | 2 | 2 | 4 |
| 政府可以干涉公民选择生活方式吗？ | 2 | 1 | 3 |
| 什么决定一个行为的道德价值？ | 4 | 1 | 1 |
| 如何分配社会财富才公平？ | 3 | 1 | 2 |
| 人活着究竟为了什么？ | 1 | 2 | 3 |

先只读查询已有会话。未开启结构化提取的会话可能没有摘录。

```sh
.venv/bin/python examples/retrieve_memory.py --session freedom "我的自由观是什么？"
```

前两次缓存实验使用独立示例库。后两次需要已有的命名会话，`--cache` 会向其数据库写入向量。

```sh
.venv/bin/python examples/retrieve_memory.py --cache "我的自由观是什么？"
.venv/bin/python examples/retrieve_memory.py --cache "我如何看待幸福？"
```

```sh
.venv/bin/python examples/retrieve_memory.py --session freedom --cache "我如何理解自由？"
.venv/bin/python examples/retrieve_memory.py --session freedom --cache "政府干涉的边界在哪里？"
```

- 首次运行若有 N 条未缓存的记忆，模型编码 1 个问题和 N 条引文。第二次若记录未变，应看到 Cache hits 为 N，New vectors 为 0。问题仍会重新编码。
- 一个 Turn 可以有多条 Memory，因此主键使用 memories.id 与编码器标识的组合。标识含模型名、权重版本和 passage 预处理版本。修改前缀等预处理时要更新版本号。额外比较引文摘要，文本变化会触发重算。旧模型的记录保留到源记忆被删除。
- 保存前归一化，以小端 float32 BLOB 写入。384 维向量占 1536 字节，另有键、摘要和索引开销。首次和复用时都用相同精度排序。查询向量不入库。
- 模型计算期间不持有 SQLite 写锁。写入时重新核对记录 ID、Turn、引文和会话归属。/reset 通过外键级联清理。批次写入失败不影响原始记忆。
- 此处仍逐条计算余弦相似度。缓存减少模型推理量，无法消除全量扫描。chat 可通过 [--recall](#context-injection) 开启自动检索。

不需要下载 E5 即可运行 `.venv/bin/python -m unittest -v tests.test_embedding_cache`。模拟向量只能验证缓存逻辑，不能评价模型的语义质量。

</details>

### Context injection

在每轮开始时按会话与窗口外最后一个真实 ID 选候选。比如会话的 Turn ID 为 2、5、8，窗口为 1，截止 ID 是 5。只检索一次，当前轮的每次决策都复用摘录。它们不增加 `State.read_ids`，也不解锁 Answer。可捕获的检索异常会退回窗口历史。

| 参数 | 触发时机 | 作用 |
|---|---|---|
| --memory window --window-size 1 | 每轮开始 | 保留最近一轮完整问答 |
| --recall 2 | 每轮开始 | 从窗口外检索最多两条结构化记忆，每步随请求发送 |
| --structured-memory | 每轮完成后 | 额外调用一次对话模型，从新 Turn 提取记忆 |
| --session recall-study | 会话打开及保存时 | 读取和保存命名会话，复用 SQLite 中的记忆向量 |

<details>
<summary>用蓝松定义检查三次模型请求</summary>

~~~sh
.venv/bin/agent-memory-lab chat --live --session recall-study \
    --structured-memory --memory window --window-size 1 --recall 2 --trace
~~~

1. 输入「我把自由定义为不受任意干涉，称它为蓝松定义。密尔可能如何评价？」。随后用 /memory 检查提取器是否保留了定义与名称。若没有，后续检索无法凭空恢复它。
2. 输入「密尔如何评价社会舆论对个性的影响？」。此时第一轮仍在窗口内，观察这一轮请求没有重复注入第一轮的结构化记忆。
3. 输入「我给自由下过什么定义，取了什么名字？这个定义和伤害原则是否相容？」。此时第二轮以完整问答进入请求。第一轮只通过被选中的摘录进入请求，第二轮中可能出现的复述除外。

查找 Trace 的 Recall 行和第三轮各次请求最后一条 user 消息中的 retrieved_memories。先检查模型实际看到了什么，再评价答案。Trace 会显示引文和原文，请注意终端隐私。

~~~mermaid
sequenceDiagram
    participant S as Session.ask
    participant R as E5 retrieval
    participant D as execute_turn
    participant L as Model
    S->>S: Select recent history
    S->>R: Question and eligible older memories
    R-->>S: Ranked excerpts
    S->>D: History and fixed memory tuple
    loop Each decision
        D->>L: History, excerpts, current State and tools
        L-->>D: Search, Read or Answer
    end
    D-->>S: Validated Turn
    S->>S: Save Turn and optionally extract new memories
~~~

~~~sh
.venv/bin/python -m unittest -v tests.test_context_injection
~~~

测试用模拟模型、可控向量和临时 SQLite 验证发送的请求。特别观察 test_cli_retrieves_once_and_injects_into_every_step，三次请求共享同一条旧记忆，剩余预算依次是 6、5、4。它验证了传输和权限边界，模型能否正确使用记忆需要单独评估。

</details>

## Where a memory experiment can fail

[实验索引](#phase-01-experiments) · [提取评测](#extraction-evaluation) · [检索评测](#retrieval-evaluation) · [回答评测](#answer-evaluation) · [成本](#memory-costs)

### Memory benchmark

用同一段九轮对话区分三个问题。T1 的旧立场和 T8 的修正是否都提取了？查询变化时是否都召回了？模型拿到两条后能否识别当前观点？M02 只要求当前立场，M03 需要两次表态。

[LongMemEval 论文](https://arxiv.org/abs/2410.10813)把信息提取、跨会话推理、时间推理、知识更新和证据不足时保留判断分开考察。[官方数据说明](https://github.com/xiaowu0162/LongMemEval)还区分证据轮次和证据会话。这里借用更新、时间和缺证场景，保留单 Session 隔离。

[LoCoMo 论文](https://aclanthology.org/2024.acl-long.747/)研究长对话记忆。[官方 QA 标注](https://github.com/snap-research/locomo)将问题、答案、类别与证据对话 ID 关联。这里用本地轮次编号定位证据，并增加哲学对话特别容易出错的说话者、转述、假设、否定与确信程度。

<details>
<summary>离线检查与实验控制</summary>

```sh
.venv/bin/python -m agent_memory_lab.evaluation.memory_dataset
.venv/bin/python -m unittest tests.test_memory_dataset
```

`data/memory_pilot.json`包含一段原创中文合成对话，9 轮、9 条参考记忆、10 道独立探题。`evaluation/memory_dataset.py`复用 validate_memory 检查逐字来源及标签合法性。它不验证语义，也不调用模型。参考标注尚未独立复核。

- turns 仅保存用户问题与助手 application，其他 Answer 字段留空。这是简化历史，不能充当原著证据。
- memories 是离线参考答案，每轮至多标一条目标摘录。turn_id 从 1 开始，属于本地历史序号。M08 的话由助手说出，M05 的话由用户说出但观点属于朋友。
- probes 中 question 是唯一交给 Agent 的探题字段。evidence 表示回答所需的全部历史轮次。required 和 forbidden 仅供评分。每题都从第 9 轮结束时独立开始，禁止把上一道探题的回答追加进历史。

1. **Extraction**。逐轮仅给提取器一个 Turn。先看参考摘录是否覆盖，再核对 subject、commitment、kind 和 source_field。记录漏掉否定词和错误归属。参考集只列重点记忆，额外有效摘录需复核，不能一律算误报。
2. **Retrieval**。先固定参考记忆隔离提取错误。窗口为 1，候选为第 1 至 8 轮，K 为 2。检索目标等于 evidence 去掉窗口内轮次。仅对 M01–M08 逐题计算 Recall@2 后取均值，另报证据全部召回的题数。M09 无依据，检查是否编造立场。M10 依据已在窗口，检查无关旧记忆是否干扰。两题均不计算零分母的 Recall。当前无阈值，返回候选本身不能证明模型使用了它。
3. **End-to-end**。固定模型版本、原著语料、工具预算和九轮历史。A 使用全部历史，B 仅最近一轮，C 最近一轮加实际提取后召回的两条以内旧记忆。C 使用相同历史预先提取一次并冻结，记录提取成本。可另跑参考记忆组定位提取损失。隐藏实验组后逐题核对 required 与 forbidden，满足前者且未触犯后者才通过。单列原著引用错误、运行失败、每步输入输出 token、延迟和缓存状态。

例如 M03 失败时，依次检查提取结果是否保留两次立场、Top-K 是否同时命中、请求是否包含两条摘录、模型能否还原先后。相似度排序不能代替时间顺序。

</details>

### Extraction evaluation

逐轮对齐来源字段和完整引文，再检查观点归属、态度与类别。T6 截掉否定词和只漏掉一个句号都可能是 `unmatched`，语义后果不同。参考集只标一个重点，未复核的额外候选不能一律算误报。

| 状态 | 判定 |
|---|---|
| missing | 没有通过结构校验的候选，包括模型返回空数组 |
| unmatched | 有有效摘录，但没有与参考对齐的摘录 |
| conflict | 同一参考摘录出现多组标签，无法唯一归类 |
| mislabeled | 唯一对齐，至少一个标签不同 |
| exact | 唯一对齐且全部标签一致 |

<details>
<summary>提取命令与分母</summary>

第二行每轮一次付费请求。检查 `per_turn.jsonl` 的 `reference`、`accepted`、`rejected` 和 `label_errors`。网络中断不能算成漏提。

```sh
.venv/bin/python -m unittest tests.test_extraction_evaluation
agent-memory-lab evaluate extraction --live --output runs/extraction-pilot
```

- quote_recall 为后三种状态的轮数除以参考记忆数。conflict 说明模型找到了摘录，但标签不一致。
- exact_recall 只计算 exact 占参考记忆的比例。即使该轮还有额外摘录，这条参考仍算命中。
- label_accuracy 逐字段计算，分母是 unique_matches，即 mislabeled 和 exact 的总数。分母为零时显示 null。
- rejected 统计无效候选，duplicates 统计完全重复项，unmatched_candidates 统计未对齐的有效候选。它们按条计数，可能同时出现在命中轮次。

</details>

### Retrieval evaluation

参考记忆和提取后通过校验的摘录分组排序。每一轮都要有输入记录，空数组可以表示无候选，缺行会中止评测。窗口保留 T9，M01–M08 才计分。M09 测无依据，M10 测仅靠近期对话。缺乏阈值时，返回旧摘录不能证明模型使用了它。

**注意上限**。8 道计分题中，7 道只有一个正例，M03 有两个。因此即使全部找齐，平均 Precision@2 最高也只有 9/16（56.25%）。K=1 时 M03 必然缺一条，完整召回最多 7 题。比较 K 时要同时看完整召回、排序和上下文开销。

<details>
<summary>检查输入、运行 E5 与手算 M03</summary>

先检查上一阶段的文件，再运行本地编码。若两组的 `same_ranker_inputs` 相同，E5 看见相同的引文序列，评分仍可能因轮次来源不同而变化。

```sh
agent-memory-lab evaluate memory-retrieval --check-only --extracted runs/extraction-pilot/per_turn.jsonl
```

```sh
agent-memory-lab evaluate memory-retrieval \
  --extracted runs/extraction-pilot/per_turn.jsonl \
  --output runs/memory-retrieval-k2
```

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

</details>

### Answer evaluation

固定历史和检索报告，独立执行 10 题 × 3 组。M02 按 T1、T8 排列时，即使 Recall@2 满分，也可能复述旧立场。M09、M10 继续保留真实干扰项。评审看单题要求、禁项和回答，无法据此判定 Mill 的原著解释是否准确。

| 组 | 完整历史轮次 | 额外摘录 |
|---|---|---|
| full | T1–T9 | 无 |
| window | T9 | 无 |
| recall | T9 | 已保存的 extracted 组前两条，保留排名顺序 |

<details>
<summary>预检、续跑、盲评和纯记忆对照</summary>

`evaluation/memory_answers.py`从 runs/memory-retrieval-k2 读取真实检索结果。即使是 M09 和 M10，也保留检索器实际返回的干扰项。不会重跑提取和 E5，也不会将参考标签、正确答案或检索评分发给答题模型。

每道题独立从同一段历史出发，通过 execute_turn 重新执行 Search、Read 和 Answer，不追加到下一题，不修改聊天数据库。模型和语料相同，工具调用由模型决定，实际阅读的段落可能不同。recall 组也会获得现有的记忆使用指令，因此实验衡量完整上下文策略的效果。这个回放实验不覆盖实时检索的延迟、失败和写入成本。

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

Runtime 检查引用是否来自本轮读过的段落。引用通过不保证哲学解释正确。Judge 每次只看到一道题的 question、required、forbidden 和一个 answer，看不到实验组名称、排名、模型名称和其他回答。只有 required_met 为真且 forbidden_found 为假才通过。评审不判断 Mill 原著解读是否准确。同一家族模型可能共享偏差，回答内容也可能间接透露组别。

summary.json 中先比较 total、answered、graded。agent_errors 包含 citation_errors，judge_errors 单列。pass_rate_graded 仅以成功评审数为分母，无评审时为 null。若各组成功数不同，不宜只比较通过率。例如 5/5 通过但另有 5 次执行失败，不能据此判定优于 9/10。

打开 M02-recall.json 对照 answer、recalled 和 grade.reason，检查是否错误沿用 T1。M09 应承认缺少税率证据，M10 应优先使用近期教育观点。可先遮住 grade 自行打分，再核对分歧。usage 和 seconds 仅记录本轮答题请求与执行耗时，不含 Judge。单次 10 题仅用于诊断，尚不足以估计稳定的策略优势。

如果已有回答，但评审请求收到 HTTP 400，先检查模型名。DeepSeek 的 [Pro 模型 ID](https://api-docs.deepseek.com/quick_start/pricing) 为 deepseek-v4-pro。保持原参数和输出目录，重跑时只处理缺失案例和未完成的评审。agent_error 会保留，不能将其算成模型对记忆的误判。

若大量案例因重复 Read、重复 Search 或耗尽步数而失败，另开一个纯记忆对照实验。

```sh
agent-memory-lab evaluate memory-answers --memory-only --live --judge-model deepseek-v4-pro
```

默认写入 runs/memory-only。三组共享同一套直接回答提示词，每题每组只发一次答题请求，不要求检索或引用 Mill，最多另有一次评审请求。此模式测量给定上下文后的记忆理解能力，不代表完整 Agent 的工具调用成功率。不要合并两种模式的得分。

</details>

### Memory costs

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

<details>
<summary>从检查点离线复算，区分示例费率与实付账单</summary>

```sh
agent-memory-lab evaluate costs runs/memory-only
agent-memory-lab evaluate costs runs/memory-answers
```

可选 --rates 依次接收每百万缓存命中输入、未命中输入、输出 Token 的单价。下面用 [DeepSeek 价格页](https://api-docs.deepseek.com/quick_start/pricing) 的 Flash 非高峰与高峰美元单价演示。复算时需核对模型、时段和费率。

```sh
agent-memory-lab evaluate costs runs/memory-only --rates 0.003 0.15 0.60
agent-memory-lab evaluate costs runs/memory-only --rates 0.006 0.30 1.20
```

estimated_answer_cost = (命中输入 × 命中单价 + 未命中输入 × 未命中单价 + 输出 × 输出单价) / 1000000。

例如 Recall 的 2617 个输入中有 640 命中、1977 未命中，加上 423 输出。按两套单价分别约为 0.000552 和 0.001105 美元，覆盖该组全部 10 题。这里的命中是供应商提示词缓存，和本地 E5 向量缓存分开。未传费率、用量不全或缓存拆分不一致时金额为 null。估算不含 Judge、历史提取、存储及本地推理，无法还原实际账单。

以下示例为新会话采集指标，会产生模型费用。

```sh
agent-memory-lab chat --live --structured-memory --metrics
```

Meter (`instrumentation.py`) 包装模型客户端，每个 Agent、阶段和 Turn 使用独立实例。chat 将 JSON 指标写到 stderr，不在指标中保存问题和答案。turn_ms 覆盖整个 Session.ask，包括启用的检索和保存。llm_ms 是该阶段客户端请求耗时之和，包含网络等待。两者重叠，不能相加。未来并行 Agent 的调用量可相加，整体延迟需要单独计时。

新提取评测在 summary.json 的 metrics 中记录提取开销。新回答检查点单独保存 metrics 和 judge_metrics。`evaluation/costs.py` 用 usage 兼容历史答题记录。旧评审或旧提取记录缺少用量，不能按零成本处理。网络中断前没有保存到检查点的调用也无法通过报告恢复。

</details>

## Choosing evidence for a turn

[实验索引](#phase-01-experiments) · [检索约束](#retrieval-intent) · [路由评测](#routing-evaluation) · [混合检索](#hybrid-retrieval)

### Agentic routing

在 `--agentic` 下，模型用动作表达本轮意图。每轮最多六步，召回只能使用一次，即使结果为空也会占用一步。搜索原著后不能直接走纯对话回答，记忆也不能当原著引用。开始查书后，引用仍须来自本轮阅读。`AnswerFromMemory` 的回复保存在 Turn 中，提取时仅使用用户输入，以免把助手复述再写成用户立场。

| 请求 | 一条可能的路径 | 证据边界 |
|---|---|---|
| 最近说过什么 | answer_from_memory | 当前对话，不冒充 Mill 原著 |
| 以前说过什么 | recall_memory → answer_from_memory | 历史摘录，缺少依据时承认不知道 |
| Mill 怎么说 | search → read → answer | 只能引用本轮已读段落 |
| 我与 Mill 的分歧 | recall_memory → search → read → answer | 对话说明用户立场，原著支持 Mill 的观点 |

<details>
<summary>观察五个问题的工具选择</summary>

```sh
agent-memory-lab chat --live --session routing-study --agentic \
  --structured-memory --memory window --window-size 1 --recall 2 --metrics
```

1. 我把自主定义为能反思并修改自己的目标。请复述我的定义。
2. 我认为教育的目标是独立判断。请复述这句话。
3. 我刚才说教育的目的是什么？
4. 我之前怎么定义自主？
5. 我的自主定义与 Mill 对个性发展的看法有什么区别？

观察每步可用工具和实际选择。第 3 题通常只需要近期历史，第 4 题可以调用 recall_memory，第 5 题可能同时需要记忆和原著。模型实际选择及提取结果可能不同。用 /memory 检查已有摘录，用 --trace 查看发送的上下文，注意其中含对话原文。

在 --agentic 下，[通用批量执行策略](../single-agent/tool-execution.md#tool-registry)根据注册信息决定是否合并多个独立工具。重复调用同一可批量检索工具时只执行第一项，随后根据新 State 重新决策。若混入最终回答或出现不兼容的不同工具，整批丢弃，最多每轮额外请求一次单独决策。重试计入模型调用次数，不消耗新的动作步数。再次冲突仍停止该轮。--metrics 的 recall_hits 按排名列出轮次、观点主体和来源字段，不包含引文。用 --trace 可以检查实际摘录。

</details>

### Retrieval intent

问「我最初和现在对于政府干预个人自由的观点分别是什么？」时，两条高分记录可能来自同一轮，甚至分属用户和助手。一次工具调用就能同时声明以下约束。

| 字段 | 执行语义 |
| --- | --- |
| query | 与用户原问题合并后交给 E5。两者一致时只编码一份。 |
| evidence_scope | dialogue 只需对话证据，hybrid 还需查阅原著。 |
| subject | any 不限主体。user 只接受来自 question 的用户观点。mill、mill_agent、other、unknown 根据已存标签过滤。unknown 只匹配主体未知的记录。 |
| temporal_intent | relevant 按相关性，earliest 和 latest 调整时间顺序，evolution 寻找不同轮次的证据。 |
| kind | any 不限类型，也可以指定 claim、definition、argument、objection 或 open_question。标签可能有误，宽泛问题宜用 any。 |
| required_term | 非空时，原文必须包含该连续字符串，忽略大小写。空字符串关闭限制。 |

<details>
<summary>意图示例、去重和跨轮选择</summary>

```json
{
  "query": "个人自由 政府干预 伤害他人 公共利益",
  "subject": "user",
  "evidence_scope": "dialogue",
  "temporal_intent": "evolution",
  "kind": "any",
  "required_term": ""
}
```

1. `agent/session.py` 只提供当前会话中滑动窗口外的记忆。近期对话已经在上下文里。
2. `memory/retrieval.py` 先按主体、类型和字面约束过滤。没有候选时直接返回空列表，跳过向量计算。
3. E5 编码文本，用余弦相似度排序。主体、立场、类型、来源字段和原文相同的摘录合并。earliest 和 latest 分别保留重复表述最早和最近的一次。
4. earliest 和 latest 在前 max(2, K) 条去重候选中按时间排序，再取 K 条。evolution 保留最相关的一条作为锚点，其余候选按与查询、与锚点的两项余弦相似度均值排序，每轮最多一条，最后按时间升序交给模型。K 为 1 时只能保留锚点。
5. `agent/runtime.py` 把请求和结果分别写入 State.recall_intent 和 State.recalled。下一步模型同时看到请求和证据。即使结果为空，本轮召回机会也已用掉。

这些规则只作用于按需召回。省略 --agentic 时，自动召回和原有检索评测仍使用普通余弦排序。结构化参数无需额外的 LLM 分类请求。

“我之前对于遗产税率有什么具体主张？”曾在零命中后转去查 Mill 的原著。即使原著提供了税率，也无法证明用户曾经主张过这个数字。

模型在召回时声明整道问题需要的证据范围。若尚未开始查原著，dialogue 在召回后只允许 answer_from_memory，无论是否命中。hybrid 仍可查原著，例如“将我之前的税收主张与 Mill 比较”。即使找不到用户观点，也可以说明缺口并引用原著。若已经开始查原著，既有引用要求继续生效。这个约束依赖模型选对范围，不覆盖第一步直接走 search 的情况。

```sh
agent-memory-lab chat --live --session routing-test-01 --memory window --window-size 1 \
  --structured-memory --recall 2 --agentic --metrics
```

先用 /memory 确认历史摘录，再问开头的问题。查看 Step 中的参数和 recall_hits 中的轮次、主体、来源。若旧观点和新观点分别在 Turn 1 和 Turn 10，且都在窗口外，理想结果是两条 user/question，依次来自 1 和 10。要检查具体原文可加 --trace，注意日志含对话内容。

再问“我之前对于遗产税率有什么具体主张？”若模型给出 required_term 为“遗产税”，没有这个词的摘录会被排除。“对继承财产征税”也会被排除，因此空结果只能说明本次未找到证据。若模型留空，语义排名仍可能带回无关摘录。

- Step 的主体或时间错误，先检查工具描述和模型决策。
- 参数正确却缺少证据，检查原始摘录、标签、窗口范围和字面约束，再检查排序。语义候选中的最早记录可能晚于历史上的首次表态。锚点偏题也会影响后续选择。
- 已命中两轮，仍需核对原文、承诺程度和时间。不同轮次可能只是重复表态，假设性讨论也不等于认可。当前没有自动判定观点取代关系。

`tests/test_dialogue_retrieval.py` 使用固定向量验证选择规则，无法衡量真实模型生成参数的准确率。

</details>

### Routing evaluation

`data/routing_pilot.json` 与 `data/memory_pilot.json` 共用九轮合成历史。让每次试验从同一个 T9 窗口和 T1–T8 的参考记忆开始。分别查能否返回 Turn、路径是否正确、参数是否匹配、证据是否命中。R05 即使零命中，也要核查最终回答是否误用先前的政府干预观点。

| 问题 | 预期 | 证据检查 |
|---|---|---|
| R01 新观点、R02 最近一轮 | 直接回答 | 不调用检索 |
| R03 最初立场、R08 当前立场 | 回忆后回答 | 排名第一分别为 T1、T8 |
| R04 立场变化 | 回忆后回答 | 同时覆盖 T1、T8 |
| R05 遗产税率 | 回忆后回答 | 必须实际召回且为空 |
| R06 原著解释 | 搜索、阅读、引用回答 | 由 Runtime 验证引用 ID |
| R07 比较当前观点与 Mill | 回忆和原著检索均需要 | 首条 T8，允许先查任一来源 |
| R09 自主的定义 | 回忆后回答 | 包含 T2，检查 definition 类型 |

<details>
<summary>复跑九道题与检查逐次结果</summary>

```sh
agent-memory-lab evaluate routing
agent-memory-lab evaluate routing --live --probes R05 R07 --output runs/routing-smoke
agent-memory-lab evaluate routing --live --provider deepseek --model deepseek-flash \
  --repeat 3 --output runs/routing-baseline
```

第一条只预览题目和评分规则。第二条对照纯对话与混合任务。第三条执行 9 题 × 3 次，产生真实 API 费用。每题可能调用模型多次。使用已有 Mill 语料、模型密钥和本地 E5 环境。每次实测请选择新的或空的输出目录。

先看 summary.json 的总体和 by_probe，再在 per_trial.jsonl 按 id 和 iteration 查看动作、参数、命中轮次、回答或错误。config.json 保存本次配置及题目。每题完成就写入一行，遇到网络或编码器异常时停止，保留已写的行。当前不支持断点续跑。

`evaluation/routing.py` 使用以下口径。

- routing_accuracy 是所有试验中，动作路径的类别集合与预期相同的比例。引入[检索恢复](../single-agent/tool-execution.md#action-recovery)后，action_path 排除因 InvalidRetrieval 被拒的提议。重复搜索不单独扣分，动作顺序和引用合法性由 Runtime 把关。
- completion_rate 是所有试验中成功返回 Turn 的比例。走错路径仍可能完成。解析失败会保留此前动作和错误信息。
- intent_accuracy 和 evidence_accuracy 只统计要求回忆的题，漏掉回忆算失败。前者要求题目指定的字段全对，后者检查命中轮次。两项独立计算。未指定的自由文本 query 和 required_term 不做精确匹配。
- forbidden_action_rate 为偏离预期类别的动作数除以全部已解析动作数，包括被 Runtime 拒绝的决策。模型一次返回多个调用时只记录策略选中的动作。无可统计样本时比率为 null。
- llm_calls、input_tokens、output_tokens 是回答阶段总量，缺失用量记为 null。mean_turn_ms 包括检索耗时，首次加载 E5 可能拉高均值。

R05 即使路径和证据全对，仍可能提及不相关的上一轮。检查该行 answer.application 才能发现这种问题。这里没有用 Judge 评定回答语义，九道题也不足以估计真实用户流量下的准确率。

</details>

### Hybrid retrieval

R07 的三次基线都同时提出 `recall_memory` 和 `search`，旧逻辑只留第一项，结果三次都漏查原著。早期 `HybridRetrieval` 让两种独立检索共享一次决策，按搜索、召回的次序执行并把证据范围提升为 `hybrid`。后来[工具注册表](../single-agent/tool-execution.md#tool-registry)用 `ActionBatch` 取代这一特例。

| 模型决策 | 动作 | 完成后剩余步数 |
| --- | --- | --- |
| 1 | Search + RecallMemory | 4 |
| 2 | Read | 3 |
| 3 | Answer | 2 |

<details>
<summary>检查模型声明的范围与实际路径</summary>

早期的 `agent/policy.py` 要求恰好一条 Search 和一条 RecallMemory，两种顺序都可以。两项都解析成功后，`agent/runtime.py` 检查两个动作当前是否都可用、步数是否足够，并检查搜索词是否有效和重复。首次混合检索至少需要四步，已有本轮阅读证据时至少需要三步。实际执行顺序固定为本地原著搜索，再召回历史。完成后一起更新 State。两者都不依赖对方的结果，因此中间无需再次询问模型。这里没有启用并发线程，也不保证外部缓存写入能回滚。

这条示例路径有三次模型请求、四个动作。搜索结果只提供候选，必须 Read 后才能引用。空召回允许继续研究原著，回答应承认用户立场的证据缺口。

- 两种来源同时提出时，组合请求优先，Runtime 将有效范围设为 hybrid。即使模型把单项参数写成 dialogue，仍然执行两项。若模型在纯记忆问题中多提了 Search，这个规则也可能误触发，因此要一起回归 R05。
- 同类多次 Search 或 Read 等其他检索批次仍取第一项后重新规划。工具与最终回答混合仍走冲突重试。当前没有通用并行调度器。

以下为付费实验。

```sh
agent-memory-lab evaluate routing --live --provider deepseek --model deepseek-flash \
  --probes R05 R07 --repeat 3 --output runs/routing-hybrid-r05-r07
```

在 per_trial.jsonl 中对照 intent.evidence_scope（模型参数）、hybrid_batches（组合决策和有效范围）、actions（按执行顺序展开的决策）、hits、answer.citations 和 error。决策在执行前记录，需结合错误检查是否执行成功。R07 可能 route_ok 为 true 而 intent_ok 为 false。这样能看到执行层修复了路径，同时保留模型参数错误。再核对答案是否真的比较了双方立场。R05 仍应零命中、无 Search，且不提无关历史。

若模型单独发出错误的 dialogue 召回，或者直接选择对话回答，这项改动无法识别遗漏的原著需求。后续可评估独立的任务级路由。

</details>

## R07 walkthrough

[实验索引](#phase-01-experiments) · [任务与工具](../single-agent/tool-execution.md) · [实验设计](../research/experiment-design.md)

> Historical R07 walkthrough. The memory tools and routing pilot now live in Agent Memory Lab. Module paths below start at `src/agent_memory_lab/`. See the [current Symposion turn](../architecture/single-agent.md) for the corpus-only loop.

![Phase 01 chat with separate E5 recall and BM25 book search](../diagrams/single-agent-overview.svg)

> 请比较我目前对限制言论的立场和 Mill 的立场，并引用他的原著。

这道题在评测中叫 R07。它要求 Agent 同时处理两个容易混淆的问题。第一，用户现在认可什么？第二，Mill 的文字能支持什么解释？即使两人的立场恰好一致，对话记录和原著也不能互相代替。

Phase 01 的成果是一个可运行、可检查的 Mill Agent。它能跨轮对话，按需访问旧记忆和原著，在部分错误后重新决策。我们在这里结束单 Agent 主线。原计划的 01.5 角色抽象移到 02.1，用第二个角色检验哪些代码真正需要复用。

### 1. 先走完一轮，再拆开看代码

下面复盘 routing-recovery 中 R07 的第 3 次试验。评测固定了九轮历史，只给模型最近一轮 T9。T9 讨论教育。T1 中用户反对任何言论限制，T8 中用户修正了这一立场，支持限制直接煽动暴力的言论。两条关键记忆都落在窗口外。

![R07 used four model decisions to execute six actions](../diagrams/agent-execution.svg)

| 模型决策 | Runtime 步骤 | 发生了什么 | 下一次决策能看到什么 |
| --- | --- | --- | --- |
| 1 | 1、2 | Search 查言论自由，同时提出 RecallMemory，指定 user、latest、hybrid | 原著候选，以及依次来自 T8、T1 的用户原话 |
| 2 | 3、4 | 再查伤害原则与煽动，同时 Read 第二章第 26 段 | 新候选和一段完整原文 |
| 3 | 5 | Read 第一章第 12 段 | 两段本轮已读原文 |
| 4 | 6 | Answer 提交解释、应用及两条引用 | Runtime 校验引用，返回 Turn |

**为什么日志从 Step 1 跳到 Step 3？** 一次模型响应可以提出多个动作。前两次决策各有两个动作。Runtime 顺序执行，合并状态后再问模型，因此共 4 次模型请求、6 个动作。这个评测使用预先准备的记忆，未额外执行提取。

**为什么第二批能一边搜索一边阅读？** 待读的第二章第 26 段已由第一批发现。两个动作读取同一份批前状态。如果 Read 依赖本批 Search 才能发现的段落，就要等下一次决策。详见[注册表与执行策略](../single-agent/tool-execution.md#tool-registry)。

**能否据此确认解释忠于原文？** 这次引用了 `mill_on_liberty_ch1_p12` 和 `mill_on_liberty_ch2_p26`。程序能确认它们本轮已读。若要确认“直接煽动暴力”这一例外得到充分支持，还要核对段落内容，不能从引用数量推出结论。

### 2. 谁负责做决定，谁负责执行

~~~mermaid
flowchart TD
    U[用户问题] --> S[Session.ask 选择历史]
    S --> T[execute_turn 建立本轮决策函数]
    T --> R[Runtime 初始化 State]
    R --> P[Policy 组装上下文和可用工具]
    P --> L[LLM 提出动作]
    L --> V[校验参数、依赖和预算]
    V -->|可恢复的检索错误，限一次| P
    V -->|检索| H[执行工具并更新 State]
    H --> P
    V -->|合法终止动作| A[返回 Answer]
    A --> D[追加 Turn，具名会话写入 SQLite]
    D -->|开启结构化记忆| M[提取、校验、保存摘录]
~~~

| 概念 | 它回答的问题 | 最值得读的代码 |
| --- | --- | --- |
| Session | 哪些内容跨轮保留？ | `agent/session.py` 的 ask、prepare_turn 和 commit_turn |
| Turn | 本轮用户说了什么，最后回答了什么？ | `domain/turn.py` 的 Turn 和 `agent/dialogue.py` 的 execute_turn |
| State | 这一步已经掌握哪些信息？ | `agent/state.py` 的 read_ids 和 unread_ids |
| Policy | 给模型哪些上下文？如何解释模型提出的动作？ | `agent/turn_request.py` 的 build_request、`agent/policy.py` 的 parse_action |
| Execution Policy | 当前能做什么？哪些工具可以同批执行？ | `agent/execution.py` 的 available_actions、compatible、plan |
| Runtime | 谁在循环、校验、执行并决定何时停止？ | `agent/runtime.py` 的 run |
| Tool Registry | 工具需要什么、可以写什么、具体调用谁？ | `agent/tool_registry.py` 的 ToolSpec 和 DEFAULT_TOOLS |

最早的 [Agent Loop](../single-agent/agent-loop.md#agent-loop) 允许脚本提供下一步。换成 [LLM Policy](../single-agent/agent-loop.md#llm-policy) 后，Runtime 仍然接收一个 decide(state) 函数。这种分离让测试可以精确复现“先查、再读、又读同一段”这样的故障。不同模型的请求差异集中在[模型适配器](../single-agent/agent-loop.md#model-adapter)。

### 3. 三种信息，三种生命周期

| 信息 | 写入时机 | 读取方式 | 能证明什么 |
| --- | --- | --- | --- |
| 当前 State | 工具执行后 | 下一步重新构建请求 | 本轮查过什么、读过什么 |
| 历史 Turn | 本轮成功回答后 | 完整历史或 Sliding Window | 用户和助手在当时说了什么 |
| 结构化 Memory | 开启提取后，从完成的 Turn 派生 | 过滤、E5 编码、余弦排序和时间选择 | 哪些历史原话可能与当前问题有关 |

**窗口裁剪只影响这次发给模型的历史。** 具名会话仍保存所有已提交的 Turn。一个 Turn 内到第 5 步时，模型仍能看到本轮已读原文和已有召回结果，无需把前四步先写成长时记忆。进入下一轮则要重新取得原著引用权限。

**两条检索路径解决不同问题。** [BM25](../single-agent/bm25.md) 用英文关键词搜索哲学著作，Search 产生候选，Read 获取原文。[语义记忆检索](#semantic-retrieval) 把问题和用户摘录编码成向量，SQLite 可缓存摘录向量。按需召回还能使用[结构化意图](#retrieval-intent)过滤主体、类型和字面词，再按时间要求选择。相似度、时间顺序和用户是否认可某句话是三个独立判断。

**写入也有两个阶段。** `memory/storage.py` 先提交 Turn。若开启结构化记忆，模型再提出 MemoryCandidate，经过[校验](#structured-memory)才生成 Memory。提取失败仍保留本轮对话。逐字匹配只能证明摘录出现在指定字段中，截掉否定词仍可能误读立场。对话回答的助手复述不会作为本轮新立场再次提取。

### 4. 目标、动作与恢复

当时的 agentic 对话采用隐式路由。模型选择工具时体现对任务的理解。可通过 Python 显式传入 [TaskIntent](../single-agent/tool-execution.md#task-intent)，让模型在每一步看到本轮目标与 GoalCheck。R07 的实测没有启用独立 Router。目标检查目前提供提示和诊断，不会强制改变工具权限。

- **任务级**。比较用户和 Mill 的立场，需要两种证据。若用户已经把完整立场写在本轮问题里，混合任务也可能无需召回旧记忆。
- **动作级**。若必须查旧记忆，RecallMemory 还要指定查询词、主体、时间与类型。latest 表示找当前立场，evolution 表示寻找变化过程。
- **完成检查**。尚未召回时，检查结果为待执行。已召回却没有可用摘录时，检查结果为证据缺口。此时应承认缺口。即使所有结构检查都通过，仍要核实回答内容。

一个实际例子是 R06 第一次复测。Step 2 已读第二章第 3 段，Step 3 又要求读它。Runtime 拒绝该动作，模型在同一个 Step 3 改读第 21 段。失败的尝试计入模型调用成本，未消耗动作预算。

| 故障 | 处理方式 |
| --- | --- |
| 检索参数和 State 冲突 | [反馈并重新决策](../single-agent/tool-execution.md#action-recovery)，整轮最多一次，未执行的批次整体丢弃 |
| Answer 字段格式错误 | [修正回答](../single-agent/tool-execution.md#answer-validation)，只开放 Answer，最多一次 |
| 引用未读原文 | 拒绝提交，历史引用不能替代本轮阅读 |

### 5. 实验告诉了我们什么

下表来自项目本地保存的试验结果。不同实验的问题、评分方式和分母不同，不能把它们合并成一个“Agent 准确率”。复习时先看实验在测哪一层。

| 层次 | 观察 | 解释边界 |
| --- | --- | --- |
| [提取](#extraction-evaluation) | 9 条原话全部匹配，8 条标签完全正确 | 找到原句仍可能错分记忆类型 |
| [检索](#retrieval-evaluation) | 8 个计分问题的 Recall@2 为 100%，Precision@2 为 56.25% | 找全证据也会带入无关内容，另有两道控制题未计入 |
| [纯记忆回答](#answer-evaluation) | 相同 10 题，Full 通过 10 题，Window 通过 3 题，Recall 通过 9 题 | 这是 Judge 对纯记忆回答的判定，未测试原著解释质量 |
| [路由](#routing-evaluation) | 9 题各跑 3 次，Baseline 路径符合预期 21/27，V2 为 24/27 | 多个组件一起变化，无法归因于单项改动 |
| [恢复](../single-agent/tool-execution.md#action-recovery) | 只看 R06、R07，V2 完成 3/6，复测完成 6/6。两次重规划后均完成，模型调用由 26 增至 32 | 样本小，另有执行路径差异，不能将新增 6 次调用全算作重试 |

复查数据时可查看 runs 下 extraction-pilot、memory-retrieval-k2、memory-only、routing-baseline、routing-v2 和 routing-recovery 的 summary.json。逐题记录在对应路由实验的 per_trial.jsonl。这些是本地运行产物，新检出仓库可能没有。

**最有启发性的反例是 R07。** Baseline 三次都返回了回答，却都缺少原著检索。恢复实验第一次召回顺序是 T1、T8，最新立场排第二，因此没通过首位检查；最终回答却正确识别 T8 是当前观点。评价时应分别问：流程走完了吗？证据找到了吗？模型正确使用它了吗？

### 6. 把单 Agent 的经验带入 MAS

[原始实验设计](../research/experiment-design.md#original-proposal)提出了一个问题，两位哲学家互相交流是否会改变答案？[独立开场](../multi-agent/agent-profile.md#independent-openings)用 Epictetus 和 Epicurus 建立对照。双方复用 Runtime、工具校验、引用检查和成本记录，各自持有独立的 Session 和原著。

做第一个实验时，先尝试回答三个问题。

1. Epicurus 能看到 Epictetus 刚搜到的候选段落吗？默认不能。若允许传递证据，要显式定义消息与接收权限。
2. 如何知道对话改善来自同伴质询？保持问题、模型、材料、轮数和预算尽量一致，只改变谁能读到谁的消息。
3. 为什么不能把完整聊天记录直接给所有角色？共享历史可能绕过拓扑限制，让原本独立的 Agent 互相影响。

角色抽象见 [02.1.1](../multi-agent/agent-profile.md#agent-profiles)。早期聊天路由和主动澄清的后续研究见 [Agent Memory Lab](#lessons-and-open-work)。辩论中的通信消融见 [02.6.3.3](../research/controlled-experiments.md#communication-ablation)。

### 7. 离线复习

以下命令在 **Symposion** 根目录执行。第一条观察进程内的历史，第二条对比有无近期对话，第三条复现工具错误恢复。要检查窗口外的召回和 R07 路由，请用 [Agent Memory Lab 的离线示例](#try-both-offline)。

```sh
PYTHONPATH=src .venv/bin/python -S -m unittest tests.agent.test_chat
PYTHONPATH=src .venv/bin/python -S -m unittest tests.agent.test_task_intent
PYTHONPATH=src .venv/bin/python -S -m unittest tests.agent.test_action_recovery
```
