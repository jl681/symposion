# 02.3.2 · Peer Argument Understanding

在 [02.3.1 的真实试跑](35-argument-design-rationale.md) 中，伊壁鸠鲁准确选中了对方的前提，却把「判断与选择在我们能力之内」写进自己的框架。我们需要看清问题发生在哪一步：他读到的立场就有偏差，还是在组织反驳时混淆了双方？

## 一次发言中的两个任务

开启 `--peer-understanding` 后，开场不变。质疑和回应各自先做一次独立阅读，随后才进入原有的检索与回答循环。两步使用同一模型。阅读请求只收到原始问题、双方身份和最新目标的公开论证图。它看不到接收者的历史或原著，便于检查单独阅读的效果。代价是它不能凭更早的发言消解指代，应明确报告歧义。

```mermaid
flowchart LR
    A[Latest peer graph] --> B[Read peer]
    B --> C[Private PeerReading]
    C --> D[Search / Read / Answer]
    E[Inbox and own history] --> D
    D --> F[Public DebateMessage]
```

[PeerReading](../src/symposion/mas/understanding.py) 中的 reader_id、sender_id、message_id 来自运行时。模型选择一个 focus_ref，复述 thesis 和 reason，保留 qualifications，并用 uncertainty 标明不确定之处。发送者身份只说明消息来源，不能证明发送者认可消息里转述的每个命题。

[回答阶段](../src/symposion/agent/dialogue.py) 每一步复用这份阅读记录和原图。最终 target_refs 必须恰好等于选中的一个 ID。选错焦点会限制后续回答，这是单焦点实验的代价。阅读输出不合法时，丢弃整次输出并用相同论证重试一次；仍失败时，该发言失败，同轮另一方仍可执行，下一轮停止。回答阶段仍有一次修正机会。

「私有」指记录不随 DebateMessage 投递给另一方。CLI 和本地 transcript 的 result.reading 对实验者可见。模型仍可能在公开回答中转述读到的内容。

## 先做两个小实验

在已安装项目的环境运行。去掉 --live 只打印输入图，不请求模型。

```bash
python examples/peer_understanding.py --live
python examples/peer_understanding.py --live --replay runs/structured-01.jsonl
```

无重试时第一条命令调用两次模型。两份图只改变 a1，保留同一结论，故意让 B 的推理缺少依据。A 把达到快乐上限视为幸福的必要条件，未达上限可以排除幸福。B 把它视为充分但非必要条件，未达上限仍有可能幸福。检查模型能否忠实复述两份图，在 B 中指出缺口，同时保留发送者原本声称的结论。

无重试时第二条调用一次模型，读取之前爱比克泰德的真实开场。检查阅读者能否保留「仍可能幸福」的限定，区分痛苦存在与痛苦支配判断。它只复跑阅读阶段，不重现当时的整段回答。

## 再看整场辩论

```bash
symposion debate --topology decentralized --structured-arguments \
  --peer-understanding --live --provider deepseek --model deepseek-flash \
  --metrics --transcript runs/understanding-01.jsonl \
  "如果一个人拥有完美的德性，却终身承受痛苦，他仍然可以是幸福的吗？"
```

对照组去掉 --peer-understanding，并为 transcript 换一个新路径。离线流程预览可运行 `symposion debate --topology decentralized --structured-arguments --peer-understanding`，仅复制示例节点，不测语义。

完整三轮通常新增四次阅读请求，每次阅读最多额外重试一次。调用数量异常或生成未正常结束时，检查 stderr 中的 finish_reason 与 tool_calls。可用 --trace 查看请求。网络错误不触发阅读重试。result.metrics.peer_understanding 是总计中阅读调用的分项，不要重复相加。valid 仅说明记录通过结构检查。对照实验同时改变了调用次数和允许回应的目标数，不能单独归因于理解步骤。

复核时并排阅读目标节点、result.reading 和最终发言。分别记录归属是否准确、条件是否保留、推论是否忠实、公开回应是否处理了该理由。即使这些都通过，发言类型仍由固定三轮协议指定，启用[02.3.3](37-dialogue-act-selection.md) 后才会自主选择交流行为。
