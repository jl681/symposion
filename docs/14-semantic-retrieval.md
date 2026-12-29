# 01.4.4.4.1 · Semantic Memory Retrieval

> Phase 01 · Run this lesson in [Agent Memory Lab](agent-memory-lab.md). Module paths start at `src/agent_memory_lab/`.

[学习目录](README.md) · `memory/retrieval.py` · `models/embeddings.py` · `examples/retrieve_memory.py` · `tests/test_semantic_retrieval.py`

## 默认模型与复现实验

使用 [multilingual-e5-small](https://huggingface.co/intfloat/multilingual-e5-small) 进行本地多语言检索。首次安装和下载权重需要网络，之后由 Sentence Transformers 在本机编码，不需要 DeepSeek 密钥。项目根目录运行以下命令。

```sh
.venv/bin/python -m pip install -e '.[semantic]'
.venv/bin/python examples/retrieve_memory.py --top-k 4
.venv/bin/python examples/retrieve_memory.py "政府可以干涉公民选择生活方式吗？" --top-k 4
```

四条合成记忆依次讨论幸福、个人选择、分配正义和道德动机。两道问题都希望找回第 2 条。记录它的排名，比较改写措辞的影响。下方历史实验不代表 E5 成绩。

## 代码如何工作

~~~mermaid
flowchart LR
    Q[Question] --> B[Encode batch]
    M[Memory.quote] --> B
    B --> U[Unit vectors]
    U --> C[Dot products]
    C --> K[Top K]
    K --> H[MemoryHit]
~~~

1. 调用者负责确定可见的记忆集合。使用 --session 时以只读模式打开已有 SQLite，通过 turns.session 过滤，只读取已提取的记录。空集合直接返回。检索器只编码 quote，未使用 subject、commitment 或时间加权。
2. 编码器一次接收问题和全部引文。第一个向量代表问题，其余按输入顺序对应每条 Memory。按 E5 模型卡要求，即使输入中文也对问题添加 `query: ` 前缀，对每条记忆添加 `passage: ` 前缀。长文本要留意 512 token 截断。
3. 对每个向量除以自身长度，再求问题和引文向量的点积，得到余弦相似度。例如 (3, 4) 与 (6, 8) 归一化后均为 (0.6, 0.8)，得分 1。与 (4, -3) 的得分是 0。测试覆盖零向量、维度不匹配和非有限数值。
4. 分数降序排列，同分保持输入顺序。MemoryHit 保留原 Memory 和分数，显示的 Turn ID 标识来源，多条记忆可能共享该 ID。没有相关性阈值，即使全部不相关也可能返回 K 条。语义相近的赞成与否定可能同时出现，不能从分数推断用户是否认可。

## 历史实验（已移除 Apple 编码器）

表中数字是预期记录的实际名次，1 最好。预期目标由示例作者指定。保留原始排名供比较，当前命令已改用 E5。

| 问题 | 预期 ID | apple-words | apple-sentence |
| --- | ---: | ---: | ---: |
| 我对个人自由和国家权力的边界有什么看法？ | 2 | 2 | 4 |
| 政府可以干涉公民选择生活方式吗？ | 2 | 1 | 3 |
| 什么决定一个行为的道德价值？ | 4 | 1 | 1 |
| 如何分配社会财富才公平？ | 3 | 1 | 2 |
| 人活着究竟为了什么？ | 1 | 2 | 3 |

这五题用于调试，样本小且用于选择示例默认值，不能估计其他对话的效果。用第二个问题对比第一个，观察改写查询如何改变排名。

## 检索自己的会话

```sh
.venv/bin/python examples/retrieve_memory.py --session freedom "我的自由观是什么？"
```

请使用已有的命名会话。只读查询不会补提取历史，也不会修改数据库。若之前未启用 --structured-memory，可能没有可供检索的记录。输出包含原始引文。

本节先做全量精确扫描。默认重算全部向量并排序，按需缓存见下方进阶实验。

延伸阅读：[Agent Memory Retrieval 调研](memory-retrieval.md)，对照 LangGraph、Mem0、Letta、OpenClaw 与 Generative Agents。

## 进阶实验 · SQLite 向量缓存

`memory/embedding_cache.py` · `memory/storage.py` · `tests/test_embedding_cache.py`

模型权重和记忆向量分开保存。前者用于把任意文本编码，后者只复用已经计算过的引文表示。默认检索示例仍只读。加 --cache 才按需填充 memory_embeddings。省略 --session 时使用四条示例和独立的 runs/retrieval-demo.sqlite3，无需提前创建聊天记录。首次运行通常新增四条向量，后续换问题时应命中四条。

```sh
.venv/bin/python examples/retrieve_memory.py --cache "我的自由观是什么？"
.venv/bin/python examples/retrieve_memory.py --cache "我如何看待幸福？"
```

指定 --session 时只读写已有会话库。若还没有 freedom 会话，先运行 `.venv/bin/agent-memory-lab chat --live --session freedom --structured-memory` 并完成一次包含明确观点的问答，用 /memory 确认已提取记录后再 /exit。此步骤会调用模型 API。

```sh
.venv/bin/python examples/retrieve_memory.py --session freedom --cache "我如何理解自由？"
.venv/bin/python examples/retrieve_memory.py --session freedom --cache "政府干涉的边界在哪里？"
```

- 首次运行若有 N 条未缓存的记忆，模型编码 1 个问题和 N 条引文。第二次若记录未变，应看到 Cache hits 为 N，New vectors 为 0。问题仍会重新编码。
- 一个 Turn 可以有多条 Memory，因此主键使用 memories.id 与编码器标识的组合。标识含模型名、权重版本和 passage 预处理版本。修改前缀等预处理时要更新版本号。额外比较引文摘要，文本变化会触发重算。旧模型的记录保留到源记忆被删除。
- 保存前归一化，以小端 float32 BLOB 写入。384 维向量占 1536 字节，另有键、摘要和索引开销。首次和复用时都用相同精度排序。查询向量不入库。
- 模型计算期间不持有 SQLite 写锁。写入时重新核对记录 ID、Turn、引文和会话归属。/reset 通过外键级联清理。批次写入失败不影响原始记忆。
- 此处仍逐条计算余弦相似度。缓存减少模型推理量，无法消除全量扫描。chat 可通过 [--recall](15-context-injection.md) 开启自动检索。

不需要下载 E5 即可运行 `.venv/bin/python -m unittest -v tests.test_embedding_cache`。模拟向量只能验证缓存逻辑，不能评价模型的语义质量。
