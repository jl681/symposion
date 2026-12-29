# 02.4 · Centralized Debate

在去中心化讨论中，双方自己从对方整张图选择争点。中心化实验把选题权交给 Chair。可以观察同一个问题在两种安排下引出了哪些不同的反例和限定。

```mermaid
flowchart LR
    A[Epictetus opening] --> C[Chair]
    B[Epicurus opening] --> C
    C --> D[Validate both assignments]
    D --> E[Epictetus response]
    D --> F[Epicurus response]
```

设计动机、两种投递路径和真实试跑分析见[从去中心化到中心化](41-from-decentralized-to-centralized.md)。

## 谁决定什么

[centralized.py](../src/symposion/mas/topology/centralized.py) 复用两个独立 Session。第一轮各自检索和构图。两人成功后，Chair 用同一模型的独立请求读取原问题和两张公开图，调用 assign_challenges。每个字段以接收者命名，可选节点来自另一位作者。主持人可以选择主张、前提或假设，质疑方式有 scope、assumption、counterexample、evidence。

例如给 Epictetus 分配 Epicurus 的 t1 和 counterexample。Orchestrator 用 1-epicurus/t1 取出节点原句，并从模板取得反例问题。它把任务、来源和原问题交给 Epictetus。接收者继续用自己的历史和语料形成结构化回答。主持人理由仅供操作者复核。单个节点可能遗漏其他节点里的限定，原句也可能包含外部引用，因此需要检查转发保真度。

## 验证

新建辩论统一使用 Decentralized。要检查 Centralized 的主持分配与转发，可运行以下离线测试，不消耗 API 额度。

```bash
python3 -m unittest -v tests.mas.topology.test_centralized
```

查看[历史记录](46-debate-execution-walkthrough.md)或[拓扑评测](48-topology-evaluation.md)中的 Centralized 结果。两轮成功时共五行，按 opening、opening、assignment、response、response 排列。对照 chair.assignments 里的 recipient、source_message 和 source_node 找回原文，再检查第二轮是否回应了指定争点。主持成本只计一次，位于 chair.metrics。

主持选择和两份任务一起校验，任一非法就停止转发。第二轮完成后结束。本例采用两人两轮。比较成本或回答质量时，可继续读[同轮次对照](47-hybrid-debate.md)和[同预算评测](56-equal-budget.md)。
