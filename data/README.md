# Corpus data

## Mill corpus

Track the source catalog in `src/symposion/data/manifest.json` and the three teaching passages in
`src/symposion/data/mill/*.jsonl`. Each passage includes a Project Gutenberg source URL.
The `search` and `read` commands use this sample by default. Mill `run` and `chat` prefer `data/processed/mill/` and fall back to the sample. A live debate with Mill expects the processed corpus by default.

### Rebuild the live corpus

From the repository root, run `symposion ingest --download` once. This caches
originals in `data/raw/mill/` and creates `data/processed/mill/` with passages,
chapter counts and source checksums. Both directories stay local. Keep the
generated manifest with experiment results to identify the source versions.

For an existing local download, use `symposion ingest --output data/processed/mill-v2`
to rebuild without replacing the current corpus. Select the new directory with
`--directory data/processed/mill-v2` when running live retrieval.

See [ingestion notes](../docs/single-agent/knowledge-retrieval.md#ingestion) for source formats and checks.

## Classical texts

Bundled short excerpts live in `src/symposion/data/{epictetus,epicurus}/`.
Use `symposion import-classics --download` to cache the two MIT Internet Classics
Archive translations in `data/raw/classics/`. Each directory under
`data/processed/classics/` contains sections 1–20 and an edition manifest.
Use a fresh `--output` directory to rebuild. See the [source guide](../docs/multi-agent/agent-profile.md#philosopher-corpora).

## Select a corpus

For `search`, `read`, `run` and `chat`, `--directory` points to a single directory of JSONL passages. For `debate`, it points to a root with one folder per agent ID. Without an override, [the debate runner](../src/symposion/mas/runner.py) resolves each speaker's directory separately. A debate pairing Mill with Epicurus can use the defaults after both imports.
