# 01.4.5.1–2 · 隐式路由与工具选择

> Phase 01 · Run this lesson in [Agent Memory Lab](agent-memory-lab.md). Module paths start at `src/agent_memory_lab/`.

上一节的纯记忆实验由实验者提前指定回答方式。真实聊天中，用户可能上一句问自己的立场，下一句就问 Mill 的原著。现在通过同一个 Policy 选择工具，不额外调用一次意图分类器。

## 试验

在可以正常运行 E5 的终端里，用一个新的会话名依次输入下列问题。

```sh
agent-memory-lab chat --live --session routing-study --agentic \
  --structured-memory --memory window --window-size 1 --recall 2 --metrics
```

1. 我把自主定义为能反思并修改自己的目标。请复述我的定义。
2. 我认为教育的目标是独立判断。请复述这句话。
3. 我刚才说教育的目的是什么？
4. 我之前怎么定义自主？
5. 我的自主定义与 Mill 对个性发展的看法有什么区别？

观察每步可用工具和实际选择。第 3 题通常只需要近期历史，第 4 题可以调用 recall_memory，第 5 题可能同时需要记忆和原著。模型实际选择及提取结果可能不同。用 /memory 检查已有摘录，用 --trace 查看发送的上下文，注意其中含对话原文。

## 从动作看路由

| 请求 | 一条可能的路径 | 证据边界 |
|---|---|---|
| 最近说过什么 | answer_from_memory | 当前对话，不冒充 Mill 原著 |
| 以前说过什么 | recall_memory → answer_from_memory | 历史摘录，缺少依据时承认不知道 |
| Mill 怎么说 | search → read → answer | 只能引用本轮已读段落 |
| 我与 Mill 的分歧 | recall_memory → search → read → answer | 对话说明用户立场，原著支持 Mill 的观点 |

`agent/session.py` 负责取窗口和提供检索函数。只有开启 --recall K 且存在窗口外的历史时，才提供按需搜索。--structured-memory 负责写入，已有记忆可单独读取。省略 --agentic 继续使用原来的自动检索和原著回答策略。

`agent/runtime.py` 的 available_actions 根据已有证据、剩余步数和检索能力确定合法动作。`agent/turn_request.py` 把这些动作转换为工具描述。模型选出一个调用，`agent/policy.py` 解析参数，Runtime 再次检查权限和引用。这里没有显式 Task 枚举，模型通过动作选择表达它对任务的判断。

## 一轮中的状态变化

每轮最多 6 步。一次 recall_memory 消耗一步，模型可以改写查询。结果保存为 State.recalled，结构化请求保存为 State.recall_intent。空结果也会记录查询，后续请求收到空列表，不能反复召回。记忆不会增加 read_ids。开始搜索原著后，直接回答通道关闭。已读原著且只剩最后一步时，只开放 answer。

对话回答使用单独的 AnswerFromMemory 动作。落库时复用 Answer，将文本放进 application，clarification、interpretation 和 citations 留空。这样可以恢复旧会话，无需修改 SQLite 表。纯记忆回复显示为 Conversation。

## 还不能保证什么

Runtime 能拒绝未授权的动作和未读引用，但无法靠工具类型判断自然语言是否真实。若模型在第一步误选对话回答，仍可能遗漏原著证据。混合任务也可能漏掉必要的回忆。无结果和可捕获的检索异常都会给模型空摘录，异常另有终端警告。没有自动重试重复工具调用，也未实现 AskUser。旧评测命令继续使用原有策略，不能用之前的评分推断新策略的表现。

离线测试可运行 `.venv/bin/python -m unittest tests.test_agentic_routing`。

## 一次决策收到多个工具调用时

在 --agentic 下，[通用批量执行策略](26-tool-registry.md)根据注册信息决定是否合并多个独立工具。重复调用同一可批量检索工具时只执行第一项，随后根据新 State 重新决策。若混入最终回答或出现不兼容的不同工具，整批丢弃，最多每轮额外请求一次单独决策。重试计入模型调用次数，不消耗新的动作步数。再次冲突仍停止该轮。--metrics 的 recall_hits 按排名列出轮次、观点主体和来源字段，不包含引文。用 --trace 可以检查实际摘录。

## 记忆选择与来源

开启 --agentic 时，检索器把当前用户问题与模型改写的查询一起编码，减少上一话题对查询的影响。相同主体、立场、类型、来源字段和原文的摘录只占一个位置。自动召回和现有检索评测继续使用原始余弦排序。

从 [01.4.5.2.1 · Structured Retrieval Intent](22-structured-retrieval-intent.md) 开始，模型在 recall_memory 参数中指定主体、时间、类型和可选的字面约束。检索器执行约束，不再用中英文问法推断意图。

AnswerFromMemory 产生的助手回复仍保存在 Turn 中，但该轮提取和校验仅使用用户输入，避免把复述、检索缺失说明等再次当作独立记忆。因此这种回复中的助手新表述也不进入结构化记忆。带原著引用的回答仍可提取双方内容。上述改动不回写旧记录。
