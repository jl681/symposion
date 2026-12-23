# Configuration

[Symposion](../README.md) · [Documentation](README.md)

## Live debates

Run `symposion import-classics --download` from the repository root to import the Epictetus and Epicurus collections. See [corpus sources](31-philosopher-corpora.md) for details. Choose a provider below, then start the [workspace](user-guide.md) with `symposion serve --allow-live`. Live requests may incur charges. Keep credentials out of version control.

## Model configuration

Set DEEPSEEK_API_KEY in the project .env (copy .env.example if missing).
The shell's DeepSeek key is ignored. Default: deepseek-flash.
Use `--model deepseek-v4-pro` for Pro or `--provider openai` for OpenAI
with shell variables OPENAI_API_KEY and OPENAI_MODEL.

For [MiniMax China](https://platform.minimax.cn/docs/api-reference/text-openai-api),
set `MINIMAX_API_KEY` in the project `.env`. The default is `MiniMax-M4`.
Override it with `MINIMAX_MODEL` in the same file or use `--model` for one run.
The adapter prompts for one function call and validates the response locally.

```sh
symposion policy --provider minimax --preview
symposion run --provider minimax --live
```

Live retrieval prefers data/processed/mill when present.
See [model configuration](06-model-adapter.md).
