# Symposion 学习笔记

在仓库根目录激活虚拟环境（`source .venv/bin/activate`），首次运行请执行 `python -m pip install -e .`。通过 `symposion --help` 查看命令。详见[安装说明](../README.md#quick-start)。

第一次阅读按顺序走。复习时可以先回答右栏问题，再打开章节核对。

| 章节 | 自测 |
| --- | --- |
| [00 · MAS 架构与实验设计](00-mas.md) | 为什么共享聊天记录可能破坏拓扑实验？ |
| [01.1 · 单个 Agent 如何执行](01-agent-loop.md) | 为什么读完一段著作还需要一次决策？ |
| [01.2 · 从脚本到 LLM Policy](02-llm-policy.md) | 哪些决定由模型做出，哪些由 Runtime 限制？ |
| [01.3.1–2 · 知识库与 BM25](03-knowledge-retrieval.md) | 排名更高的段落一定更适合引用吗？ |
| [专题 · BM25 与 retrieval.py](BM25.md) | 加入 infallible 后，为什么两个段落交换了排名？ |
| [01.3.3 · Agentic Retrieval](04-agentic-retrieval.md) | 搜到的段落为什么不能直接引用？ |
| [01.3.4 · 原著导入流水线](05-ingestion.md) | 如何发现重新导入导致的引用错位？ |
| [01.3.5 · 模型适配与项目密钥](06-model-adapter.md) | 切换模型时，哪些参数由适配器负责？ |
| [01.3.6 · Retrieval Evaluation](07-retrieval-evaluation.md) | 为什么池内 Recall 无法代表全库召回率？ |
| [01.4.1 · 多轮对话](08-multi-turn.md) | 哪些信息跨轮保留，哪些权限需要重新获得？ |
| [01.4.2 · 短期记忆与上下文管理](09-memory.md) | 为什么 /history 有六轮，模型却只能看到三轮历史？ |
| [01.4.3 · 持久化记忆](10-persistence.md) | 为什么恢复完整会话后仍可只发送最近三轮？ |

当前可以离线运行脚本，也可以配置模型调用。多 Agent 实验见[项目 README](../README.md)。
