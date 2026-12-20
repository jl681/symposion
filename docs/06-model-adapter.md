# 01.3.5 · 模型适配与项目密钥

[学习目录](README.md) · [适配器](../src/symposion/models/client.py) · [隔离测试](../tests/test_model_client.py)

在仓库根目录的 .env 中填写 DEEPSEEK_API_KEY。文件不存在时从 .env.example 复制。每行一个 KEY=value，注释单独写一行。不读取 shell 里的 DeepSeek 密钥，不把密钥写入预览。默认模型为 deepseek-flash，命令行 --model 优先于文件中的 DEEPSEEK_MODEL。

~~~bash
symposion policy --preview
symposion run --live '我们有权压制错误的意见吗？'
symposion run --live --model deepseek-v4-pro '我们有权压制错误的意见吗？'
~~~

第一条仅预览。后两条各最多调用六次，问题和检索材料会发送至 DeepSeek，可能产生费用。若 data/processed/mill 存在，在线检索优先选用该目录，可通过 --directory 覆盖。离线演示仍用三个样本。显式选择 --provider openai 时，读取环境中的 OPENAI_API_KEY 和 OPENAI_MODEL。

## 沿一次调用理解分工

Policy 生成工具和上下文 → ModelClient.prepare 适配参数 → complete 选择地址并附加认证 → parse_action 检查单个工具调用 → Runtime 执行。预览与实际请求复用 prepare，密钥只在 complete 内进入请求头。

DeepSeek 使用[严格工具调用的 Beta 接口](https://api-docs.deepseek.com/guides/tool_calls/)，关闭 thinking，移除 parallel_tool_calls。仅有一个工具时显式指定其名称。检索模式遇到多个同类 search 或 read 时会提示并只执行第一个，收到结果后重新决策。混合调用、多个 answer 和截断响应仍会拒绝。--trace 可查看 finish_reason 和调用数量。OpenAI 保留原有参数。比较两个模型时，先固定语料版本、问题、预算和工具集合，再比较动作轨迹。

**自测**：如果项目密钥为空而 shell 已配置同名变量，会发生什么？在线调用在发送请求前停止。这样可以避免误用其他项目的额度。
