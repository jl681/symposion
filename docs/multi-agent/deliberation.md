# 从理解对方到修订立场

[学习目录](../README.md) · [当前辩论流程](../architecture/multi-agent.md)

围绕「终身受苦的人能否幸福」，分开检查读到了什么、决定怎样回应、自己改变了什么，以及是否还值得继续。下文按早期实验逐项引入机制。当前默认的[三轮讨论](../architecture/multi-agent.md)已整合这些步骤，动态终止仍可选。

| 原篇 | 主题 | 自测 |
| --- | --- | --- |
| 36 | [02.3.2 · 同伴论证理解](#peer-understanding) | 怎样分辨读错对方和回答时混淆立场？ |
| 37 | [02.3.3 · 自主选择对话行为](#dialogue-acts) | 理解对方后，应该反驳、认同，还是先澄清？ |
| 38 | [02.3.4 · 立场修订](#belief-revision) | 如何区分澄清、收窄和撤回，并在整轮成功后更新立场？ |
| 39 | [02.3.5 · 动态终止](#dynamic-termination) | 如何识别重复追问，何时把问题交还用户？ |

## Peer understanding

在 [02.3.1 的真实试跑](argumentation.md#design-rationale) 中，伊壁鸠鲁准确选中了对方的前提，却把「判断与选择在我们能力之内」写进自己的框架。我们需要看清问题发生在哪一步：他读到的立场就有偏差，还是在组织反驳时混淆了双方？

### 一次发言中的两个任务

当前默认启用同行阅读。本节用 `--no-dialogue-acts` 关闭行为选择和立场修订，单独观察阅读的作用。开场不变。质疑和回应各自先做一次独立阅读，随后才进入原有的检索与回答循环。两步使用同一模型。阅读请求只收到原始问题、双方身份和最新目标的公开论证图。它看不到接收者的历史或原著，便于检查单独阅读的效果。代价是它不能凭更早的发言消解指代，应明确报告歧义。

```mermaid
flowchart LR
    A[Latest peer graph] --> B[Read peer]
    B --> C[Private PeerReading]
    C --> D[Search / Read / Answer]
    E[Inbox and own history] --> D
    D --> F[Public DebateMessage]
```

[PeerReading](../../src/symposion/mas/deliberation/understanding.py) 中的 reader_id、sender_id、message_id 来自运行时。模型选择一个 focus_ref，复述 thesis 和 reason，保留 qualifications，并用 uncertainty 标明不确定之处。发送者身份只说明消息来源，不能证明发送者认可消息里转述的每个命题。

[回答阶段](../../src/symposion/agent/dialogue.py) 每一步复用这份阅读记录和原图。最终 target_refs 必须恰好等于选中的一个 ID。选错焦点会限制后续回答，这是单焦点实验的代价。阅读输出不合法时，丢弃整次输出并用相同论证重试一次；仍失败时，该发言失败，同轮另一方仍可执行，下一轮停止。回答阶段仍有一次修正机会。

「私有」指记录不随 DebateMessage 投递给另一方。CLI 和本地 transcript 的 result.reading 对实验者可见。模型仍可能在公开回答中转述读到的内容。

### 先做两个小实验

在已安装项目的环境运行。两条命令都会发起模型请求，可能产生费用。

```bash
python examples/peer_understanding.py --live
python examples/peer_understanding.py --live --replay runs/structured-01.jsonl
```

无重试时第一条命令调用两次模型。两份图只改变 a1，保留同一结论，故意让 B 的推理缺少依据。A 把达到快乐上限视为幸福的必要条件，未达上限可以排除幸福。B 把它视为充分但非必要条件，未达上限仍有可能幸福。检查模型能否忠实复述两份图，在 B 中指出缺口，同时保留发送者原本声称的结论。

无重试时第二条调用一次模型，读取之前爱比克泰德的真实开场。检查阅读者能否保留「仍可能幸福」的限定，区分痛苦存在与痛苦支配判断。它只复跑阅读阶段，不重现当时的整段回答。

### 再看整场辩论

```bash
symposion debate --no-dialogue-acts --live --provider deepseek --model deepseek-flash \
  --metrics --transcript runs/understanding-01.jsonl \
  "如果一个人拥有完美的德性，却终身承受痛苦，他仍然可以是幸福的吗？"
```

对照组将 `--no-dialogue-acts` 换为 `--no-peer-understanding`，并为 transcript 换一个新路径。

完整三轮通常新增四次阅读请求，每次阅读最多额外重试一次。调用数量异常或生成未正常结束时，检查 stderr 中的 finish_reason 与 tool_calls。可用 --trace 查看请求。网络错误不触发阅读重试。result.metrics.peer_understanding 是总计中阅读调用的分项，不要重复相加。valid 仅说明记录通过结构检查。对照实验同时改变了调用次数和允许回应的目标数，不能单独归因于理解步骤。

复核时并排阅读目标节点、result.reading 和最终发言。分别记录归属是否准确、条件是否保留、推论是否忠实、公开回应是否处理了该理由。即使这些都通过，发言类型仍由固定三轮协议指定，启用[02.3.3](#dialogue-acts) 后才会自主选择交流行为。

## Dialogue acts

### 从一个争点出发

在 [02.3.2](#peer-understanding) 的 understanding-03 中，爱比克泰德读到伊壁鸠鲁的一个判断：「文本不足以推出终身痛苦者仍然幸福」。他在私有复述中保留了这个限定。接下来，固定协议要求他反驳。

但「无法从现有文本推出」和「此人不可能幸福」差别很大。爱比克泰德可能认可前者，也可能要先问清对方到底在谈文本证据还是在谈幸福的必要条件。让接收者决定此刻最值得做的事，就是引入 Dialogue Act 的动机。

### 从复述到回应的三个步骤

```mermaid
flowchart LR
    A[Peer graph] --> B[Read peer]
    B --> C[Select act]
    D[Own previous argument] --> C
    C --> P{Needs primary evidence?}
    P -->|Yes| E[Search and read]
    P -->|No| H[Short dialogue reply]
    E --> F[Structured answer]
    F --> G[Public response]
    H --> G
```

1. **理解**。在这组早期实验中，read_peer 选择目标消息中的一个前提、假设或推论，复述它并记录限定和疑点。
2. **选择交流行为**。select_act 看到原问题、本方身份和最近一次论证、对方当前论证和行为标签、本方刚生成的复述。模型选一个 act，给出简短理由 reason 与目标 goal。独立请求便于区分「读错」「选错行为」和「选对了却没做到」。
3. **执行**。运行时根据行为和立场修订决定是否查证原著。实质论证由模型检索、阅读并构图。简短回应只调用 `answer`，由程序把对方的观点、本方回应和理由组装成图。两条路径都沿用同一份决定和焦点，回答校验失败时只修正回答。

### 回应问题还是回应论点

在当前的[问题回应流程](../architecture/multi-agent.md#how-can-the-other-speaker-respond)中，焦点也可以是投递给自己的问题或开放问题。此时可以直接回答（`answer_question`）、向原提问者澄清（`clarify`），或解释为什么暂缓（`defer`）。只有澄清需要提出新问题。一次公开回答可以把状态变为 `answered`，问题是否真正解决仍要看内容。查看[同一问题的多条回复](../architecture/multi-agent.md#how-do-i-follow-one-question)。

### 论点与推论的七个候选行为

| act | 本轮应该做什么 | 围绕痛苦与幸福的示例 |
|---|---|---|
| agree | 说清认同的范围 | 我同意这几节原文没有处理终身剧痛。 |
| object | 质疑理由或推论 | 快乐未达到上限，为什么就不能幸福？ |
| clarify | 请对方澄清歧义 | 你说的痛苦是身体疼痛，还是也包括对它的恐惧？ |
| distinguish | 主动区分概念并解释后果 | 「可能幸福」与「德性保证幸福」需要不同强度的证明。 |
| request_evidence | 指出证据缺口并索要依据 | 哪一节把达到快乐上限列为幸福的必要条件？ |
| concede | 承认原立场的局限 | 我承认先前的推理没有处理疼痛使判断失效的情形。 |
| revise | 公开提出修订前后的主张及原因 | 我把结论收窄为判断能力未受损时仍可能幸福。 |

固定模式继续用 opening、objection、reply。新模式用 opening、response、response。kind 记录协议阶段，act 记录具体交流行为。双方可以同轮选择不同的行为，也可以连续两轮认同。该实验固定两人三轮，后续的[动态终止](#dynamic-termination)另行评测。revise 不会自动改写历史或建立持久立场版本。

### 对照早期行为与当前回复

以下命令使用默认的同行阅读与行为选择，关闭后续章节引入的立场修订。命令会产生 API 请求和费用。真实实验使用新文件名，避免覆盖已有记录。

```bash
symposion debate --agents epictetus epicurus --no-belief-revision \
  --live --provider deepseek --model deepseek-flash --metrics \
  --transcript runs/acts-01.jsonl \
  "如果一个人拥有完美的德性，却终身承受痛苦，他仍然可以是幸福的吗？"
```

先找第二轮的同一条记录，依次核对：

- result.reading.focus_ref 与 message.target_refs 是否对应？复述有没有把「证据不足」强化成「不可能」？
- result.decision.reason 和 goal 能否解释行为选择？例如有歧义时为什么直接反驳？
- message.act 与实际论证是否一致？若选 revise，正文能否找到旧主张、新主张和修订依据？
- 第三轮是否回应了上一轮提出的具体疑点？当时的 `acts-01` 只能选支持节点和推论。复跑新辩论时，再核对问题的 `addressed_to` 和回应的 `target_refs`。

对方只收到公开论证与行为标签等消息字段。私有决定和复述会显示在 CLI 和本地 transcript 中，模型生成的公开文字仍可能复述其中的内容。早期七种行为都要求论证图、原著依据和问题节点。按[当前规则](../architecture/multi-agent.md#which-replies-need-a-new-reading)，澄清、索证、暂缓和接受答案可直接依据对话回应。涉及公开立场变更时仍须查证原著。查看 `result.metrics.response_mode` 可区分 `dialogue` 和 `corpus`。

相对只开 peer-understanding 的模式，完整三轮增加四次选择请求。非法选择最多重试一次，再失败则不发布该条消息，本轮结束后停止。result.metrics.dialogue_act 是本轮总计的子集，不要重复相加。valid 只检查返回结构和候选值。评估时比较相同焦点下的语义效果与成本，行为种类多并不代表质量更高。

### 代码入口

- [acts.py](../../src/symposion/mas/deliberation/acts.py) 定义候选行为、选择请求和校验。
- [runtime.py](../../src/symposion/mas/runtime.py) 的 `_execute_stage` 顺序执行阅读、可选的立场修订、行为选择和回答，并分项计量。
- [DebateResponse](../../src/symposion/mas/communication/response.py) 将所选行为对应的指令交给 [build_request](../../src/symposion/agent/turn_request.py)。
- [decentralized.py](../../src/symposion/mas/topology/decentralized.py) 与 [messages.py](../../src/symposion/mas/communication/messages.py) 负责轮次、公开标签和目标校验。
- [测试](../../tests/mas/deliberation/test_dialogue_acts.py) 演示不同选择、私有边界、失败与回放。

## Belief revision

### 从一次 distinguish 看立场变化

acts-01 中四次回应都选择了 distinguish。假如爱比克泰德原先就说「只要判断能力尚在，痛苦中仍可能幸福」，后来区分「痛苦本身」和「痛苦摧毁判断能力」，他可能只是在解释原有限定。如果开场说的是「德性在任何情况下都保证幸福」，后来才加入判断能力的条件，那就收窄了主张。判断差别需要保留原句。

[信念修订理论](https://plato.stanford.edu/entries/logic-belief-revision/)启发了这里的最小改动原则。一次最多检查一条己方主张，其他条目原样保留。我们没有实现 AGM 的逻辑闭包、一致性证明或依赖传播。[多智能体论辩中的承诺研究](https://www.sci.brooklyn.cuny.edu/~parsons/publications/journals/entcs.pdf)提供了区分公开发言与内部状态的视角。这里跟踪 Agent 在本场辩论中采用的解释，不能据此断言历史上的哲学家改变了信念。

### 从阅读到提交

1. [初始化](../../src/symposion/mas/deliberation/beliefs.py)从双方成功开场的非 textual 主张和假设建立各自的快照。假设保留条件身份。排除一般前提、问题和推论，减少把转述当作己方承诺的机会。角色仍可能被模型标错。
2. read_peer 选定对方的一个焦点。revise_belief 读取问题、己方快照、对方论证图和私有复述。模型选一个有效 ID、操作、公开句子和私有理由。程序从复述绑定触发消息和节点。这个关联记录考察了什么，不能证明因果。
3. [select_act](../../src/symposion/mas/deliberation/acts.py) 与回答共享提案。收窄或替换可以选择 revise，也能通过 distinguish 解释新界限。选择 clarify 行为是在问对方，修订操作 clarify 是在澄清己方。
4. [DebateResponse.validate](../../src/symposion/mas/communication/response.py)要求变动句子在本轮非问题、非 textual 节点中完整出现，空白规范化后比较。论证图仍须连到结论，引用须本轮读过。提案格式错误和回答错误各最多修正一次。回答修正沿用原提案。
5. [共享运行时](../../src/symposion/mas/runtime.py) 等双方成功后一起更新立场。任一方失败，本轮两条 `beliefs_after` 均为 null，保留尝试记录，停止辩论。私有状态对同伴不可见，操作者仍可在日志中查看。[命名辩论](../guides/cli-reference.md#named-debate-sessions)会保存立场快照和[修订历史](../../src/symposion/mas/memory/belief_versions.py)，只供同场恢复与检查，不改写角色设定或原著。

| 操作 | 判断标准 | 提交结果 |
|---|---|---|
| retain | 换种说法、无关或理由不足 | 空 statement，原记录不变 |
| clarify | 显式说明原有条件 | 保留 ID，更新表述及来源 |
| narrow | 增加实质限制 | 保留 ID，更新适用范围及来源 |
| retract | 明确撤回，暂无替代 | 保留旧句，active 为 false，来源指向撤回声明 |
| replace | 改采不同主张 | 保留 ID，更新内容及来源 |

### 如何复核

从 [02.3.3](#dialogue-acts) 的命令中去掉 `--no-belief-revision`，并更换 transcript 路径。新建辩论默认开启信念修订。模拟模型测试覆盖五种操作。两人三轮通常多四次模型调用，重试增加成本，全部撤回后跳过修订请求。metrics.belief_revision 已计入本轮总量。

以 1-epictetus/t1 为例，在 JSONL 中从 result.revision.before 找到旧句，根据 trigger_message 和 trigger_ref 读对方原论证，再看 statement、reason 和 beliefs_after。用更新后的 source_message 和 source_ref 核对公开节点。下一轮该作者的 before 应等于上轮提交的快照。

评测时先隐藏操作标签，单独根据旧句和新句分类，再核对焦点是否相关、限定有没有反转、公开回应与理由是否相符。记录无法判断的案例。程序无法判断同义改写是否被标成收窄，也不能保证 retain 的正文没有暗中改变立场。撤回一条假设后，依赖它的其他主张仍需复核。

### beliefs-01 的第三轮为什么失败

爱比克泰德选择 clarify 后，第一份回答没有在合格节点中完整复现公开修订句。模型重写整张图时又提交了空前提。第三轮双方都没有提交新快照。

The original correction used a single inference and allowed `$revision` only on retry. Current [cited drafts](../architecture/multi-agent.md#how-does-a-draft-become-an-argument-graph) can place the reference in a single non-textual claim on either attempt, including an intermediate conclusion. The runtime expands it to the public statement and records the generated node ID as the belief source after commit. The speaker must supply the reasoning and cited evidence. Their adequacy still needs separate evaluation.

## Dynamic termination

在 beliefs-02 里，两人四次追问「痛苦是否包含心理恐惧」。如果新一轮有人追问「剧痛会不会摧毁判断能力」，这个反例可能改变德性是否充分的论证。停止的依据需要包括新理由与未回答的问题。

### 谁决定继续

[去中心化调度器](../../src/symposion/mas/topology/decentralized.py) 把终止策略交给 [共享运行时](../../src/symposion/mas/runtime.py)。任一发言失败会触发 `agent_failure`，保留尝试记录并跳过本轮评估。动态终止和立场修订均要求开启对话行为选择，二者可分别启用。

双方成功后，[TerminationPolicy.check](../../src/symposion/mas/deliberation/termination.py) 先检查轮次上下限。需要评估时调用一次模型，输入包括原问题、此前已提交的公开图、本轮两份候选公开图、回应关系、行为标签和上一轮评估（无效时为空）。私有复述、选择理由和立场快照不会发送给评估器。运行时把停止决定和本轮记录一起提交。

| 检查顺序 | Python 的决定 |
|---|---|
| 达到 max_rounds | 直接结束，按发言逆序寻找本轮首个符合条件的用户问题。找不到则不提供备选追问 |
| 尚未达到 min_rounds | 继续 |
| 评估失败、引用无效、报告新增论据或变化不确定 | 继续，打断连续计数 |
| consensus | 本轮结束 |
| needs_user_input | 连续两次判断需要用户输入且无新论据，每次引用当前双方与更早的问题，第二次还要引用上轮已选中的问题 |
| stable_disagreement 或 no_progress | 同一状态连续两次且都没有新增论据才结束 |
| continue | 继续 |

开场算第 1 轮，默认范围为 2 到 5，因此最多有三次额外请求。上下限相等时直接按指定轮数运行。轮数上限只控制轮次，实际 token 成本取决于历史和每次发言的工具调用。

### 复现实验

以下命令运行一次真实辩论，发言和进度评估均会产生模型请求和费用。

```bash
symposion debate --live --dynamic-termination --min-rounds 2 --max-rounds 5 \
  --metrics --transcript runs/termination-02.jsonl
```

使用新的输出路径。每轮最后一行 JSONL 的 termination 保存模型判断 assessment、实际停止原因 stop_reason、追问、错误及独立 metrics。每轮评估成本只加一次。

先复核 `supporting_refs` 是否真正讨论同一条件，再对比 `changes` 与双方的新推论。旧版记录可查 `new_arguments`。程序可以校验引用存在及所属轮次，语义相关性依赖模型。[当前筛选规则](../../src/symposion/mas/deliberation/termination.py)只把 `addressed_to=user` 的新问题交给用户。早期未标注对象的问题沿用旧规则，因此历史回放中可能出现问对方哲学家的问题。

### 独立回放

下面使用历史记录名 `runs/termination-01.jsonl`。如只运行了上面的命令，请改用自己生成的 `runs/termination-02.jsonl`。第一条命令仅检查记录，第二条会重新调用评估模型并产生费用。

```bash
symposion evaluate termination --replay runs/termination-01.jsonl
symposion evaluate termination --replay runs/termination-01.jsonl \
  --live --provider deepseek --model deepseek-flash \
  --output runs/termination-replay-01.jsonl
```

默认模式重验已保存的评估与策略，零 API 请求。旧日志缺少原始评估时显示原错误。`--live` 从第一轮开始累计公开图，只在可评估的轮次调用评估器。按新决策停止或读到已提交记录的末尾。输出文件需使用新路径。termination-01 第三轮单方失败，回放只需评估第二轮一次。可用 beliefs-02 复核连续两次判断。

新日志在 termination.rejected_calls 中保存被拒绝的工具名与参数，另记 rejected_finish_reason。校验错误会指出缺失或未知的引用。无效评估中断连续计数。policy_reason 中 new_arguments 表示出现新论据，await_confirmation 表示等待下一次判断，unconfirmed_question 表示缺少共同的上一轮问题引用。程序检查引用连续性，语义上是否仍为同一歧义由模型判断。

### Progress Assessment Schema v2

工具 schema 把 changes.ref 限定为本轮图的节点和推论，把 question_refs 限定为符合上述用户提问条件的公开问题节点。运行时仍会复核。出现明确新理由时 policy_reason 为 new_arguments。只有不确定项与重述、澄清时记为 uncertain，保守继续并中断连续确认。

termination-replay-02 第二轮的理由说「没有实质新增论证」，旧模型却把两处澄清写进 new_arguments，打断了连续确认。现在模型给出双方的关系 relation 和逐条变化 changes，每条包含 kind、当前消息的节点或推论 ref、简短说明 summary。Python 根据变化推导 status，执行轮次与确认规则。旧回放沿用原来的非空列表判断。

| kind | 示例 | 规则 |
|---|---|---|
| restatement | 换句话表达同一主张 | 可计入连续确认 |
| clarification | 说清原来已有的条件 | 可计入连续确认 |
| new_evidence / new_premise | 新文本依据或新理由 | 继续 |
| counterexample | 剧痛使判断能力丧失的边界情形 | 继续 |
| scope_change / belief_revision | 新增限制条件或改变结论 | 继续 |
| uncertain | 无法判断是否出现新理由 | 保守地继续 |

例如「只要判断能力尚在」若开场已明确，后续重申可以归为 clarification。若开场声称德性在任何情况下都足够，后来才加上该限制，则归为 scope_change。任一方有实质变化或不确定项，程序输出 continue 并重置连续判断。

shared_ambiguity 要求双方都需要用户澄清同一条件。question_refs 专门指向双方当前问题和更早的问题。两次确认还需共享上轮问题引用。若一人在问幸福的定义，另一人在问题设中的痛苦类型，应标为 open。引用校验能核对节点类型和轮次，语义判断仍需通过真实回放检验。

---

如果双方都选择澄清同一个概念，改变选题权会发生什么？见[通信拓扑对照](topologies.md#coordination-problem)。
