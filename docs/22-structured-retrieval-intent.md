# 01.4.5.2.1 · Structured Retrieval Intent

“我最初和现在对于政府干预个人自由的观点分别是什么？”

这次测试的两个命中都来自 Turn 10。一条是用户的新主张，另一条是 Mill 的解释。即便它们都与“政府干预”高度相关，也凑不成用户自己的前后对照。

## 谁来理解意图

[build_request](../src/symposion/agent/turn_request.py) 将问题原文、可见历史和可用工具交给 LLM。模型选择 recall_memory 时，在同一次调用中填写检索参数。下面是一种期望输出，实际字段由模型决定。

```json
{
  "query": "个人自由 政府干预 伤害他人 公共利益",
  "subject": "user",
  "evidence_scope": "dialogue",
  "temporal_intent": "evolution",
  "kind": "any",
  "required_term": ""
}
```

| 字段 | 执行语义 |
| --- | --- |
| query | 与用户原问题合并后交给 E5。两者一致时只编码一份。 |
| evidence_scope | dialogue 只需对话证据，hybrid 还需查阅原著。 |
| subject | any 不限主体。user 只接受来自 question 的用户观点。mill、mill_agent、other、unknown 根据已存标签过滤。unknown 只匹配主体未知的记录。 |
| temporal_intent | relevant 按相关性，earliest 和 latest 调整时间顺序，evolution 寻找不同轮次的证据。 |
| kind | any 不限类型，也可以指定 claim、definition、argument、objection 或 open_question。标签可能有误，宽泛问题宜用 any。 |
| required_term | 非空时，原文必须包含该连续字符串，忽略大小写。空字符串关闭限制。 |

[解析器](../src/symposion/agent/policy.py) 校验参数并构造 [RecallMemory](../src/symposion/agent/actions.py)。工具 schema 要求六个字段。旧的仅含 query 的调用仍可解析，默认 dialogue，不限主体和类型，使用 relevant，无字面约束。

## 如何执行

1. [Session](../src/symposion/agent/session.py) 只提供当前会话中滑动窗口外的记忆。近期对话已经在上下文里。
2. [检索器](../src/symposion/memory/retrieval.py) 先按主体、类型和字面约束过滤。没有候选时直接返回空列表，跳过向量计算。
3. E5 编码文本，用余弦相似度排序。主体、立场、类型、来源字段和原文相同的摘录合并。earliest 和 latest 分别保留重复表述最早和最近的一次。
4. earliest 和 latest 在前 max(2, K) 条去重候选中按时间排序，再取 K 条。evolution 保留最相关的一条作为锚点，其余候选按与查询、与锚点的两项余弦相似度均值排序，每轮最多一条，最后按时间升序交给模型。K 为 1 时只能保留锚点。
5. [Runtime](../src/symposion/agent/runtime.py) 把请求和结果分别写入 State.recall_intent 和 State.recalled。下一步模型同时看到请求和证据。即使结果为空，本轮召回机会也已用掉。

这些规则只作用于按需召回。省略 --agentic 时，自动召回和原有检索评测仍使用普通余弦排序。结构化参数无需额外的 LLM 分类请求。

## 为什么召回后还要限制工具

“我之前对于遗产税率有什么具体主张？”曾在零命中后转去查 Mill 的原著。即使原著提供了税率，也无法证明用户曾经主张过这个数字。

模型在召回时声明整道问题需要的证据范围。若尚未开始查原著，dialogue 在召回后只允许 answer_from_memory，无论是否命中。hybrid 仍可查原著，例如“将我之前的税收主张与 Mill 比较”。即使找不到用户观点，也可以说明缺口并引用原著。若已经开始查原著，既有引用要求继续生效。这个约束依赖模型选对范围，不覆盖第一步直接走 search 的情况。

## 复现实验

```sh
symposion chat --live --session routing-test-01 --memory window --window-size 1 \
  --structured-memory --recall 2 --agentic --metrics
```

先用 /memory 确认历史摘录，再问开头的问题。查看 Step 中的参数和 recall_hits 中的轮次、主体、来源。若旧观点和新观点分别在 Turn 1 和 Turn 10，且都在窗口外，理想结果是两条 user/question，依次来自 1 和 10。要检查具体原文可加 --trace，注意日志含对话内容。

再问“我之前对于遗产税率有什么具体主张？”若模型给出 required_term 为“遗产税”，没有这个词的摘录会被排除。“对继承财产征税”也会被排除，因此空结果只能说明本次未找到证据。若模型留空，语义排名仍可能带回无关摘录。

## 如何定位失败

- Step 的主体或时间错误，先检查工具描述和模型决策。
- 参数正确却缺少证据，检查原始摘录、标签、窗口范围和字面约束，再检查排序。语义候选中的最早记录可能晚于历史上的首次表态。锚点偏题也会影响后续选择。
- 已命中两轮，仍需核对原文、承诺程度和时间。不同轮次可能只是重复表态，假设性讨论也不等于认可。当前没有自动判定观点取代关系。

[离线测试](../tests/test_dialogue_retrieval.py) 使用固定向量验证选择规则，无法衡量真实模型生成参数的准确率。
