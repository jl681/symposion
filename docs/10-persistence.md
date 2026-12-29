# 01.4.3 · Persistent Memory

> Phase 01 · Run this lesson in [Agent Memory Lab](agent-memory-lab.md). Module paths start at `src/agent_memory_lab/`.

[学习目录](README.md) · `agent/session.py` · `memory/storage.py` · `tests/test_storage.py`

## 实验：关掉进程再问一次

在已配置模型的环境里执行以下命令。提问会调用模型，查看历史无需模型调用。

~~~sh
agent-memory-lab chat --live --session freedom
~~~

依次问「密尔为什么反对压制异议？」和「如果观点确定为假呢？」，等两轮都成功后输入 /exit。重新启动程序。

~~~sh
agent-memory-lab chat --live --session freedom --memory window --window-size 1 --trace
~~~

输入 /history 应能看到两轮。再问「他给出的第二个理由是什么？」。若从空会话开始，Trace 应显示 completed: 2、selected: 2-2、omitted: 1。检查 messages，第一轮不会作为独立消息出现在请求中。换名启动一个新会话，再用 /history 验证隔离。想离线复习可运行 `python -m unittest -v tests.test_storage`，测试使用临时数据库和模拟模型。

## 从一次 ask 理解读写边界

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

- **启动**。不指定 --session 时 store 为 None，沿用纯内存流程。指定名称时，Session.__post_init__ 调用 load，一次性恢复全部 Turn。窗口大小由本次命令决定，大会话仍需占用完整历史的内存。
- **选择**。01.4.2 的 select_history 只决定发给模型的内容。即使窗口为 1，数据库里的旧行也不会被裁掉。
- **执行**。每轮仍创建新 State。恢复的 citations 仅属于旧回答，不能替代当前轮的 Search 和 Read。检索轨迹、原文、模型配置、密钥和窗口策略都没有写入表中。
- **提交**。执行失败不会追加记录。成功后先提交 SQLite 事务，再更新内存列表。如果写入失败，下一次请求不会带上这条未保存的问答。模型调用在事务外执行，等待模型期间不会持有写锁。

## 一张表如何隔离多场讨论？

每行保存一个成功的 Turn。session 是会话名，id 是整个表共享的递增主键。不同会话的 id 可以交错，所以不能拿 id 当成会话内的轮数。question 和回答的三个文本字段直接保存，citations 作为 JSON 数组写入，读取时恢复为 tuple。

~~~sql
SELECT id, session, question, citations
FROM turns WHERE session = ? ORDER BY id;
~~~

问号由 SQLite 驱动绑定参数。会话名去掉首尾空白，区分大小写，不用作文件路径。写入或清空前先执行 BEGIN IMMEDIATE，再比较当前会话的最大 id 和上次读取或提交后的 last_id。若另一个终端已修改该会话，本次操作会被拒绝，重新打开可加载最新历史。这个检查不会自动合并两条并行讨论。

## 数据边界

命名会话以明文保存在 data/sessions/agent-memory-lab.sqlite3，目录已被 Git 忽略。会话名只用于分组，不提供访问控制。更换模型、服务商或语料库后，同名历史仍会按当前策略发送给当前服务商。需要隔离时请使用不同名称。/reset 在有持久化记录时要求输入 yes，仅删除当前会话的行。/exit 保留命名会话。
