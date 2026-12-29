# Proposed multi-agent experiment

[Project overview](../README.md) · [Current debate architecture](multi-agent-architecture.md) · [Implemented experiments](evaluation.md#topology-experiments)

**Original proposal.** The design below predates the working debate runtime.
The [topology pilot](48-topology-evaluation.md) compares two authors over two
rounds. In Centralized and Hybrid, the Chair assigns challenges after the
openings. The [blind judge](51-blind-judge.md) grades saved responses separately.
The three-author fixture, final Chair review, reader branching and LangGraph port
below are proposed exercises. New debate turns require a model.

## First experiment

Can a perfectly virtuous person be happy despite lifelong suffering?
Give Epictetus and Epicurus the same question and separate, curated passage packs.
Leave the answer open in both profiles. Reserve the promise-and-harm question for a later comparison of Kant, Mill and Aristotle. Treat each contribution as a reconstruction. A reader should be able to inspect the passage and challenge the interpretation.

The first product is a transcript with a map of contested premises and one follow-up question the reader can answer. Preserve minority arguments. A vote cannot establish textual fidelity.

## Separate four decisions

- **Perspective** determines which texts and interpretive instructions an agent receives. Store edition, translator, stable section, passage ID and text. Begin with hand-selected passages to keep retrieval fixed.
- **Protocol** determines what happens next. Each agent independently asks a clarifying question and offers a provisional argument. After exchange, each responds to a specific objection and records what changed or why it stands. Let the reader answer a question and branch from that round later.
- **Topology** determines who can send to whom. Compute a private inbox from an immutable snapshot at each round boundary. Keep the full event log outside model context. A shared transcript would bypass routing.
- **Presentation** renders the same event types for every condition. Start with a deterministic transcript. If adding a summarizer, give it read-only access after the last round and evaluate its omissions separately.

## Communication policies

| Policy        | Exchange after independent openings                                                                                                             | Learning objective                                      |
| ------------- | ----------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------- |
| Independent   | No exchange. Each author self-critiques.                                                                                                        | Estimate the effect of extra reflection.                |
| Centralized   | A chair reads openings, assigns each author a targeted challenge, then reviews replies. Authors see only their own work and assigned challenge. | Measure mediation and omissions.                        |
| Decentralized | Each author receives both peers' openings and selects a premise to challenge.                                                                   | Observe direct critique and convergence.                |
| Hybrid        | Authors receive both peer openings and the chair's targeted challenge.                                                                          | Test whether guidance adds value under direct exchange. |

These are adaptations. Independent omits voting. The chair is a separate role with no philosophical vote. For a clean comparison, use a common challenge phase followed by a reply phase. Route peer challenges directly in decentralized and hybrid runs. In centralized runs the chair relays challenges with original IDs. In independent runs keep both phases private. Bound every phase by a turn limit.

## First implementation exercise

Use Python and a scripted model adapter. Implement one pure function first.

```python
def inbox(recipient, completed_events, topology, round_id):
    """Return only earlier events this recipient is allowed to read."""
```

Represent each event with id, round, sender, recipients, kind, body, target_id and passage_ids. Distinguish textual claims, interpretations and modern applications. Require a passage for textual claims and a visible target for objections. For relays, keep the original ID as audit metadata and address replies to the visible relay. Validate passage membership in code and review entailment by hand.

1. Write fixtures with three authors and one chair. Assert that a private objection never reaches an unauthorized peer, same-round writes are invisible, and changing execution order preserves sorted inboxes.
2. Run the same fixture through all four policies. Save JSONL events and actual input IDs per call. Check that chair messages cannot leak through shared chat history or model sessions.
3. Replace scripted turns with one model and fixed passage packs. Log model version, prompt version, token usage, latency and retries. Keep failed turns visible.
4. Port the same protocol to LangGraph. Map phases to super-steps, fan out author calls and merge events by ID. Compare inboxes against the fixtures before adding persistence or retrieval.

## Evaluation

Start with three questions covering interpretation, a moral dilemma and a modern application. Repeat each condition and blind the reviewer to policy names. Score each response from 0 to 2 for passage support, faithful reconstruction of the opposing premise and substantive engagement. Use 0 for missing or contradicted, 1 for partial and 2 for clear and specific. Record unsupported attributions and unresolved disagreements separately.

Compare at equal author turns first and report extra chair cost. Then repeat under a fixed total token budget including chair calls and repeated context. These comparisons answer different questions. For a routing-only ablation, freeze openings and chair prompts and vary peer visibility. A small pilot can reveal failure modes but cannot establish a universal ranking.

## Reading path

- [Towards a Science of Scaling Agent Systems](https://arxiv.org/abs/2512.08296) motivates controlled comparisons. Its benchmarks do not establish which policy works best for philosophy.
- [Improving Multi-Agent Debate with Sparse Communication Topology](https://arxiv.org/abs/2406.11776) motivates testing fewer peer links. With three authors an undirected ring already connects every pair. Use at least four for that comparison.
- [LangGraph Graph API](https://docs.langchain.com/oss/python/langgraph/graph-api) covers state, reducers and parallel execution. Graph execution edges alone do not enforce inbox privacy.
- [OpenAI Agents SDK](https://github.com/openai/openai-agents-python) provides a second implementation reference for delegation, handoffs and tracing. Compare who owns the next turn before choosing a delegation mechanism.
