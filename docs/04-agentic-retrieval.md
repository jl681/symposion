# 01.3.3 · 让 Policy 根据检索结果决定下一步

[学习目录](README.md) · [BM25](BM25.md) · [Runtime](../src/symposion/agent/runtime.py) · [Policy](../src/symposion/agent/dialogue.py) · [测试](../tests/test_agentic_retrieval.py)

在仓库根目录运行以下命令。默认策略写死了问题、决策顺序和回答。检索、阅读、工具列表生成和引用检查都使用实际代码。

```bash
symposion run
symposion run --trace
python3 -m unittest -v
```

问题是「确信某种意见错误，是否足以证明压制它是正当的？」试着在每一步预测下一次请求会提供哪些工具。P2、P3 指《论自由》第二章的两个段落。

| 步骤 | 可用工具 | 本次动作 | 状态变化 |
| --- | --- | --- | --- |
| 1 | search | 搜 opinion | 找到 P2、P3，均未读 |
| 2 | search, read | 读 P2 | 可引用 P2 |
| 3 | search, read, answer | 搜 infallible | 再次命中 P3，仍未读 |
| 4 | search, read, answer | 读 P3 | 可引用 P2 和 P3 |
| 5 | search, answer | 提交回答 | 验证两个引用后结束 |

第 3 步演示换词检索。第一次搜索已经发现 P3，因此直接读 P3 也合法，可以节省一次决策。要衡量额外搜索的价值，可以记录它新发现了多少段落，以及这些段落是否最终帮助回答。

## 1. State 保存了什么？

[state.py](../src/symposion/agent/state.py) 的 State 将 searches 和 observations 分开。前者保存查询和候选预览，包括没有命中的查询。后者保存实际读取的 ID 和正文。每次用 replace 创建新状态，避免修改旧快照。

```text
read_ids   = IDs of completed reads
unread_ids = union of all search result IDs − read_ids
step       = completed searches + completed reads + 1
```

为什么取所有搜索结果的并集？换一个关键词后，Agent 仍可回头阅读之前发现的段落。只有读过全文的段落才能引用。即使一条短预览恰好展示了全文，它也不会自动进入阅读记录。

## 2. Policy 看到哪些动作？

[build_request](../src/symposion/agent/turn_request.py) 把 State 序列化进请求，附上剩余决策次数。search 始终可用。存在未读候选时才加入 read，并将允许的 ID 写进 enum。有阅读记录后才加入 answer，引用数组的候选值只包含已读 ID。

```mermaid
flowchart LR
    S[State] --> P[Build context and tools]
    P --> D[Policy decision]
    D --> Q[Search]
    D --> R[Read]
    D --> A[Answer]
    Q --> B[BM25 candidates]
    R --> T[Full passage]
    B --> S
    T --> S
    A --> V[Validate all citations]
```

运行 --trace 时，比较第 2 步与第 3 步的 tools。阅读 P2 后，P2 从 read 的枚举中消失，同时出现在 answer 的引用枚举中。注意离线脚本只展示请求，真实模型模式才把请求发给 API。

## 3. 为什么 Runtime 还要验证？

模型、脚本或测试都能产生 Action。run 根据当前 State 再检查一次，即使绕过工具定义也不能读未发现的 ID，或引用只在预览中见过的段落。Answer.citations 保存多个 ID，旧示例的 answer.citation 属性返回第一个。手动构造 Answer 时应传 citations=(key,)，多条则传元组。

| 情况 | 当前处理 |
| --- | --- |
| 英文查询无匹配 | 保存空结果，允许换词继续搜索 |
| 查询没有英文分词器可识别的词 | 终止并报错。中文问题应由 Policy 提炼成英文关键词 |
| 大小写、顺序或重复次数不同但词集合相同 | 判为重复搜索并终止 |
| 重读、越权读取、空引用、重复引用或未读引用 | 终止并报错 |
| 六步用完仍未提交答案 | 报预算耗尽。最后提交也占一步 |

校验只能证明读过，不能证明原文支持结论。执行 `symposion read mill_on_liberty_ch2_p3`，检查它能否独立支持「即使意见是错的，压制它也有害」。P3 主要讨论判断者可能出错，另一个论点还需查看 P2 和更完整的上下文。

## 4. 切换真实模型

请先按[模型适配与项目密钥](06-model-adapter.md)配置服务商。默认使用 DeepSeek。

```bash
symposion run --live '确信某种观点是错的，就可以压制它吗？'
```

每一步会把问题、已有查询、预览和已读正文发给所选服务商，最多六次请求，可能产生费用。--trace 会把请求内容打印到终端。当前默认语料只有三个段落，所有搜索都没有命中时不会生成无依据的回答。运行轨迹与脚本可能不同。
