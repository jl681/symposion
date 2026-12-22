# 02.1.3 · Independent Multi-Agent Execution

> 如果一个人拥有完美的德性，却终身承受痛苦，他仍然可以是幸福的吗？

这一轮收集两份独立开场陈述。未来让哲学家读到对方的反驳后，可以回看他们最初持有哪些前提。这里的 independent 只描述信息流。两人可以共享同一个模型，仍可能有相似偏见。

## 1. 从单个 Agent 到 Orchestrator

先读 [debate.py](../src/symposion/mas/debate.py)，再读 [independent.py](../src/symposion/mas/independent.py)。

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

箭头表示信息流。实现按名单顺序运行，第一份结果只进入调度器的结果列表。第二位的请求中没有第一位的回答、检索记录或私有记忆。下次调用 run_independent 会重新创建所有会话。

| 层次 | 谁做决定 | 具体决定 |
| --- | --- | --- |
| Orchestrator | Python | 校验名单与作者，给每人相同的问题、任务和工具范围，收集结果 |
| Policy | 每位参与者自己的模型请求 | 用哪些关键词，阅读哪段原文，如何解释和追问 |
| Runtime | 共享的执行规则 | 检查动作是否合法、预算是否足够、引用是否在本轮读过 |

开场任务固定为 TaskIntent("discuss", "corpus", "none")。任务意图描述证据需求，工具注册表实际限制可用动作。即使模型试图直接调用 answer_from_memory，解析器也不会接受。每位参与者独享六个动作的预算。调度器不调用额外的主持模型。

## 2. 分两次运行

在仓库根目录激活已安装项目的虚拟环境。先检查真实语料的搜索与阅读链路。

```sh
symposion debate --directory data/processed/classics --metrics
```

省略 --directory 时，离线预览使用随包短摘录。预览用固定的 pain 搜索并展示排名第一的段落。此时 llm_calls 为 0，不能用来判断论证质量。

再让模型自主选择工具。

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

复习时尝试交换名单顺序。无论谁先发言，对方都不应看见它的回答。模型输出可能随采样变化，验证隔离需要检查实际请求内容。参见[模拟客户端测试](../tests/test_independent.py)。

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
