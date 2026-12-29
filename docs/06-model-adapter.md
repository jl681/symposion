# 01.3.5 · 模型适配与项目密钥

[学习目录](README.md) · [适配器](../src/symposion/models/client.py) · [隔离测试](../tests/models/test_model_client.py)

在仓库根目录的 `.env` 中填写 `DEEPSEEK_API_KEY`。文件不存在时从 `.env.example` 复制。每行一个 `KEY=value`，注释单独写一行。适配器不读取 shell 里的 DeepSeek 密钥，也不会把密钥写入请求跟踪。默认模型为 `deepseek-flash`，命令行 `--model` 优先于文件中的 `DEEPSEEK_MODEL`。

~~~bash
symposion policy --help
symposion run --live '我们有权压制错误的意见吗？'
symposion run --live --model deepseek-v4-pro '我们有权压制错误的意见吗？'
~~~

第一条仅显示参数。后两条各最多调用六次，问题和检索材料会发送至 DeepSeek，可能产生费用。若 data/processed/mill 存在，在线检索优先选用该目录，可通过 --directory 覆盖。`--provider minimax` 也从项目 `.env` 读取 `MINIMAX_API_KEY` 和可选的 `MINIMAX_MODEL`。`--provider openai` 从环境中读取 `OPENAI_API_KEY`，模型由 `--model` 或 `OPENAI_MODEL` 提供。详见[配置指南](configuration.md)。

## 沿一次调用理解分工

[build_request](../src/symposion/agent/turn_request.py) 组装工具和上下文 → ModelClient.prepare 适配参数 → complete 选择地址并附加认证 → [parse_action](../src/symposion/agent/policy.py) 解析工具调用 → Runtime 执行。请求跟踪与实际请求复用 prepare，密钥只在 complete 内进入请求头。

本项目对 DeepSeek 使用 [Beta 接口](https://api-docs.deepseek.com/guides/tool_calls/)，关闭 thinking，移除 `parallel_tool_calls`。只有一个工具且要求调用时，显式指定其名称。MiniMax 适配器移除 `parallel_tool_calls`、`tool_choice` 和函数的 `strict` 字段，用系统提示要求一次调用一个工具。OpenAI 保留原有工具参数。

普通 `run` 和 `chat` 收到多次同类 search 或 read 时只执行第一个，收到结果后重新决策。混合调用、多个 answer 和截断响应会被拒绝。辩论中的[批量执行规则](26-tool-registry.md)另有约束。`--trace` 可查看 `finish_reason` 和调用数量。比较模型时，先固定语料版本、问题、预算和工具集合，再比较动作轨迹。

**自测**：使用 DeepSeek 或 MiniMax 时，如果项目密钥为空而 shell 已配置同名变量，会发生什么？在线调用在发送请求前停止。这样可以避免误用其他项目的额度。
