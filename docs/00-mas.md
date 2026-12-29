[学习目录](README.md) · [下一课：Agent Loop](01-agent-loop.md)

# 00 · 用哲学对话学习 MAS 设计

> 本节用三位作者和五种结构做思想实验。当前[新建辩论](multi-agent-architecture.md#2-who-sees-what)统一使用 Decentralized，默认由爱比克泰德和伊壁鸠鲁发言，也可以选择密尔。Single 对应[单个发言者的执行过程](single-agent-architecture.md)。[拓扑评测](48-topology-evaluation.md)仍对比四种双人结构。

假设康德、密尔和亚里士多德收到同一个问题。

> 如果履行一个真诚的承诺会造成伤害，这个承诺是否仍然具有道德约束力？

从对话体验看，我们想知道三位哲学家会追问什么、如何论证、在哪些前提上无法达成一致。从系统设计看，我们想知道**允许他们互相阅读发言，会怎样改变论证？** 这要求系统可以单独改变通信方式。

## 拆开四个设计决策

| 概念 | 它决定什么 | 承诺问题中的例子 |
| --- | --- | --- |
| Agent | 谁在判断，能参考哪些材料 | 密尔可以查阅《功利主义》 |
| Protocol | 哪个阶段执行什么任务 | 先独立立论，再质询，最后回应 |
| Topology | 谁能向谁传递信息 | 康德能否直接读取密尔的质询 |
| State | 哪些信息被保存，何时更新 | 本轮结束后，质询才进入下一轮收件箱 |

把质询从一轮增加到三轮，改的是 Protocol。让质询必须由主持人转交，改的是 Topology。如果同时做这两项改动，就很难判断哪一项改善了回答。

## 比较五种结构

以下是 Symposion 的实验设想。假设密尔提出「违约会造成多大的信任损失？」这是教学重构，并非原话。

| 结构 | 问题如何传播 | 值得观察的问题 |
| --- | --- | --- |
| Single | 只有密尔自行推演 | 一种视角能发现多少隐含前提？ |
| Independent | 其他人看不到，各自反思 | 额外的独立思考能带来多少改善？ |
| Centralized | 主持人读到问题，选择如何转交 | 转述是否丢掉了重要限定条件？ |
| Decentralized | 同行可直接阅读并回应 | 直接质询是否带来实质性修正？ |
| Hybrid | 同行直接阅读，主持人也能指定回应重点 | 主持人的引导是否值得额外成本？ |

这里把 Independent 设计为独立反思，省去投票。早期的[独立开场](32-independent-openings.md)只运行一轮。[同轮次对照](47-hybrid-debate.md)让每位作者再独立反思一轮。哲学讨论可以保留多个互相冲突的结论，票数也无法验证诠释是否忠于原文。

~~~mermaid
flowchart LR
    subgraph Centralized
        A[Mill] <--> H[Chair]
        H <--> B[Kant]
    end
    subgraph Decentralized
        C[Mill] <--> D[Kant]
    end
    subgraph Hybrid
        E[Mill] <--> F[Kant]
        E <--> G[Chair]
        F <--> G
    end
~~~

图中只画两位作者，便于看清主持人的作用。Decentralized 也可以只连接部分同行。若要比较无向环和全连接图，至少需要四位作者，因为三人环已经包含所有两两连接。

## 为什么画对了图，实验仍可能失败？

假设 Centralized 只允许密尔调用「发送给主持人」的工具，但下一次调用康德时，程序把完整聊天记录放入了 prompt。康德就能直接看到密尔的问题，即使主持人决定不转交。仅检查发送工具无法发现问题。

建议保留完整事件日志用于复盘，同时为每位作者单独构造输入。

~~~mermaid
flowchart LR
    L[Completed round events] --> P[Routing policy]
    P --> K[Kant inbox]
    P --> M[Mill inbox]
    P --> A[Aristotle inbox]
~~~

每轮从同一个已完成的快照读取。否则最后执行的作者可能看到本轮其他人的答案，执行顺序也会影响结果。测试时记录每次模型调用实际收到的消息 ID，并检查私信是否泄露。

## 如何判断讨论变好了？

第一版可以让所有人先提出澄清问题并独立立论，再质询具体前提，最后说明自己修改了什么或为何坚持原结论。输出保留共同前提、核心分歧、最强反驳和留给读者的问题。

复盘时分别检查三件事。

1. **文本依据**。引用的段落是否支持对作者的诠释？
2. **准确复述**。回应者是否正确理解了对方提出的前提？
3. **实质回应**。回应者是否解释了这个前提如何影响自己的结论？

固定题目、作者、模型和材料，先比较相同作者发言轮数下的表现，单列主持人成本。再固定总 token 预算重做一次，计入重复上下文。前者衡量额外协调的效果，后者衡量相同成本下的表现。两者可能得出不同排序。

## 延伸阅读

- [Towards a Science of Scaling Agent Systems](https://arxiv.org/abs/2512.08296) — 关注五种架构的实验控制。论文的任务结果不能直接决定哲学对话的最佳结构。
- [Improving Multi-Agent Debate with Sparse Communication Topology](https://arxiv.org/abs/2406.11776) — 思考哪些同行连接可以移除，以及如何衡量代价。
- [LangGraph Graph API](https://docs.langchain.com/oss/python/langgraph/graph-api) — 对照 State、Reducer 和 super-step，区分执行顺序与信息可见性。
