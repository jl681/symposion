# 02.3.4 · Belief Revision

## 从一次 distinguish 看立场变化

acts-01 中四次回应都选择了 distinguish。假如爱比克泰德原先就说「只要判断能力尚在，痛苦中仍可能幸福」，后来区分「痛苦本身」和「痛苦摧毁判断能力」，他可能只是在解释原有限定。如果开场说的是「德性在任何情况下都保证幸福」，后来才加入判断能力的条件，那就收窄了主张。判断差别需要保留原句。

[信念修订理论](https://plato.stanford.edu/entries/logic-belief-revision/)启发了这里的最小改动原则。一次最多检查一条己方主张，其他条目原样保留。我们没有实现 AGM 的逻辑闭包、一致性证明或依赖传播。[多智能体论辩中的承诺研究](https://www.sci.brooklyn.cuny.edu/~parsons/publications/journals/entcs.pdf)提供了区分公开发言与内部状态的视角。这里跟踪 Agent 在本场辩论中采用的解释，不能据此断言历史上的哲学家改变了信念。

## 从阅读到提交

1. [初始化](../src/symposion/mas/deliberation/beliefs.py)从双方成功开场的非 textual 主张和假设建立各自的快照。假设保留条件身份。排除一般前提、问题和推论，减少把转述当作己方承诺的机会。角色仍可能被模型标错。
2. read_peer 选定对方的一个焦点。revise_belief 读取问题、己方快照、对方论证图和私有复述。模型选一个有效 ID、操作、公开句子和私有理由。程序从复述绑定触发消息和节点。这个关联记录考察了什么，不能证明因果。
3. [select_act](../src/symposion/mas/deliberation/acts.py) 与回答共享提案。收窄或替换可以选择 revise，也能通过 distinguish 解释新界限。选择 clarify 行为是在问对方，修订操作 clarify 是在澄清己方。
4. [DebateResponse.validate](../src/symposion/mas/communication/response.py)要求变动句子在本轮非问题、非 textual 节点中完整出现，空白规范化后比较。论证图仍须连到结论，引用须本轮读过。提案格式错误和回答错误各最多修正一次。回答修正沿用原提案。
5. [共享运行时](../src/symposion/mas/runtime.py) 等双方成功后一起更新立场。任一方失败，本轮两条 `beliefs_after` 均为 null，保留尝试记录，停止辩论。私有状态对同伴不可见，操作者仍可在日志中查看。[命名辩论](cli-reference.md#named-debate-sessions)会保存立场快照和[修订历史](../src/symposion/mas/memory/belief_versions.py)，只供同场恢复与检查，不改写角色设定或原著。

| 操作 | 判断标准 | 提交结果 |
|---|---|---|
| retain | 换种说法、无关或理由不足 | 空 statement，原记录不变 |
| clarify | 显式说明原有条件 | 保留 ID，更新表述及来源 |
| narrow | 增加实质限制 | 保留 ID，更新适用范围及来源 |
| retract | 明确撤回，暂无替代 | 保留旧句，active 为 false，来源指向撤回声明 |
| replace | 改采不同主张 | 保留 ID，更新内容及来源 |

## 如何复核

从 [02.3.3](37-dialogue-act-selection.md) 的命令中去掉 `--no-belief-revision`，并更换 transcript 路径。新建辩论默认开启信念修订。模拟模型测试覆盖五种操作。两人三轮通常多四次模型调用，重试增加成本，全部撤回后跳过修订请求。metrics.belief_revision 已计入本轮总量。

以 1-epictetus/t1 为例，在 JSONL 中从 result.revision.before 找到旧句，根据 trigger_message 和 trigger_ref 读对方原论证，再看 statement、reason 和 beliefs_after。用更新后的 source_message 和 source_ref 核对公开节点。下一轮该作者的 before 应等于上轮提交的快照。

评测时先隐藏操作标签，单独根据旧句和新句分类，再核对焦点是否相关、限定有没有反转、公开回应与理由是否相符。记录无法判断的案例。程序无法判断同义改写是否被标成收窄，也不能保证 retain 的正文没有暗中改变立场。撤回一条假设后，依赖它的其他主张仍需复核。

## beliefs-01 的第三轮为什么失败

爱比克泰德选择 clarify 后，第一份回答没有在合格节点中完整复现公开修订句。模型重写整张图时又提交了空前提。第三轮双方都没有提交新快照。

现在若修订句非空，回答修正使用单步构图。模型提交节点、推论理由和目标引用，可将一个节点的完整 text 写成 `$revision`。程序在校验前将其展开为本轮公开句，从前提与假设构造指向唯一主张的推论。没有前提或假设仍会失败。这个机制只解决句子复现和连线问题，论据是否足以支撑修订仍需评估。
