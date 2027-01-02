# 论证图：从哲学发言到可检验的推论

[学习目录](../README.md) · [当前辩论流程](../architecture/multi-agent.md)

两位哲学家可以接受同一段原文，却不同意它是否足以推出结论。先从这个分歧推导图结构，再用一份提交示例检查节点、推论、引用和失败修正。当前问题节点的受众和回应方式见[问题追踪](../architecture/multi-agent.md#who-should-answer-a-question)。

| 原篇 | 主题 | 自测 |
| --- | --- | --- |
| 35 | [02.3.1 · 论证图的设计依据](#design-rationale) | 从文本辩论到论证图，为什么要给推论单独分配 ID？ |
| 34 | [02.3.1 · 结构化论证表示](#structured-arguments) | 为什么结构合法不等于论证忠实？同伴如何指认具体前提？ |

## Design rationale

从 [02.2 消息协议](communication.md#message-protocol) 走到 [02.3.1 结构化论证](#structured-arguments)，关键问题是：**如果我接受你引用的原文，却不同意你从中推出的结论，我应该把反驳指向哪里？**

运行命令、字段定义和代码入口见[实现与校验](#structured-arguments)。

### 1. 从一场成功送达、却没有充分交锋的辩论开始

> 如果一个人拥有完美的德性，却终身承受痛苦，他仍然可以是幸福的吗？

在文本试跑 `debate-04` 中，双方完成了开场、质疑和回应。第二轮的两条消息都标为 `objection`，也都指向了对方的开场。但爱比克泰德主要重述判断与选择的可控性，伊壁鸠鲁主要重述痛苦与快乐的关系。读者仍需自己判断双方到底在哪一步产生分歧。

当时消息有三个可用线索。发言类型说明本轮任务，目标消息 ID 说明在回应谁的哪次发言，文末引用列出用过哪些段落。它们都无法直接回答两个问题：

1. 对方质疑的是某段原著的解读，还是由前提推出结论的那一步？
2. 某段原著支撑了哪一句话？哪一步加入了哲学家 Agent 自己的假设？

单次试跑无法证明自由文本导致了重复。我们先把争点变成可以指认、回放和检查的对象，再测试这一变化能否改善交流。为此保留固定三轮文本模式，同时增加 `--structured-arguments`。

### 2. 用一个论证推导出数据结构

以下是根据试跑重建的教学示例。编号仅用于本例，文字也不代表哲学家原话。

#### 第一步：给主张和理由分别编号

| ID | 角色 | 内容 |
|---|---|---|
| p1 | premise | 《主要准则》第 3 节把快乐的上限与消除一切痛苦联系起来。 |
| p2 | premise | 假设此人的剧痛持续存在，始终没有消失。 |
| t1 | thesis | 此人无法幸福。 |

此时已经能单独质疑 p2。例如，终身患病是否等于每一刻都处于剧痛？[《主要准则》第 4 节](https://classics.mit.edu/Epicurus/princdoc.html)还谈到长期患病时快乐可能超过痛苦。这个限定会影响我们如何理解题设。

#### 第二步：把缺少的假设暴露出来

即使接受 p1、p2，也只说明此人没有达到快乐的上限。要推出 t1，至少还需要讨论一个连接条件：

> **a1 · assumption**　达到快乐的上限是幸福的必要条件。

这是我们重建的一种可能假设，不能把它记成第 3 节直接陈述的命题。对方完全可以接受 p1，同时要求为 a1 辩护。

#### 第三步：让推论本身也可以被引用

```mermaid
graph LR
    P1["p1 · Pleasure reaches its limit when all pain is removed"] --> I1
    P2["p2 · Pain persists"] --> I1
    A1["a1 · Happiness requires maximal pleasure"] --> I1
    I1["i1 · Inference"] --> T1["t1 · Happiness is impossible"]
```

这里的 `i1` 把三项理由放在一起。它的 `warrant` 可以写成「持续的痛苦使快乐无法达到上限；若达到上限又是幸福的必要条件，就无法满足这一条件」。

`a1` 是可单独接受或拒绝的命题，`warrant` 解释这组前提怎样支持结论。如果一条 warrant 中藏着双方真正有争议的条件，就值得像上面这样把它提取为独立假设。程序可以检查推论引用的 ID，却不能自动发现全部隐含假设。

#### 第四步：把论证放回交流过程

如果上图属于消息 `1-epicurus`，对方可以用下面这两个字段定位它：

```json
{
  "target_message_id": "1-epicurus",
  "target_refs": ["a1", "i1"]
}
```

ID 只在单条消息内唯一。不同发言都可以有 `a1`，需要结合消息 ID 才能定位。程序按角色判断目标是否合法，字母前缀只是命名习惯。实际试跑中就有叫 `i1` 的 premise。

目前这两个字段只说明整条回复指向哪里。它们还无法表达「我的 p2 反驳你的 a1」，也无法证明我准确理解了 a1。

### 3. 哪些理论影响了这些决定？

| 设计问题 | 阅读依据 | 我们采用的部分及边界 |
|---|---|---|
| 为什么列出证据还不够？ | [Toulmin Model 概览](https://owl.purdue.edu/owl/general_writing/academic_writing/historical_perspectives_on_argumentation/toulmin_argument.html) | 区分 claim、grounds 和 warrant。我们用 thesis、前提与推论说明来表达，尚未为 backing、qualifier、rebuttal 分设字段。 |
| 为什么给推论单独分配 ID？ | [AIF 与论证模式](https://fouad.zablith.org/docs/cmna2007.pdf) | 借鉴信息节点与论证关系分离的思路。一个 Inference 可连接多个前提和一个结论。当前只表达单条发言内的支持关系，未实现完整 AIF 交换格式。 |
| 为什么分开存消息和论证？ | [IAT 标注指南](https://www.arg.tech/f/IAT_guidelines_and_tutorials-2023-10.pdf) | 区分说话行为和命题内容。同一个命题可以被提出、转述或质疑。当前消息类型由轮次决定，尚未表达每个命题的说话者承诺。 |
| 为什么保留开放问题？ | [Conklin 与 Begeman 的 gIBIS](https://www.gerrystahl.net/teaching/winter12/Conklin_gIBIS.pdf) | 从问题、立场与论据的组织方式得到启发。question 记录未决争点，不参与支持推论。项目尚未建立跨轮次的议题网络。 |
| LLM 如何参与维护论证？ | [GroundWork](https://arxiv.org/abs/2611.09840) | 参考类型化论证图与可检查的编辑操作。该研究关注人机协作，不能据此断定这种表示能提高双 Agent 辩论质量。 |

这几项是[项目调研记录](../../plan.md)中的设计参考。下面的约束由 Symposion 自行选择，也可以通过实验修改。

### 4. 为什么选择这一版实现？

| 取舍 | 收益 | 代价 |
|---|---|---|
| 每次发言有一个 thesis，非问题节点都必须沿无环支持路径到达它 | 容易识别讨论焦点，拒绝循环和游离前提 | 并列结论、纯澄清和暂不表态很难表达。[自主对话行为](deliberation.md#dialogue-acts)即使选了澄清，也需要构图。 |
| 分开记录 role 和 basis | role 表示论证功能，basis 表示原著陈述、解释或应用。例如 p1 和 p2 都是前提，前者来自文本，后者来自题设的具体读法。 | 两个维度仍不能表示这是谁的观点，或发言者是否认可它。 |
| 模型通过终结动作直接生成图，程序从图渲染正文 | 省去单独的抽取调用，正文与图只有一个内容来源 | 模型必须同时处理哲学内容和格式约束。若失败率或成本过高，可与先写正文再抽取比较。 |
| 节点绑定本轮已读引用，至少一个非问题节点有引用 | 可以追踪原文出处，防止仅在追问挂引用就通过 | 不保证每条推论都有证据，更不能证明引用支持了该命题。 |
| 固定三轮协议中的质疑和回应仅能指向前提、假设或推论 | 要求发言者定位可讨论的理由 | 直接回答同伴的开放问题需要其他行为规则。 |

代码阅读顺序建议从 [Argument 的结构约束](../../src/symposion/domain/argument.py) 开始，再看 [消息及目标校验](../../src/symposion/mas/communication/messages.py)、[辩论回应约束](../../src/symposion/mas/communication/response.py) 与 [请求构建](../../src/symposion/agent/turn_request.py) 和 [修正](../../src/symposion/agent/recovery.py)。模型负责提出论证，程序决定是否接受其结构。通过校验后，Inbox 只给模型传图和必要元数据，完整正文留给 CLI 与回放。

### 5. 真实试跑改变了我们对问题的理解

同一问题、两位哲学家、DeepSeek Flash、固定三轮。以下汇总来自本地运行记录，耗时为六次发言耗时之和。

| 运行 | LLM 调用 | 输入 tokens | 输出 tokens | 耗时 |
|---|---:|---:|---:|---:|
| 文本 debate-04 | 34 | 92,335 | 6,776 | 49.86 秒 |
| 结构化 structured-01 | 37 | 154,907 | 8,321 | 55.54 秒 |

结构化运行的输入多约 68%。两次开场、检索路径和修正次数有差异，不能把增量全部归因于图结构，也不能从一组样本断定讨论质量提高了。评估要分三层：

1. **结构合法性**。六次发言五次首次通过，一次把结论同时用作自身前提，修正后通过。四条后续发言的目标引用均合法。
2. **语义忠实度**。`2-epicurus` 的 `a1` 把判断与选择的可控性写进了伊壁鸠鲁自己的框架。读者很难分辨他是在复述对方、暂时接受对方，还是主张己方也认可这一前提。
3. **下游使用**。`2-epictetus` 指向了 `1-epicurus` 的 `i4`，但主要重述自己的可控性论证。到第三轮，双方才更明确地提出「两人说的幸福是否相同」。目标定位成功和实际回应质量需要分别评分。

### 6. 如何检查接收者有没有用到前提？

可以用上面的 a1 做一组最小对照。固定发送者、题设、原著材料和节点 ID，只改变一条假设：

- A 版：达到快乐上限是幸福的必要条件。
- B 版：达到快乐上限是幸福的充分条件，但并非必要条件。

检查接收者能否准确复述条件方向、指明假设属于谁，并解释为什么 B 版中「没有达到上限」不足以推出「不幸福」。如果两版都只回答「我认为幸福取决于选择」，即便目标 ID 全部正确，也不能确认它用到了变化的前提。

[同行理解实验](deliberation.md#peer-understanding)提供了这组 A/B 输入和运行方法。检查阅读模型对限定条件的复述后，还需对照最终公开回答，才能判断该条件是否影响了后续论证。

## Structured arguments

本节沿用 [02.2 的固定三轮文本基线](communication.md#message-protocol)，只增加一层论证图，保留 `opening → objection → reply` 的轮次、目标校验和结束条件。

下面用固定三轮的运行参数复核前面的设计。新发言中 `question` 还记录 [`addressed_to`](../architecture/multi-agent.md#who-should-answer-a-question)，旧记录可保留未标注的问题。

### 生成结构化论证

[配置模型并导入语料](../guides/configuration.md)后运行以下命令。`--no-peer-understanding` 关闭同行阅读及后续的立场修订和对话行为选择。模型请求可能产生费用。

```sh
symposion debate --live --no-peer-understanding --metrics --transcript runs/structured-01.jsonl
```

Current structured debates use an [ordered draft](../architecture/multi-agent.md#how-does-a-draft-become-an-argument-graph) for cited contributions. The runtime builds the public graph and renders its text.

### 图结构

`Argument` 由节点和推论组成：

- `ArgumentNode`：局部 ID、`role`（`thesis` / `premise` / `assumption` / `question`）、`basis`（`textual` / `interpretation` / `application`）、单句命题和逐节点 `citations`。
- `Inference`：局部 ID、非空 `premises`、`conclusion` 和非空 `warrant`。

The [builder](../../src/symposion/agent/tools/argument_draft.py) assigns node IDs by role and converts earlier draft positions into premise IDs. Each support entry supplies one warrant for the containing claim. `Argument.from_submission` assigns inference IDs and validates the graph. Earlier protocols supplied node IDs explicitly. Replay uses `Argument.from_dict` to preserve already published IDs.

早期消息的公共 `body` 由结构确定性渲染。下面保留一个还没有提问对象的历史示例。

```text
[t1] thesis/interpretation: Suppressing an opinion is unjustified.
[p1] premise/textual [mill_p1]: Mill warns that opinion may be true.
[a1] assumption/interpretation: People can always err.
[q1] question/interpretation: Who decides whether an opinion is false?
[i1] inference [p1], [a1] -> [t1]: Fallibility blocks justified suppression.
```

程序在提交前检查 ID 是否唯一且形如 `t1`，图是否只有一个 `thesis` 且至少有一条推论支持它。所有非 `question` 节点都要通向 `thesis`，不能有悬空引用或环。需要原著依据的论证至少有一个非问题节点带引用，每个 `textual` 节点都要引用本轮读过的段落，同一节点内的引用不能重复。

对于[简短回应](../architecture/multi-agent.md#which-replies-need-a-new-reading)，运行时生成 `basis=dialogue` 的小图。发言者在 `p1` 复述对方观点，在 `t1` 回应，用 `i1` 说明理由，必要时用 `q1` 提问。这类图不含原著引用，发言者只能明确认可自己的 `t1`。普通论证工具不能提交 `dialogue` 节点。

`StructuredAnswer` 不含自由文本字段，`citations` 由节点引用去重派生。`DebateMessage` 在结构化消息上强制 `body == argument.render()` 且 `passage_ids == argument.passage_ids`，因此无法在结构之外夹带未声明主张。

### 为什么结构错误后只重试一步推论

**Historical behavior.** The following section describes the earlier graph protocol. Current cited drafts allow [one targeted correction](../architecture/multi-agent.md#how-does-a-speaker-correct-an-answer). When a single support list fails, the speaker can replace that list while preserving the other reasoning steps. The runtime validates the complete result against the same target and evidence.

在 understanding-02 的第二轮，Epicurus 首次漏掉 textual 节点引用，重写时又把结论放进了自己的前提列表。失败记录没有保存被拒绝的原图，无法确定具体节点。

首次提交仍允许多步图。如果构图校验失败，唯一一次修正改用 nodes、warrant 和 target_refs。模型重新选择能共同支撑主张的前提和假设，程序将它们连接到唯一 thesis，question 不参与推理。例如 p1 和 a1 共同指向 t1，模型解释这一步为何成立。程序不改写原图，也不自动补引用。若只能给出较弱的主张，模型应收窄结论。

此路径保证单步图不会把结论用作自身前提，但可能损失中间推理。仍需检查引文、争点和理由。目标选择等非构图错误沿用原格式修正。比较论证深度时应区分首次通过与修正后通过的样本。

### 定位对方的具体论点

后续发言通过 `target_refs` 指向目标消息中的前提、假设或推论 ID，例如 `["p1"]` 或 `["i1"]`。程序检查引用确实存在于目标消息的论证图中，且目标对当前接收者可见；无效目标会被要求在同一次修正中重写。`target_message_id` 仍由固定的三轮协议决定，02.3.1 尚未让 Agent 自主选择交流行为。

02.3.1 的固定三轮协议不允许仅指向 thesis 或 question，也不接受合法与非法目标混用。当前的[目标校验](../../src/symposion/mas/communication/messages.py)允许单独选择一个发给自己的问题或开放问题，不能把问题和另一个目标混用。模型收到的结构化 Inbox 保留论证图和消息元数据，省略可从图还原的 body、passage_ids。CLI 与 transcript 仍保留完整内容。

### 如何读指标

每次结构化发言的 metrics 都记录以下字段。

- `first_pass_valid` 表示首次答案是否通过。旧记录中的脚本预览和未进入答案校验的失败为 null，计算首次通过率时排除这些记录，并单独报告未完成次数。
- `correction_count` 和 `correction_reasons` 记录触发答案修正的次数和原因，不计检索重试。
- `recovered` 表示触发修正后是否成功完成发言。未修正时为 null，计算恢复率时只统计触发修正的发言。

### 保存与回放

新 transcript 每行增加：

- `protocol`：`text` 或 `structured`
- `argument_schema_version`：结构化模式为 `1`

旧 JSONL 行没有这些字段和 `argument`/`target_refs` 时仍按原文本消息解析。结构化消息保存嵌套 `argument`，按 `round_id` 重建 Inbox 时同时校验目标消息与目标节点/推论引用。

### 边界

离线测试验证的是结构合法性、渲染唯一来源、私有边界、修正路径与回放。它不能证明节点忠实表达了发言、角色和 warrant 合理、引文真的支持该节点，也不能证明同伴实际使用了节点 ID。这些语义忠实度和下游可用性评估仍见 [TODO](../../TODO.md)。

### 跟着代码读

1. [argument.py](../../src/symposion/domain/argument.py) 定义节点、推论、图级校验和确定性渲染。
2. [actions.py](../../src/symposion/agent/actions.py) 的 `StructuredAnswer` 把结构作为唯一内容来源。
3. [structured_answer.py](../../src/symposion/agent/tools/structured_answer.py) 提供结构化 `answer` 的 schema、解码器、引用校验与单步修正。[tools_for](../../src/symposion/agent/tools/__init__.py) 通过 `structured=True` 切换回答格式。
4. [turn_request.py](../../src/symposion/agent/turn_request.py) 构造请求，[dialogue.py](../../src/symposion/agent/dialogue.py) 检查本轮已读引用，[recovery.py](../../src/symposion/agent/recovery.py) 构造修正请求。[DebateResponse](../../src/symposion/mas/communication/response.py) 提供辩论提示、目标 ID 和追问节点约束。
5. [messages.py](../../src/symposion/mas/communication/messages.py) 校验结构化消息的渲染正文、聚合引用与目标引用。
6. [decentralized.py](../../src/symposion/mas/topology/decentralized.py) 按配置运行结构化交换。[debate.py](../../src/symposion/cli/debate.py) 读取命令行开关并通过 [exchange_row](../../src/symposion/mas/persistence/transcript.py) 输出带版本号的 JSONL。新发言需要 `--live`，离线检查使用下列测试。
7. [论证与消息测试](../../tests/mas/test_argument.py)、[解码测试](../../tests/agent/test_structured_decoding.py)、[修正测试](../../tests/mas/communication/test_structured_correction.py) 和 [结构化交换测试](../../tests/mas/communication/test_structured_exchange.py) 覆盖拒绝路径、请求隔离、修正与回放。

---

图结构通过校验后，可以用[同行理解实验](deliberation.md#peer-understanding)检查接收者有没有读对条件和立场。
