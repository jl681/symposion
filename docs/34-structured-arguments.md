# 02.3.1 · 结构化论证表示

本节沿用 02.2 的固定三轮文本基线，只增加一层论证图，保留 `opening → objection → reply` 的轮次、目标校验和结束条件。

设计背景与真实试跑分析见[我们为什么把哲学发言拆成论证图](35-argument-design-rationale.md)。

## 生成结构化论证

[配置模型并导入语料](configuration.md)后运行以下命令。`--no-peer-understanding` 关闭同行阅读及后续的立场修订和对话行为选择。模型请求可能产生费用。

```sh
symposion debate --live --no-peer-understanding --metrics --transcript runs/structured-01.jsonl
```

结构化模式下，模型只提交论证图与目标引用，不再提交自由正文。

## 图结构

`Argument` 由节点和推论组成：

- `ArgumentNode`：局部 ID、`role`（`thesis` / `premise` / `assumption` / `question`）、`basis`（`textual` / `interpretation` / `application`）、单句命题和逐节点 `citations`。
- `Inference`：局部 ID、非空 `premises`、`conclusion` 和非空 `warrant`。

模型提交节点 ID，推论只提交 premises、conclusion 和 warrant。推论的端点只引用节点，所以程序可以按顺序生成 i1、i2 等推论 ID，跳过已被节点占用的编号。重复节点会让端点产生歧义，仍需模型修正。对方的 target_refs 和已保存的消息 ID 均保持原样。回放使用 Argument.from_dict，只有新提交使用 Argument.from_submission。

例如一条消息的公共 `body` 由结构确定性渲染为：

```text
[t1] thesis/interpretation: Suppressing an opinion is unjustified.
[p1] premise/textual [mill_p1]: Mill warns that opinion may be true.
[a1] assumption/interpretation: People can always err.
[q1] question/interpretation: Who decides whether an opinion is false?
[i1] inference [p1], [a1] -> [t1]: Fallibility blocks justified suppression.
```

程序在提交前检查结构不变量：ID 唯一且形如 `t1`（避免与含下划线的原著 ID 冲突）；恰好一个 `thesis`；至少一条支持 `thesis` 的推论；无悬空引用、无环；所有非 `question` 节点都通向 `thesis`；`textual` 节点必须有引用；同一节点内的引用不重复，所有节点引用都来自本轮实际读过，至少一个非问题节点带引用。

`StructuredAnswer` 不含自由文本字段，`citations` 由节点引用去重派生。`DebateMessage` 在结构化消息上强制 `body == argument.render()` 且 `passage_ids == argument.passage_ids`，因此无法在结构之外夹带未声明主张。

## 为什么结构错误后只重试一步推论

在 understanding-02 的第二轮，Epicurus 首次漏掉 textual 节点引用，重写时又把结论放进了自己的前提列表。失败记录没有保存被拒绝的原图，无法确定具体节点。

首次提交仍允许多步图。如果构图校验失败，唯一一次修正改用 nodes、warrant 和 target_refs。模型重新选择能共同支撑主张的前提和假设，程序将它们连接到唯一 thesis，question 不参与推理。例如 p1 和 a1 共同指向 t1，模型解释这一步为何成立。程序不改写原图，也不自动补引用。若只能给出较弱的主张，模型应收窄结论。

此路径保证单步图不会把结论用作自身前提，但可能损失中间推理。仍需检查引文、争点和理由。目标选择等非构图错误沿用原格式修正。比较论证深度时应区分首次通过与修正后通过的样本。

## 定位对方的具体论点

后续发言通过 `target_refs` 指向目标消息中的前提、假设或推论 ID，例如 `["p1"]` 或 `["i1"]`。程序检查引用确实存在于目标消息的论证图中，且目标对当前接收者可见；无效目标会被要求在同一次修正中重写。`target_message_id` 仍由固定的三轮协议决定，02.3.1 尚未让 Agent 自主选择交流行为。

固定三轮协议不允许仅指向 thesis 或 question，也不接受合法与非法目标混用。模型收到的结构化 Inbox 保留论证图和消息元数据，省略可从图还原的 body、passage_ids。CLI 与 transcript 仍保留完整内容。

## 如何读指标

每次结构化发言的 metrics 都记录以下字段。

- `first_pass_valid` 表示首次答案是否通过。旧记录中的脚本预览和未进入答案校验的失败为 null，计算首次通过率时排除这些记录，并单独报告未完成次数。
- `correction_count` 和 `correction_reasons` 记录触发答案修正的次数和原因，不计检索重试。
- `recovered` 表示触发修正后是否成功完成发言。未修正时为 null，计算恢复率时只统计触发修正的发言。

## 保存与回放

新 transcript 每行增加：

- `protocol`：`text` 或 `structured`
- `argument_schema_version`：结构化模式为 `1`

旧 JSONL 行没有这些字段和 `argument`/`target_refs` 时仍按原文本消息解析。结构化消息保存嵌套 `argument`，按 `round_id` 重建 Inbox 时同时校验目标消息与目标节点/推论引用。

## 边界

离线测试验证的是结构合法性、渲染唯一来源、私有边界、修正路径与回放。它不能证明节点忠实表达了发言、角色和 warrant 合理、引文真的支持该节点，也不能证明同伴实际使用了节点 ID。这些语义忠实度和下游可用性评估仍见 [TODO](../TODO.md)。

## 跟着代码读

1. [argument.py](../src/symposion/domain/argument.py) 定义节点、推论、图级校验和确定性渲染。
2. [actions.py](../src/symposion/agent/actions.py) 的 `StructuredAnswer` 把结构作为唯一内容来源。
3. [structured_answer.py](../src/symposion/agent/tools/structured_answer.py) 提供结构化 `answer` 的 schema、解码器、引用校验与单步修正。[tools_for](../src/symposion/agent/tools/__init__.py) 通过 `structured=True` 切换回答格式。
4. [turn_request.py](../src/symposion/agent/turn_request.py) 构造请求，[dialogue.py](../src/symposion/agent/dialogue.py) 检查本轮已读引用，[recovery.py](../src/symposion/agent/recovery.py) 构造修正请求。[DebateResponse](../src/symposion/mas/communication/response.py) 提供辩论提示、目标 ID 和追问节点约束。
5. [messages.py](../src/symposion/mas/communication/messages.py) 校验结构化消息的渲染正文、聚合引用与目标引用。
6. [decentralized.py](../src/symposion/mas/topology/decentralized.py) 按配置运行结构化交换。[debate.py](../src/symposion/cli/debate.py) 读取命令行开关并通过 [exchange_row](../src/symposion/mas/persistence/transcript.py) 输出带版本号的 JSONL。新发言需要 `--live`，离线检查使用下列测试。
7. [论证与消息测试](../tests/mas/test_argument.py)、[解码测试](../tests/agent/test_structured_decoding.py)、[修正测试](../tests/mas/communication/test_structured_correction.py) 和 [结构化交换测试](../tests/mas/communication/test_structured_exchange.py) 覆盖拒绝路径、请求隔离、修正与回放。
