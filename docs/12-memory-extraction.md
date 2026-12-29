# 01.4.4.2 · LLM Memory Extraction

> Phase 01 · Run this lesson in [Agent Memory Lab](agent-memory-lab.md). Module paths start at `src/agent_memory_lab/`.

[学习目录](README.md) · 提取器 (`memory/extraction.py`) · 示例 (`examples/extract_memory.py`) · 单元测试 (`tests/test_memory_extractor.py`)

## 先跑一个 Turn

在项目根目录激活虚拟环境后运行。前两条离线，第三条向配置的模型发送一次示例问答，可能产生费用。示例是虚构对话，example_p1 是占位引用，不会读取真实 Session 或写入 SQLite。

```bash
python examples/extract_memory.py
python examples/extract_memory.py --preview
python examples/extract_memory.py --live
```

示例的用户输入包含两种态度。「我认为自由意味着不受任意干涉」表达认可，「假如有人主张禁止一切批评」引入假设。默认模式回放两条手写候选记录，演示解析和来源校验。真实模型可以选择不同的条数。重点观察它是否把禁止批评误记为用户立场。

## 三个函数的边界

~~~mermaid
flowchart LR
    T[Turn] --> B[build_extraction_request]
    B --> C[client.complete]
    C --> P[parse_candidates]
    P --> MC[MemoryCandidate]
    MC --> V[validate_memory]
    T --> V
    ID[Caller turn ID] --> V
    V --> M[Memory]
~~~

1. **build_extraction_request**。asdict 展开 Turn 和 Answer。system 消息给出写入策略，user 消息只放本轮 JSON。模型看不到更早的历史，因此遇到「我收回刚才那句话」这类指代，不应猜测修正了哪条记忆。
2. **extract_memories**。复用 ModelClient，调用一次 complete，再交给解析器。工具列表中只有 record_memories。一次工具调用用 memories 数组表达零条或多条记录。工具名只是模型返回结构化参数的接口，没有任何写库副作用。对比 dialogue.py，后者每一步都要让 Policy 根据新 State 决定下一个动作。
3. **parse_candidates**。检查完整性、工具名和参数结构。空数组表示模型判断无内容可提取。缺少工具调用、截断、非法 JSON 或条目字段不匹配都会报错，整批拒绝，避免把失败误记成空结果。候选字段只接受字符串，模型不能提供 turn_id。

示例在提取器外逐条调用 validate_memory (`memory/structured.py`)，并使用示例编号 1。若候选格式正确但引文虚构，只拒绝该条并展示原因。Source checked 表示程序检查了字段、来源与标签约束。否定词被截掉仍可能通过，语义质量需要另行评估。

## 复习实验

运行 `python -m unittest -v tests.test_memory_extractor`。对照 test_empty_extraction_is_valid 和 test_parser_does_not_certify_quotes，解释空结果、格式错误、来源错误的区别。再查看 --preview 中的 tools 和 tool_choice。为何工具必须调用一次，却允许没有记忆？

[下一节](13-memory-persistence.md) 介绍如何在 Session.ask 中开启提取，以及如何处理写入失败。默认 chat 不会增加提取调用。
