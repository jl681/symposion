# 01.4.4.3 · 记忆持久化与会话集成

> Phase 01 · Run this lesson in [Agent Memory Lab](agent-memory-lab.md). Module paths start at `src/agent_memory_lab/`.

[学习目录](README.md) · Session.ask (`agent/session.py`) · `memory/storage.py` · 集成测试 (`tests/test_memory_integration.py`)

## 观察一次提交

在项目根目录使用虚拟环境中的可执行文件，避免系统 Python 找不到 agent_memory_lab。以下实时模式需要已配置的模型。使用新会话名可以避免混入旧对话。

```sh
.venv/bin/agent-memory-lab chat --live --session freedom-study --structured-memory --trace
```

输入「我认为自由意味着不受任意干涉。假如有人主张禁止一切批评，这与我的定义冲突吗？」。等回答完成后，依次输入 /history、/memory、/exit。再执行以下命令，输入 /memory 查看恢复的记录。

```sh
.venv/bin/agent-memory-lab chat --live --session freedom-study
```

第二次没有开启提取，仍可查看已有记录。继续提问只会新增 Turn。选项按本次启动生效，旧对话不会自动回填。省略 --session 时，记忆只存在于当前进程。

## 为什么分两次提交？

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

首次写入保存实际问答。SessionStore.append 在事务提交后返回数据库主键。Session.ask 用该主键关联记忆，不能用列表长度代替，因为所有会话共享 turns 表。未命名会话才使用从 1 开始的本地轮次编号。

第二次写入保存派生数据。提取发生在两个事务之间，模型等待期间不占 SQLite 写锁。开启后每个成功 Turn 会同步多调用一次模型，增加费用和显示答案前的等待时间。提取器使用完整的当前 Turn，不占 Agent Loop 的六步预算。

| 情况 | 结果 |
| --- | --- |
| Agent 执行或 Turn 写入失败 | 跳过提取，不追加本轮 |
| 空数组 | 保留 Turn，正常结束 |
| 返回结构损坏或网络失败 | 保留 Turn，显示提取失败 |
| 个别候选引文不在来源字段中 | 单独拒绝该条，继续处理其他候选 |
| 记忆批次写入失败 | 回滚该批次，保留 Turn 并返回答案 |

两次提交之间如果进程退出，会留下只有问答的 Turn。目前没有持久化提取状态，单看空记录无法区分未开启、无候选和提取失败。

## 关联、隔离与删除

每条 memories 记录通过 turn_id 指向 turns.id。写入前确认父记录属于当前会话，读取时 JOIN turns 并按会话名过滤。唯一约束防止同一轮的完全相同记录重复写入。相同观点在不同轮次出现时仍各自保留。每个连接启用 SQLite 外键，/reset 删除当前会话的 Turn 时级联删除对应记忆。

/memory 按需展示全部记录，包含来源字段、发言者、类型、观点归属、立场及原句。标签可能误判，特别要观察模型有没有把假设当作认可。本阶段不将这些记录自动注入后续请求，也不判断新旧观点的修正关系。

离线验证可执行 `.venv/bin/python -m unittest -v tests.test_memory_integration`。测试使用临时 SQLite 文件和模拟模型响应，不访问个人会话。
