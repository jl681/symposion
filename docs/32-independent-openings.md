# 02.1.3 · Independent Multi-Agent Execution

> 如果一个人拥有完美的德性，却终身承受痛苦，他仍然可以是幸福的吗？

这一轮收集两份独立开场陈述。将它与[直接交流](33-message-protocol.md)对照，可以回看两人最初持有哪些前提。这里的 independent 只描述信息流。两人可以共享同一个模型，仍可能有相似偏见。

## 1. 从单个 Agent 到 Orchestrator

先读 [debate.py](../src/symposion/cli/debate.py)，经 [run_configured](../src/symposion/mas/runner.py) 找到 [independent.py](../src/symposion/mas/topology/independent.py)。

```mermaid
flowchart TD
    Q[Question] --> O[run_independent]
    O --> A[Epictetus session]
    O --> B[Epicurus session]
    A --> C[Opening A]
    B --> D[Opening B]
    C --> R[Ordered results]
    D --> R
```

箭头表示信息流。程序按名单顺序运行。即使第一位已经生成回答，第二位的请求也看不到对方的回答、检索记录或私有记忆。新建辩论从空会话开始。[恢复命名辩论](cli-reference.md#named-debate-sessions)时会加载已提交的轮次。

| 层次 | 谁做决定 | 具体决定 |
| --- | --- | --- |
| Orchestrator | Python | 校验名单与作者，给每人相同的问题、任务和工具范围，收集结果 |
| Policy | 每位参与者自己的模型请求 | 用哪些关键词，阅读哪段原文，如何解释和追问 |
| Runtime | 共享的执行规则 | 检查动作是否合法、预算是否足够、引用是否在本轮读过 |

开场任务固定为 `TaskIntent("discuss", "corpus", "none")`。工具注册表只提供 Search、Read 和 Answer，引用必须来自本轮已读原文。每位参与者独享六步预算。默认只生成开场，`--matched-rounds` 在此基础上增加一轮[自我质疑](47-hybrid-debate.md)。

## 2. 分两次运行

在仓库根目录激活已安装项目的虚拟环境。先检查真实语料的搜索与阅读链路。

```sh
symposion search --directory data/processed/classics/epictetus pain
symposion search --directory data/processed/classics/epicurus pain
```

检查两份结果中的段落 ID 是否分别属于对应作者。以下命令需要模型配置，会产生 API 请求和费用。

```sh
symposion debate --agents epictetus epicurus --topology independent \
  --live --provider deepseek --model deepseek-flash --metrics \
  "如果一个人拥有完美的德性，却终身承受痛苦，他仍然可以是幸福的吗？"
```

--live 会产生 API 调用，默认读取 data/processed/classics 下按角色划分的目录。可选的 mill 默认读取 data/processed/mill。若指定 --directory，则所有角色都从该根目录下与 agent_id 同名的子目录加载。--agents 可接多个值，问题可写在 --agents 前，或像示例一样在名单后先写其他选项。

## 3. 如何读结果

- 看 Sources，使用 symposion read --directory 指定对应目录并传入段落 ID。检查引文究竟支持结论，还是只支持一个前提。
- 看 stderr 的每位参与者指标。actions 记录进入执行函数的动作，包含可能在执行时失败的动作。解析失败、重新规划也消耗模型请求，批量决策可能一次产生多个动作，因此 llm_calls 和动作数可以不同。
- turn_ms 包含该角色的整轮执行时间，llm_ms 仅累计模型请求耗时。缺失的 token 用量显示 null。比较成本时保留模型名、原始 token 数和缓存命中数。
- 名单或语料配置错误会在首次模型调用前中止。运行中一方请求失败或引用非法，另一方仍可完成。此时命令返回 1，失败结果不能作为有效论证。

复习时尝试交换名单顺序。无论谁先发言，对方都不应看见它的回答。模型输出可能随采样变化，验证隔离需要检查实际请求内容。参见[模拟客户端测试](../tests/mas/topology/test_independent.py)。

## 4. 第一次 DeepSeek 实验复盘

用户提供的 deepseek-flash 日志对应本章开头的中文问题。两位都完成了开场，所有引用 ID 都出现在各自的 Read 记录里。下表中耗时为 turn_ms，两位按顺序执行。

| 参与者 | 模型调用 | 输入 / 输出 token | 耗时 | 已读章节 |
| --- | ---: | ---: | ---: | --- |
| Epictetus | 3 | 2745 / 587 | 6.04 s | §1 |
| Epicurus | 6 | 7696 / 883 | 9.40 s | §4、§3、§18、§10 |

在同一批本地语料上重放两条 Search，可以区分「没搜到」和「搜到没读」。

- Epictetus 的原查询只返回 §1。改用 pain fortitude 能找到 §10。它把痛苦与坚忍联系起来，仍需要论证坚忍如何通向幸福。回答对证据不足有所保留，但没有明确向读者提问。
- Epicurus 的原查询前五条为 §4、§3、§18、§19、§10。改用 wisely justly pleasant life，§5 排第一。该节把明智、善和正义的生活与快乐生活双向关联。要否定德性足以带来幸福，需要解释这些概念与题设的对应关系。§3、§18 谈快乐的上限，要从中推断不幸福，还要论证幸福必须达到这个上限。

这两次补查是事后分析，不能算入原回答的证据。可把它们作为回归用例。一次运行无法判断拓扑优劣，也不能仅凭最终输出证明请求隔离。
