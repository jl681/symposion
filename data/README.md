# Mill corpus

Track the source catalog in `src/symposion/data/manifest.json` and the three teaching passages in
`src/symposion/data/mill/*.jsonl`. Each passage includes a Project Gutenberg source URL.
The offline demo and BM25 examples rely on this fixed sample.

## Rebuild the live corpus

From the repository root, run `symposion ingest --download` once. This caches
originals in `data/raw/mill/` and creates `data/processed/mill/` with passages,
chapter counts and source checksums. Both directories stay local. Keep the
generated manifest with experiment results to identify the source versions.

For an existing local download, use `symposion ingest --output data/processed/mill-v2`
to rebuild without replacing the current corpus. Select the new directory with
`--directory data/processed/mill-v2` when running live retrieval.

See [ingestion notes](../docs/05-ingestion.md) for source formats and checks.
