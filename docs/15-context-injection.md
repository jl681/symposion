# 01.4.4.4.5 · Context Injection

> Phase 01 · Run this lesson in [Agent Memory Lab](agent-memory-lab.md). Module paths start at `src/agent_memory_lab/`.

[学习目录](README.md) · [检索器](14-semantic-retrieval.md) · 会话 (`agent/session.py`) · 请求构建 (`agent/turn_request.py`) · 集成测试 (`tests/test_context_injection.py`)

## 先观察第三轮

在项目根目录运行。需要 [E5 依赖](14-semantic-retrieval.md) 和可用的对话模型。使用新会话名可以排除旧数据干扰。实时调用可能产生费用。

~~~sh
.venv/bin/agent-memory-lab chat --live --session recall-study \
    --structured-memory --memory window --window-size 1 --recall 2 --trace
~~~

1. 输入「我把自由定义为不受任意干涉，称它为蓝松定义。密尔可能如何评价？」。随后用 /memory 检查提取器是否保留了定义与名称。若没有，后续检索无法凭空恢复它。
2. 输入「密尔如何评价社会舆论对个性的影响？」。此时第一轮仍在窗口内，观察这一轮请求没有重复注入第一轮的结构化记忆。
3. 输入「我给自由下过什么定义，取了什么名字？这个定义和伤害原则是否相容？」。此时第二轮以完整问答进入请求。第一轮只通过被选中的摘录进入请求，第二轮中可能出现的复述除外。

查找 Trace 的 Recall 行和第三轮各次请求最后一条 user 消息中的 retrieved_memories。先检查模型实际看到了什么，再评价答案。Trace 会显示引文和原文，请注意终端隐私。

## 读写开关分离

| 参数 | 触发时机 | 作用 |
|---|---|---|
| --memory window --window-size 1 | 每轮开始 | 保留最近一轮完整问答 |
| --recall 2 | 每轮开始 | 从窗口外检索最多两条结构化记忆，每步随请求发送 |
| --structured-memory | 每轮完成后 | 额外调用一次对话模型，从新 Turn 提取记忆 |
| --session recall-study | 会话打开及保存时 | 读取和保存命名会话，复用 SQLite 中的记忆向量 |

读取默认关闭。--recall 要求 --live 和 --memory window，完整历史模式已经包含全部 Turn。命名会话可以只开读取，复用过去提取的记忆。未命名会话没有跨进程记录，需要在同一进程先开启提取并积累记忆。开启读取会把窗口外的历史片段发送到当前模型服务，窗口大小只限制完整问答的数量。

## 一次检索，多次注入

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

- **选择候选**。Session.ask 先计算有多少轮被窗口省略。假设当前会话的数据库 ID 为 2、5、8，窗口大小为 1。省略两轮意味着截止 ID 为 5，直接用 2 当作截止 ID 会漏掉第二轮。SessionStore 保存当前会话按顺序排列的真实 ID，检索按会话和截止 ID 共同过滤。内存模式按本地编号过滤。
- **评分**。只有存在候选时才加载 E5。命名会话用 CachedEncoder 缓存记忆向量，问题每轮重新编码。内存会话直接编码。过滤发生在 Top K 之前。按来源轮次排除窗口内记录，跨轮复述仍可能重复。当前没有最低相关性阈值。
- **注入**。execute_turn 的 decide 闭包复用同一份记忆元组。build_request 每步把引文、来源、主体和立场放在当前请求的 JSON 数据中，分数只用于排序与 Trace。没有命中时不添加字段。提取器仍只接收本轮最终问答。
- **证据**。记忆标签可能错误，旧观点也可能已修正。系统提示要求模型把摘录视为历史数据。Runtime 继续只允许引用本轮读取的原著段落。记忆不会增加 State.read_ids，也不会解锁 Answer。
- **失败处理**。可捕获的模型加载、缓存和检索错误会产生警告，本轮退回窗口历史。进程原生崩溃不属于 Python 异常回退的范围。

## 离线验证

~~~sh
.venv/bin/python -m unittest -v tests.test_context_injection
~~~

测试用模拟模型、可控向量和临时 SQLite 验证发送的请求。特别观察 test_cli_retrieves_once_and_injects_into_every_step，三次请求共享同一条旧记忆，剩余预算依次是 6、5、4。它验证了传输和权限边界，模型能否正确使用记忆需要单独评估。
