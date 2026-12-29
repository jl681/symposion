# 01.4.2 · Short-term Memory & Context Management

[学习目录](README.md) · [选择历史](../src/symposion/agent/history.py) · [会话](../src/symposion/agent/session.py) · [组装请求](../src/symposion/agent/turn_request.py) · [测试](../tests/agent/test_chat.py)

## 同一个 Session，两个视角

假设已经完成五轮，用户正在问第六个问题。窗口大小为 3 时，先在纸上写出模型收到的消息，再对照下面的图。

~~~mermaid
flowchart LR
    S["Session.turns (T1–T5)"] --> H["/history (T1–T5)"]
    S --> M["select_history(K=3)"]
    M --> P["Snapshot (T3–T5)"]
    P --> B[build_request]
    C["Current State (Q6)"] --> B
    B --> L[LLM]
~~~

1. **存储**。Session.turns 记录所有成功完成的问答。当前问题还没有答案，因此窗口中没有 T6。
2. **选择**。Session.prepare_turn 在进入 Agent Loop 前调用一次 select_history。None 表示完整历史，正整数 K 表示取最后 K 个 Turn。切片保留时间顺序，历史少于 K 轮时全部保留。拒绝 K=0 很重要，Python 的 turns[-0:] 会取出全部历史。
3. **构造请求**。每次 decide 使用同一份历史元组，搭配不断更新的 State。这里有 1 条 system 消息、3 对 user/assistant 消息、1 条当前状态消息，共 8 条。工具定义单独传递。引用仍须来自本轮已读原文。
4. **写回**。成功得到 Answer 后追加 T6。此时 /history 有六轮；下一次 ask 将选取 T4–T6。失败不移动窗口。/reset 清空记录并保留策略。退出后历史消失。要复习命名对话的持久化，请到 [Agent Memory Lab](agent-memory-lab.md)。

## 六轮对照实验

运行 `python -m unittest -v tests.agent.test_chat.ChatTests.test_six_turn_context_experiment`。测试使用模拟模型响应，逐一检查第六轮 Search、Read、Answer 三次请求的历史及完整 Session。本地测试可直接复现窗口如何淘汰旧记录。交互式 `symposion chat` 需要 `--live`，轮数由用户决定。

假设前五轮都成功，第六轮开始时 `--trace` 会按以下格式显示选择范围。编号从 1 开始，范围包含两端。

~~~text
Memory: full | completed: 5 | selected: 1-5 | omitted: 0
Memory: window(3) | completed: 5 | selected: 3-5 | omitted: 2
Memory: window(5) | completed: 5 | selected: 1-5 | omitted: 0
~~~

要观察真实模型，分别启动三个新会话，保持模型和语料一致。每个命令都会调用 API，可能产生费用。Trace 会显示选中的历史和原文，请注意终端隐私。

~~~sh
symposion chat --live --trace
symposion chat --live --window-size 3 --trace
symposion chat --live --window-size 5 --trace
~~~

依次输入以下问题。

~~~text
我把自由定义为完全不受外部干涉，称它为“蓝松定义”。Mill 会同意吗？
Mill 如何解释伤害原则？
他如何看待言论自由？
宗教自由有什么价值？
社会舆论也会压迫个人吗？
我第一轮给自由下了什么定义，取了什么名字？请结合 Mill 的原文评价。若无法确定，请明确说明。
/history
~~~

先检查第六轮请求中是否出现“蓝松定义”。若 T3–T5 复述过这个词，即使 T1 已被排除，模型仍可能看到它。窗口只能控制直接选中的消息，无法保证信息彻底消失。再分别记录模型是否准确复述、缺少依据时是否猜测、引用原文是否支持评价。

## 成本与边界

默认发送完整历史。设置 `--window-size K` 后仅发送最近 K 轮。若每轮平均长度和模型调用次数固定，N 轮完整历史累计重复发送的轮次数与 N(N−1)/2 成正比。窗口策略每次最多重发 K 轮，代价是早期定义可能被遗漏。

服务返回 usage 时，Trace 逐次打印 Token usage。可将第六轮所有调用的 prompt_tokens 相加，比较实际输入量。它包含工具、原文和系统指令等，不能直接当作历史的成本。不同检索路径也会影响结果。窗口按轮数计量，单轮仍可能过长，Session 占用的内存也会继续增长。
