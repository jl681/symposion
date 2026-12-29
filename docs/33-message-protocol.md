# 02.2 · 消息协议与通信

[配置模型并导入语料](configuration.md)后运行以下命令。每次选择新的记录路径。模型请求可能产生费用。

```bash
symposion debate --live --no-structured-arguments --metrics --trace --transcript runs/exchange.jsonl
```

这条命令关闭结构化论证及依赖它的后续步骤，复现固定三轮的文本基线。每位角色每轮有独立的六步动作预算，顺利完成共六次发言。去掉 `--no-structured-arguments` 后恢复默认的结构化论证、同行阅读、立场修订和[对话行为选择](37-dialogue-act-selection.md)。此时还可启用[动态终止](39-dynamic-termination.md)。

## 从 Epicurus 的位置观察

| 轮次 | 私有历史 | 收到的公开消息 | 本轮目标 |
| --- | --- | --- | --- |
| 1 | 空 | 空 | 独立开场 |
| 2 | 自己的开场 | 1-epictetus | 质疑对方开场中的一项推论 |
| 3 | 自己的开场和质疑 | 1-epictetus、2-epictetus | 回应 2-epictetus，说明坚持或修订的理由 |

第三轮收到的 2-epictetus 指向 1-epicurus。Epicurus 自己发出了这条开场，所以它能在私有历史里找到原论证。校验目标时允许本人发过的消息，Inbox 只收投递给本人的消息。

## 跟着代码读

1. [messages.py](../src/symposion/mas/communication/messages.py) 定义不可变消息。build_inbox 按接收者和轮次筛选，再校验目标是否更早、类型正确、双方可见。
2. [run_decentralized](../src/symposion/mas/topology/decentralized.py) 选择阶段和收件人。[run_round](../src/symposion/mas/runtime.py) 从同一份已提交记录生成双方的上下文。两人都成功才提交。任一人失败会保留本轮尝试记录并结束，CLI 返回 1。
3. [build_request](../src/symposion/agent/turn_request.py) 通过 [DebateResponse](../src/symposion/mas/communication/response.py) 把 `inbox` 和 `target_message_id` 放进回应请求。用 `--trace` 查看最后一条 user 消息。对方的引用 ID 用于追踪论证，自己要引用原著仍需在本轮 Search 和 Read。
4. [通信测试](../tests/mas/topology/test_decentralized.py) 交换名单顺序，检查每一步发送给模拟客户端的消息。JSONL 的每行记录发言结果、公开消息、收件 ID 和指标。按 round_id 重建 Inbox 可回看信息流。模型采样结果以保存的回答为准。

复盘时沿着 reply → objection → opening 检查质疑是否准确复述了前提，以及回应是否解释了修改理由。消息 ID 能标明回应对象，语义质量需要阅读论证判断。
