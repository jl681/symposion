# 02.3.3 · Dialogue Act Selection

## 从一个争点出发

在 [02.3.2](36-peer-understanding.md) 的 understanding-03 中，爱比克泰德读到伊壁鸠鲁的一个判断：「文本不足以推出终身痛苦者仍然幸福」。他在私有复述中保留了这个限定。接下来，固定协议要求他反驳。

但「无法从现有文本推出」和「此人不可能幸福」差别很大。爱比克泰德可能认可前者，也可能要先问清对方到底在谈文本证据还是在谈幸福的必要条件。让接收者决定此刻最值得做的事，就是引入 Dialogue Act 的动机。

## 三个连续决策

```mermaid
flowchart LR
    A[Peer graph] --> B[Read peer]
    B --> C[Select act]
    D[Own previous argument] --> C
    C --> E[Search and read]
    E --> F[Structured answer]
    F --> G[Public response]
```

1. **理解**。read_peer 选择目标消息中的一个前提、假设或推论，复述它并记录限定和疑点。
2. **选择交流行为**。select_act 看到原问题、本方身份和最近一次论证、对方当前论证和行为标签、本方刚生成的复述。模型选一个 act，给出简短理由 reason 与目标 goal。独立请求便于区分「读错」「选错行为」和「选对了却没做到」。
3. **执行**。原 Agent Loop 仍负责选择工具与构图。每一步复用同一份决定和焦点。回答校验失败时只修正回答，不重新选择行为。

## 七个候选行为

| act | 本轮应该做什么 | 围绕痛苦与幸福的示例 |
|---|---|---|
| agree | 说清认同的范围 | 我同意这几节原文没有处理终身剧痛。 |
| object | 质疑理由或推论 | 快乐未达到上限，为什么就不能幸福？ |
| clarify | 请对方澄清歧义 | 你说的痛苦是身体疼痛，还是也包括对它的恐惧？ |
| distinguish | 主动区分概念并解释后果 | 「可能幸福」与「德性保证幸福」需要不同强度的证明。 |
| request_evidence | 指出证据缺口并索要依据 | 哪一节把达到快乐上限列为幸福的必要条件？ |
| concede | 承认原立场的局限 | 我承认先前的推理没有处理疼痛使判断失效的情形。 |
| revise | 公开提出修订前后的主张及原因 | 我把结论收窄为判断能力未受损时仍可能幸福。 |

固定模式继续用 opening、objection、reply。新模式用 opening、response、response。kind 记录协议阶段，act 记录具体交流行为。双方可以同轮选择不同的行为，也可以连续两轮认同。仍然固定两人三轮，暂不自主决定收件人或终止。revise 不会自动改写历史或建立持久立场版本。

## 运行和检查

脚本预览只演示数据流，两方都会选择预设的 clarify，不调用模型。

```bash
symposion debate --topology decentralized --structured-arguments --peer-understanding --dialogue-acts
```

真实实验使用新文件名，避免覆盖已有记录。

```bash
symposion debate --agents epictetus epicurus --topology decentralized \
  --structured-arguments --peer-understanding --dialogue-acts \
  --live --provider deepseek --model deepseek-flash --metrics \
  --transcript runs/acts-01.jsonl \
  "如果一个人拥有完美的德性，却终身承受痛苦，他仍然可以是幸福的吗？"
```

先找第二轮的同一条记录，依次核对：

- result.reading.focus_ref 与 message.target_refs 是否对应？复述有没有把「证据不足」强化成「不可能」？
- result.decision.reason 和 goal 能否解释行为选择？例如有歧义时为什么直接反驳？
- message.act 与实际论证是否一致？若选 revise，正文能否找到旧主张、新主张和修订依据？
- 第三轮是否回应了上一轮提出的具体疑点？当前焦点仍限于支持节点和推论，不能直接选 question 节点。这会限制问答式交流。

对方只收到公开论证与行为标签等消息字段。私有决定和复述会显示在 CLI 和本地 transcript 中，模型生成的公开文字仍可能复述其中的内容。所有行为仍需有论证图、原著依据与问题节点，因此纯粹的一句澄清目前也需要解释为何值得追问。

相对只开 peer-understanding 的模式，完整三轮增加四次选择请求。非法选择最多重试一次，再失败则不发布该条消息，本轮结束后停止。result.metrics.dialogue_act 是本轮总计的子集，不要重复相加。valid 只检查返回结构和候选值。评估时比较相同焦点下的语义效果与成本，行为种类多并不代表质量更高。

## 代码入口

- [acts.py](../src/symposion/mas/acts.py) 定义候选行为、选择请求和校验。
- [independent.py](../src/symposion/mas/independent.py) 的 run_stage 顺序执行阅读、选择和回答，并分项计量。
- [dialogue.py](../src/symposion/agent/dialogue.py) 将所选行为对应的指令交给工具决策循环。
- [decentralized.py](../src/symposion/mas/decentralized.py) 与 [messages.py](../src/symposion/mas/messages.py) 负责轮次、公开标签和目标校验。
- [测试](../tests/test_dialogue_acts.py) 演示不同选择、私有边界、失败与回放。
