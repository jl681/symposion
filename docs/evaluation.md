# Evaluation and replay

[Symposion](../README.md) · [Documentation](README.md)

## Topology experiments

Preview the [topology pilot](48-topology-evaluation.md) with
`symposion evaluate topology --repeat 2`. Add `--live --output runs/topology-pilot`
to run 24 debates and record transcripts, completion, repairs and model usage.
Build [offline evaluation samples](49-evaluation-dataset.md) with
`symposion evaluate topology-dataset --run runs/topology-pilot --output runs/topology-dataset`.
Inspect the [grading rubric](50-evaluation-rubric.md) offline with
`symposion evaluate topology-rubric --dataset runs/topology-dataset`.
Preview [blind grading](51-blind-judge.md) with
`symposion evaluate topology-judge --dataset runs/topology-dataset`.
Add `--live --output runs/topology-judge --limit 5` for a paid pilot with
`deepseek-v4-pro`. Add `--resume` and remove the limit to grade the remaining samples.
Compare [paired quality changes](52-quality-improvement.md) offline with
`symposion evaluate topology-quality --dataset runs/topology-dataset --judge runs/topology-judge --run runs/topology-pilot --output runs/topology-quality`.
Audit [debate costs](53-topology-costs.md) offline with
`symposion evaluate topology-costs --run runs/topology-pilot --output runs/topology-costs`.
Add `--dataset runs/topology-dataset --judge runs/topology-judge` to compare costs against
paired quality changes and report judge usage separately.

## Communication and budget controls

Freeze [shared openings and evidence](54-fixed-opening-evidence.md) offline with
`symposion evaluate topology-freeze --run runs/topology-pilot --output runs/topology-fixed`.
Preview with `symposion evaluate topology --fixed-inputs runs/topology-fixed`.
Add `--live --output runs/topology-replay` to generate new assignments and second turns.
Each author can cite only the passages in their own opening. The four deliveries share one opening grade per author and repetition.
Add `--communication-ablation` to that fixed-input command for the
[paired communication experiment](55-communication-ablation.md). It shares one chair
decision per opening pair and compares full peer context with an excerpt, then assigned
with self-selected claims. Use a separate output directory for each experiment.
Compare [equal token budgets](56-equal-budget.md) offline with
`symposion evaluate topology-budget --run runs/topology-ablation-01 --budgets 35000 40000 45000`.
Add `--token-budget 40000` to a new fixed-input communication ablation to stop after
each request that exceeds the allowance. The crossing request still incurs usage.
Run `topology-budget` on that directory without `--budgets` and supply its matching
`--dataset` and `--judge` directories for paired quality.

## Debate replay UI

Run `symposion ui` to generate the local viewer at `runs/symposion.html` from available
pilot, communication ablation and budget runs (the recorded 01 batches). Open the HTML
file in a browser. Select a debate, play its stages or use the arrow keys. The comparison
table links to the first failure or final response. Regenerate after recording new data.

For another completed experiment use `symposion ui --run runs/my-run --output runs/my-run.html`.
Include matching `--dataset` and `--judge` directories to show scores and reasons.
The offline file embeds the selected transcripts and grades. Keep it private.

## Retrieval evaluation

After building the full Mill corpus, run `symposion evaluate retrieval` for
pooled silver-label metrics. Run `symposion annotate` to generate an offline
review page. Open the HTML, review ten candidates per question and export
the TSV. Run `symposion evaluate retrieval --labels human --reviews ~/Downloads/qrels.tsv`
to score fully reviewed questions. See the [evaluation lesson](07-retrieval-evaluation.md).

## Memory answer evaluation

After the [memory retrieval pilot](18-memory-retrieval-evaluation.md), preview
the frozen comparison with `symposion evaluate memory-answers`. Use `--live`
to generate answers and optionally `--judge-model MODEL` to grade them.
See the [experiment and checkpoint guide](19-memory-answers.md).

## Routing

Preview the fixed routing cases with `symposion evaluate routing`. Add
`--live --repeat 3 --output runs/routing-baseline` to evaluate the agent against
the pilot history. See [routing metrics and limitations](23-routing-evaluation.md).
