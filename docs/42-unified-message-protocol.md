# 02.4.4.1 · Unified Message Protocol

## 为什么在 Hybrid 前做这一步

假设 Epictetus 同时收到 Epicurus 的开场和 Chair 关于这段开场的追问。两条消息可能讨论同一个前提，但作者、用途和可见范围不同。仅靠字符串拼接，后续代码很难判断谁在说话，也容易把主持人转发的观点算成主持人自己的主张。

现在两类消息都继承 [MessageEnvelope](../src/symposion/mas/communication/messages.py)。调用者可以先读取五个公共字段，再按消息类型解释内容。

| 字段 | 同行开场示例 | 主持任务示例 |
| --- | --- | --- |
| id | 1-epicurus | 1-chair-epictetus |
| round_id | 1 | 1 |
| sender_id | epicurus | chair |
| recipient_ids | epictetus | epictetus |
| kind | opening | assignment |
| payload | Argument 或纯文本 | Assignment |

表中两列分别展示两种拓扑。当前 centralized 的开场只发给 chair。主持任务沿用来源开场的轮次，表示它在第一轮结束时产生，供第二轮回应使用。

## 如何追踪观点归属

在 [centralized.py](../src/symposion/mas/topology/centralized.py) 中，Chair 看到两份公开论证图，为每位发言者选择对方的一个节点和一种挑战。假设它为 Epictetus 选中 Epicurus 的 a2，要求检查适用范围。

1. 程序从收件人为 chair 的开场中定位 1-epicurus，检查 a2 确实存在且不是问题节点。
2. `AssignmentMessage.from_opening` 从节点复制原文。任务携带 `source_message`、`source_node`、`excerpt`、`challenge` 和 `recipient`。收件人必须与消息头一致。
3. Epictetus 收到指定片段和问题。主持理由及另一份任务留在 ChairResult 中。回答引用仍需来自 Epictetus 自己读取的原著。

这就区分了任务发送者 chair、观点作者 epicurus 和回应者 epictetus。节点 ID 只在所属消息内有效，单独一个 a2 无法标识作者。

## 复习时注意的边界

- 统一的是内存中的消息接口。DebateMessage 通过 payload 属性读取原有 argument 或 body，保留旧 JSON 字段。ChairResult.transcript() 仍按原格式写出 assignments。
- `decode_message` 校验单条消息的结构。核对摘录真实性还需要来源图，不能仅凭反序列化成功就信任外部数据。
- 本节完成时，同行与主持任务仍走不同的投递路径。[02.4.4.2](43-unified-inbox-routing.md) 统一了投递入口，02.4.4.3 再分离用户问题与任务上下文。

离线练习见 [协议测试](../tests/mas/communication/test_message_protocol.py)。尝试改变收件人、冒用 chair 或选择问题节点，观察错误出现在哪一层。
