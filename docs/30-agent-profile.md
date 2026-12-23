# 02.1.1 · Agent Abstraction & Profile

试着把同一个问题交给两位哲学家。

> 如果一个人拥有完美的德性，却终身承受痛苦，他仍然可以是幸福的吗？

先让双方独立作答。这样在后续改变通信拓扑时，才有机会看出哪些论证来自自己的阅读，哪些受到对方影响。本节先实现独立运行所需的身份和状态边界。两位新角色的原著语料留到 02.1.2。

## 1. 哪些东西应该共享？

| 对象 | 生命周期与职责 |
| --- | --- |
| [AgentProfile](../src/symposion/domain/profile.py) | 不可变的身份配置，可在多个实验中复用。定义标识、显示名、学派、解释指引和预期作者。 |
| [PhilosopherAgent](../src/symposion/agent/philosopher.py) | 一次实验中的参与者。绑定 Profile、Corpus 和 ModelClient，创建自己的 Session。 |
| [Session](../src/symposion/agent/session.py) | 跨轮保留 turns 和可选结构化记忆。即使两个实例使用相同 Profile，也分别创建 Session。 |
| [State](../src/symposion/agent/state.py) | 一轮内的搜索结果、已读段落和行动预算。下一轮重新创建。 |
| [Runtime](../src/symposion/agent/runtime.py) | 共享执行规则。检查每个动作能否执行，验证引用是否来自本轮已读段落。 |

同一个无状态模型客户端可以服务两位哲学家。每次调用所见的内容由当前参与者的 Session、Profile 和工具返回值决定。以后要让两人交换意见，可以显式传递一条公开论证，避免把对方的全部私有历史直接拼进请求。

## 2. 跟踪一次调用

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
4. 成功后 Session 追加 turn。开启 structured_memory 时才进行提取。指标里的 agent_id 标识此次调用属于哪个角色。

## 3. 为什么要区分 speaker 与 subject？

假设助手转述爱比克泰德的一项主张。摘录出自 interpretation，speaker 是 epictetus_agent。若被转述的是历史人物的立场，subject 是 epictetus，commitment 可标为 reported。若摘录来自用户的问题，speaker 是 user，即使用户正在谈论爱比克泰德。

仅更换系统提示词会漏掉工具的 subject 枚举。沿着 tools_for、build_extraction_request、validate_memory 阅读，检查同一份身份词表如何约束召回、提取和校验。现有 SQLite 会话沿用 Mill 的约定，新入口先使用独立内存会话。

## 4. 如何避免预设辩论结论？

[Epictetus](https://plato.stanford.edu/entries/epictetus/) 的指引关注判断与选择，[Epicurus](https://plato.stanford.edu/entries/epicurus/) 的指引关注快乐、痛苦与选择的后果。两者都可以追问「幸福」指什么。不要在 Profile 中写死赞成或反对。只有读到原文，才能判断某项具体主张能否归给作者。工具校验引用 ID，论证是否忠实仍需评估。

## 5. 离线练习

```sh
PYTHONPATH=src python -S examples/agent_profiles.py
PYTHONPATH=src python -S -m unittest tests.test_agent_profiles
```

第一条只预览提示和召回词表。第二条用临时语料与模拟响应跑完整调用链。阅读 [test_agent_profiles.py](../tests/test_agent_profiles.py) 中的跨角色引用测试，观察失败时为什么没有追加 turn。测试数据没有哲学史证据价值。

自测题：如果让两位哲学家共用一个 Session，即使各自使用独立 Corpus，对方的哪些信息仍可能进入下一轮请求？
