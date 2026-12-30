# 角色、原著与独立开场

[学习目录](../README.md) · [当前辩论流程](../architecture/multi-agent.md)

同一个模型可以同时扮演两位哲学家。判断开场是否独立，要检查两人的私有历史、可检索的书和实际收到的消息。[当前辩论](../architecture/multi-agent.md)从独立开场进入同行交流，最后一节另保留早期 Independent 对照。

| 原篇 | 主题 | 自测 |
| --- | --- | --- |
| 30 | [02.1.1 · Agent Abstraction & Profile](#agent-profiles) | 如何共享 Runtime，同时隔离身份、记忆与证据？ |
| 31 | [02.1.2 · 哲学家语料库](#philosopher-corpora) | 为什么短摘录与完整节段需要不同的引用 ID？ |
| 32 | [02.1.3 · 独立开场与调度](#independent-openings) | 顺序执行时，怎样保证后发言者看不到前一份回答？ |

## Agent profiles

试着把同一个问题交给两位哲学家。

> 如果一个人拥有完美的德性，却终身承受痛苦，他仍然可以是幸福的吗？

先让双方独立作答。这样在后续改变通信拓扑时，才有机会看出哪些论证来自自己的阅读，哪些受到对方影响。本节先实现独立运行所需的身份和状态边界。两位新角色使用的原著及导入步骤见 [02.1.2](#philosopher-corpora)。

### 1. 哪些东西应该共享？

| 对象 | 生命周期与职责 |
| --- | --- |
| [AgentProfile](../../src/symposion/domain/profile.py) | 不可变的身份配置，可在多个实验中复用。定义标识、显示名、学派、解释指引和预期作者。 |
| [PhilosopherAgent](../../src/symposion/agent/philosopher.py) | 一次实验中的参与者。绑定 Profile、Corpus 和 ModelClient，创建自己的 Session。 |
| [Session](../../src/symposion/agent/session.py) | 在进程内保留该发言者已提交的 turns。即使两个实例使用相同 Profile，也分别创建 Session。 |
| [State](../../src/symposion/agent/state.py) | 一轮内的搜索结果、已读段落和行动预算。下一轮重新创建。 |
| [Runtime](../../src/symposion/agent/runtime.py) | 共享执行规则。检查每个动作能否执行，验证引用是否来自本轮已读段落。 |

同一个无状态模型客户端可以服务两位哲学家。每次调用所见的内容由当前参与者的 Session、Profile 和工具返回值决定。[跨角色通信](communication.md#message-protocol)另行投递公开消息。只有符合路由规则的内容才会进入收件人的请求。

### 2. 跟踪一次调用

以下代码假设已有配置好的模型客户端 client。调用 ask 会实际使用该客户端。

```python
from symposion.agent.philosopher import PhilosopherAgent
from symposion.domain.profile import MILL_PROFILE
from symposion.knowledge.corpus import Corpus

mill = PhilosopherAgent(MILL_PROFILE, Corpus(), client)
answer = mill.ask("Why defend the expression of a false opinion?", metrics=True)
```

1. 创建时检查语料中所有段落的 author。Mill 的显示名是 Mill，预期作者是 John Stuart Mill。混入其他作者会报错。这项检查依赖元数据准确性，无法鉴定原著真伪。
2. ask 进入 Session.ask，再经 execute_turn 进入原有 run 循环。每个 step 都由 build_request 组合身份指引、任务规则、可见历史和本轮观察。无需额外的角色选择模型调用。
3. 模型选择动作。Search 和 Read 使用实例绑定的语料。一个段落即使在另一位哲学家的回答里出现过，也需要通过本轮的引用检查。
4. 单独调用 ask 成功后，Session 追加 Turn。辩论中由 [MAS Runtime](communication.md#round-execution) 等待整轮成功后统一提交。指标里的 agent_id 标识此次调用属于哪个角色。

### 3. 为什么要区分 speaker 与 subject？

假设 Epicurus 在开场发言。Epictetus 私下写下对该发言的理解。这条记录的作者和所有者都是 Epictetus，描述对象是 Epicurus。原始发言可以按拓扑投递，私下的理解只对记录者可见。

沿着 [私有记忆提取](../../src/symposion/mas/memory/private.py) 和 [读取权限](../../src/symposion/mas/memory/ownership.py) 查看身份如何约束记忆。早期 Mill 聊天使用的摘录字段和校验保留在 [Agent Memory Lab](../archive/agent-memory-lab.md)。

### 4. 如何避免预设辩论结论？

[Epictetus](https://plato.stanford.edu/entries/epictetus/) 的指引关注判断与选择，[Epicurus](https://plato.stanford.edu/entries/epicurus/) 的指引关注快乐、痛苦与选择的后果。两者都可以追问「幸福」指什么。不要在 Profile 中写死赞成或反对。只有读到原文，才能判断某项具体主张能否归给作者。工具校验引用 ID，论证是否忠实仍需评估。

### 5. 离线练习

```sh
PYTHONPATH=src python -S -m unittest tests.agent.test_agent_profiles
```

本测试用临时语料与模拟响应跑完整调用链。阅读 [test_agent_profiles.py](../../tests/agent/test_agent_profiles.py) 中的跨角色引用测试，观察失败时为什么没有追加 turn。测试数据没有哲学史证据价值。

自测题：如果让两位哲学家共用一个 Session，即使各自使用独立 Corpus，对方的哪些信息仍可能进入下一轮请求？

## Philosopher corpora

辩题是「一个德性完美但终身受苦的人，还可能幸福吗？」先拆成两个可查证的问题。痛苦是否必然剥夺人的选择能力？痛苦持续多久、强度如何，会怎样影响对快乐的评价？保留这些问题之间的距离，避免由角色设定提前决定胜负。

### 两份英文文本

| Profile | MIT Internet Classics Archive 版本 | 离线短摘录 | 扩展范围 |
| --- | --- | --- | --- |
| Epictetus | [The Enchiridion](https://classics.mit.edu/Epictetus/epicench.html)，Elizabeth Carter 译 | §1、§10 | §1–20 |
| Epicurus | [Principal Doctrines](https://classics.mit.edu/Epicurus/princdoc.html)，Robert Drew Hicks 译 | §3、§4 | §1–20 |

节号以链接中的版本为准。短摘录用于测试搜索和引用。尤其要注意 Epicurus §4 的摘录只含开头的分句，完整论证还区分痛苦的强度和持续时间。不能从这句话直接推导出对终身痛苦的判断。

### 离线检索

在仓库根目录激活已安装项目的虚拟环境，运行以下命令。

```sh
symposion search --directory src/symposion/data/epictetus "pain fortitude"
symposion read --directory src/symposion/data/epictetus epictetus_epicench_s10_excerpt
symposion search --directory src/symposion/data/epicurus "pleasure pain"
symposion read --directory src/symposion/data/epicurus epicurus_princdoc_s4_excerpt
```

两个目录各自构建 BM25 索引。每个 Agent 只能从绑定的 Corpus 搜索和读取。两个索引的词频统计不同，不能直接比较分数来决定哪位哲学家更有道理。

### 扩展为完整节段

```sh
symposion import-classics --download
symposion read --directory data/processed/classics/epicurus epicurus_princdoc_s4
```

[导入器](../../src/symposion/knowledge/import_classics.py) 按以下顺序处理。

1. 下载或复用本地缓存。也可以把 [epicench.1b.txt](https://classics.mit.edu/Epictetus/epicench.1b.txt) 和 [princdoc.1b.txt](https://classics.mit.edu/Epicurus/princdoc.1b.txt) 放入 data/raw/classics/，去掉 --download 离线导入。
2. 核对标题、作者、译者和连续节号。第 21 节标记第 20 节的结束。合并换行并回查短摘录，防止段落错位。
3. 每节生成一个 Passage。完整节段与短摘录的 ID 分开，避免相同引用在两个实验中指向不同长度的文本。manifest.json 记录版本、原始文件 SHA-256 和节数。再次构建时使用新的 --output。
4. 用 Corpus 加载各自目录，交给对应的 PhilosopherAgent。现有 chat 命令仍使用 Mill 身份。

相同节数便于复现实验，但两部作品的节长、议题覆盖和翻译用词都不同。后续比较拓扑时，应固定各自的语料版本，并分别记录阅读量和 token 成本。

**复习练习**：比较第 4 节的短摘录与完整节段。尝试指出一句只有完整节段才能支持的判断，再检查引用 ID 是否指向相应版本。

## Independent openings

回到[开头的德性与痛苦问题](#agent-profiles)。

这一轮收集两份独立开场陈述。将它与[直接交流](communication.md#message-protocol)对照，可以回看两人最初持有哪些前提。这里的 independent 只描述信息流。两人可以共享同一个模型，仍可能有相似偏见。

### 1. 从单个 Agent 到 Orchestrator

本节复盘早期的 Independent 实验。当前新建辩论统一使用 Decentralized。要看独立对照的实现，从 [run_control](../../src/symposion/mas/topology/experiments.py) 进入 [independent.py](../../src/symposion/mas/topology/independent.py)。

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

箭头表示信息流。程序按名单顺序运行。即使第一位已经生成回答，第二位的请求也看不到对方的回答、检索记录或私有记忆。新建辩论从空会话开始。[恢复命名辩论](../guides/cli-reference.md#named-debate-sessions)时会加载已提交的轮次。

| 层次 | 谁做决定 | 具体决定 |
| --- | --- | --- |
| Orchestrator | Python | 校验名单与作者，给每人相同的问题、任务和工具范围，收集结果 |
| Policy | 每位参与者自己的模型请求 | 用哪些关键词，阅读哪段原文，如何解释和追问 |
| Runtime | 共享的执行规则 | 检查动作是否合法、预算是否足够、引用是否在本轮读过 |

开场任务固定为 `TaskIntent("discuss", "corpus", "none")`。工具注册表只提供 Search、Read 和 Answer，引用必须来自本轮已读原文。每位参与者独享六步预算。`run_independent` 只生成开场，[同轮次评测](topologies.md#hybrid-debate)中的 Independent 组使用 `run_self_critique` 增加一轮自我质疑。

### 2. 分两次运行

在仓库根目录激活已安装项目的虚拟环境。先检查真实语料的搜索与阅读链路。

```sh
symposion search --directory data/processed/classics/epictetus pain
symposion search --directory data/processed/classics/epicurus pain
```

检查两份结果中的段落 ID 是否分别属于对应作者。再用本地模拟模型验证两份开场互不可见，不消耗 API 额度。

```sh
python3 -m unittest -v tests.mas.topology.test_independent
```

第 4 节保留了当时的真实开场记录。要比较第二轮的独立反思与同行回应，见[拓扑评测](../research/evaluation-methodology.md#topology-pilot)。

### 3. 如何读结果

以下说明对应早期 Independent 命令的输出。

- 看 Sources，使用 symposion read --directory 指定对应目录并传入段落 ID。检查引文究竟支持结论，还是只支持一个前提。
- 看 stderr 的每位参与者指标。actions 记录进入执行函数的动作，包含可能在执行时失败的动作。解析失败、重新规划也消耗模型请求，批量决策可能一次产生多个动作，因此 llm_calls 和动作数可以不同。
- turn_ms 包含该角色的整轮执行时间，llm_ms 仅累计模型请求耗时。缺失的 token 用量显示 null。比较成本时保留模型名、原始 token 数和缓存命中数。
- 名单或语料配置错误会在首次模型调用前中止。运行中一方请求失败或引用非法，另一方仍可完成。此时命令返回 1，失败结果不能作为有效论证。

复习时尝试交换名单顺序。无论谁先发言，对方都不应看见它的回答。模型输出可能随采样变化，验证隔离需要检查实际请求内容。参见[模拟客户端测试](../../tests/mas/topology/test_independent.py)。

### 4. 第一次 DeepSeek 实验复盘

用户提供的 deepseek-flash 日志对应本文开头的中文问题。两位都完成了开场，所有引用 ID 都出现在各自的 Read 记录里。下表中耗时为 turn_ms，两位按顺序执行。

| 参与者 | 模型调用 | 输入 / 输出 token | 耗时 | 已读章节 |
| --- | ---: | ---: | ---: | --- |
| Epictetus | 3 | 2745 / 587 | 6.04 s | §1 |
| Epicurus | 6 | 7696 / 883 | 9.40 s | §4、§3、§18、§10 |

在同一批本地语料上重放两条 Search，可以区分「没搜到」和「搜到没读」。

- Epictetus 的原查询只返回 §1。改用 pain fortitude 能找到 §10。它把痛苦与坚忍联系起来，仍需要论证坚忍如何通向幸福。回答对证据不足有所保留，但没有明确向读者提问。
- Epicurus 的原查询前五条为 §4、§3、§18、§19、§10。改用 wisely justly pleasant life，§5 排第一。该节把明智、善和正义的生活与快乐生活双向关联。要否定德性足以带来幸福，需要解释这些概念与题设的对应关系。§3、§18 谈快乐的上限，要从中推断不幸福，还要论证幸福必须达到这个上限。

这两次补查是事后分析，不能算入原回答的证据。可把它们作为回归用例。一次运行无法判断拓扑优劣，也不能仅凭最终输出证明请求隔离。

---

开场提交后，沿着[消息与调度](communication.md#message-protocol)跟踪谁可以读到它。
