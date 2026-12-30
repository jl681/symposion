# Configuration

[Symposion](../../README.md) · [Documentation](../README.md)

## Live debates

From the repository root, [install the workspace](../../README.md#quick-start) and import the books for the speakers you want. These commands download public texts. Skip an import if its destination is already populated.

| Speakers | First import | Default debate corpus |
| --- | --- | --- |
| Epictetus and Epicurus (default pair) | `symposion import-classics --download` | `data/processed/classics/<agent_id>/` |
| Mill | `symposion ingest --download` | `data/processed/mill/` |

See the [corpus guide](../../data/README.md) for the bundled samples and rebuild instructions. Keep the editions used by saved debates available for replay and resume.

Choose a provider below, then restart the [workspace](user-guide.md) with `symposion serve --allow-live`. Starting or continuing a debate requires a separate confirmation in the browser and can incur charges. For a saved session, `symposion serve` alone allows review.

## Model configuration

The [model client](../../src/symposion/models/client.py) reads the following settings. If a project `.env` is needed and missing, start from [`.env.example`](../../.env.example). Use one `KEY=value` per line and put comments on separate lines. Keep credentials out of version control. The adapter ignores shell keys for DeepSeek and MiniMax. An explicit `--model` or the workspace model field overrides the configured model for a new run.

| Provider | Credential source | Model selection |
| --- | --- | --- |
| DeepSeek (default) | Project `.env` · `DEEPSEEK_API_KEY` | `DEEPSEEK_MODEL` in the same file, otherwise `deepseek-flash` |
| [MiniMax China](https://platform.minimax.cn/docs/api-reference/text-openai-api) | Project `.env` · `MINIMAX_API_KEY` | `MINIMAX_MODEL` in the same file, otherwise `MiniMax-M4` |
| OpenAI | Shell environment · `OPENAI_API_KEY` | Supply a model explicitly or set `OPENAI_MODEL` in the shell |

The following single-speaker commands for [policy](../single-agent/agent-loop.md#exercises) and [retrieval](../single-agent/knowledge-retrieval.md#exercises) send paid requests. The first uses a fixed passage. The second searches Mill's corpus.

```sh
symposion policy --provider minimax --live
symposion run --provider minimax --live
```

For details on request preparation and tool calls, see the [model adapter](../single-agent/agent-loop.md#model-adapter).
