# 02.6.3.2 · Fixed Opening & Evidence

[成本分析](53-topology-costs.md) · [固定输入](../src/symposion/evaluation/topology/fixed.py) · [调度](../src/symposion/mas/runtime.py) · [测试](../tests/evaluation/topology/test_topology_fixed.py)

## 为什么要固定两项输入

旧实验中，四种拓扑分别检索原著、生成开场。T02 的 8 场有 6 场在开场失败，双方还没交流。即使都成功，开场论证、论证强弱和第二轮能看到的原文也可能不同。

现在比较的问题是，给定同一对开场和各自同一组原文，改变交流方式后，第二轮的论证质量和成本如何变化？自主检索的端到端表现仍由原基线衡量。

## 如何确定共同起点

1. 按题号和重复编号分组。只读取原排期内各 transcript 的前两行。选择按排期第一对双方均成功的开场，保留同场配对。后续轮次的成败和盲评分数均不参与选择。
2. 原样保留两份 StructuredAnswer，包括论证节点、推理和引用顺序。第二轮向每位作者提供自己开场引用过的全部原文，按首次引用顺序去重。历史记录没有完整的已读未引用段落，选用引文是可复现的限制，可能缩小反驳空间。
3. 记录所有开场失败，包括已经选出完整开场之后的失败。某组没有完整开场时保留空缺，涉及该组的运行在模型请求前停止。损坏的输入直接报错。
4. manifest.json 包含原排期来源文件名、两行开场的摘要、原开场用量、论证、原文、模型、角色、语料摘要和整份输入的 SHA-256。每次运行先校验所选组和本地语料。SHA-256 用于检测内容变化。

从 topology-01 得到以下 6 组。表中数字是各自原著的段落编号，来源列仅供审计，模型看不到该标签。

| 题目 | 重复 | 开场来源 | Epictetus | Epicurus |
|---|---:|---|---|---|
| T01 | 1 | Independent | 1, 5, 2, 19 | 4 |
| T01 | 2 | Hybrid | 1, 10 | 3, 4 |
| T02 | 1 | Hybrid | 1, 5, 9 | 5, 20 |
| T02 | 2 | Independent | 1, 5, 9 | 5 |
| T03 | 1 | Centralized | 1, 16 | 6, 7, 3 |
| T03 | 2 | Decentralized | 1, 5 | 7, 11, 6 |

## 一场固定输入实验

例如 T02 第一次的开场来自 Hybrid。运行 Independent 时，两个全新的 Session 分别恢复自己的 Turn，各自私下检验论证。运行 Centralized 时，调度器把这两份开场交给 Chair，作者只收到指派和摘录。Decentralized 收到完整同行开场，Hybrid 同时收到完整同行开场和指派。原实验里的收件箱、旧指派和第二轮答案均不重放。

四组中 Epictetus 都能使用《手册》第 1、5、9 节。Epicurus 都能使用《主要准则》第 5、20 条。AgentContext 只携带当前作者的段落 ID。运行时从该作者的 Corpus 读取原文，写入 State.observations。模型只可调用 answer，修正时继续使用同一证据。允许选择其中一部分引用。同行发言仍属于讨论材料。

## 复现

生成固定输入和预览均可离线完成。将 `--run` 指向[自主检索基线](48-topology-evaluation.md)，选择新输出目录。已有 `runs/topology-fixed-01` 时直接执行第二条。两步都要能读取原批次对应的语料，自定义路径用 `--directory` 指定。

```sh
symposion evaluate topology-freeze \
  --run runs/topology-01 \
  --output runs/topology-fixed-01

symposion evaluate topology --fixed-inputs runs/topology-fixed-01
```

真实运行会消耗 API 额度。可用 --probes T02 只选一题，--repeat 1 只取第一次。省略时使用清单中的全部题目和重复次数。续跑在同一命令末尾加 --resume，保留已记录的失败。

```sh
symposion evaluate topology \
  --fixed-inputs runs/topology-fixed-01 \
  --provider deepseek --model deepseek-flash \
  --live --output runs/topology-replay-01
```

省略 --fixed-inputs 可继续运行自主检索基线。两种模式使用不同输出目录。

## 如何解读结果

- **完成率**。开场来自历史成功样本，replayed_turns 单列，attempted_turns 和 answered 仅统计新发言。固定组的完成率以已有完整开场为条件。不能从中推断 T02 的开场检索已经改善。
- **成本**。复用开场的本轮调用与 token 用量为零。topology-costs 单列 source_openings_excluded，6 组选中开场的历史用量为 68 次调用、145,313 tokens。新请求中再次传递历史和原文的输入开销仍照常统计。
- **盲评**。同题同次同作者的开场在四组中共享一个样本 ID 和一次评分。所有第二轮均成功时，96 条发言记录对应 12 份开场、48 份回应和 48 份交互，共 108 个评分任务。保留每场的索引和配对关系。
- **验证范围**。本节使用上述 6 组真实开场和模拟模型输出，核对了 24 场中的 48 份作者请求与 12 份主持请求及续跑。这里的核对只覆盖执行流程。
- **剩余变量**。Centralized 和 Hybrid 仍分别请求 Chair，第二轮任务要求也存在差别。后续[通信消融](55-communication-ablation.md)统一了指派与回应要求，并对真实生成的回应做了盲评。
