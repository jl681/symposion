# Symposion

**Explore a philosophical question through a debate between AI philosophers.**

Follow an objection back to the claim it challenges. Read the passage behind that claim.
See whether the speaker defends it, revises it, or lets it go.

[Quick start](#quick-start) · [Documentation](docs/README.md) · [Workspace guide](docs/guides/user-guide.md) · [Architecture](docs/architecture/multi-agent.md) · [Research](docs/research/evaluation.md)

![An earlier workspace showing Epictetus and Epicurus debating happiness, with their exchange mapped in the inspector](docs/images/debate.png)

*The screenshot shows an earlier two-round example. New debates open with a question and two speakers and run for three rounds by default.*

## Can a virtuous person be happy despite lifelong pain?

Epictetus might ask whether pain can take away our ability to choose well.
Epicurus might ask how much room pain leaves for pleasure. Put the question
to both speakers and see which passages they use to support their answers.

## Quick start

You can review saved sessions locally without an API key. Creating a debate
or continuing an interrupted one sends requests to your model provider and
can incur charges.

From the repository root, use Python 3.10+, Node.js 22.12+ and npm.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[ui]'
npm --prefix frontend ci
npm --prefix frontend run build
symposion serve
```

Open [the workspace](http://127.0.0.1:8000/) in your browser.

The library starts empty on a fresh installation. To create the first debate,
[configure a model and import the texts](docs/guides/configuration.md), then
restart with `symposion serve --allow-live`. Choose **New debate**, enter a
question and check the two speakers. The workspace names the session after the
question. Use **Debate settings** to change the name, model or memory. Review the
paid API confirmation and choose **Start debate**.

New debates use **Decentralized** exchange with three rounds by default. Both speakers open
independently, then respond to each other twice. Each response includes
model calls to read the other argument, reconsider a position and choose a reply.
From round three, each speaker can revisit an earlier argument. Choosing between
multiple messages takes one additional model call per speaker, plus a retry if needed.

Prefer the terminal? Use `symposion debate --live --session happiness --metrics`
after setup. See the [CLI reference](docs/guides/cli-reference.md) for replay and resume.

To try the passage search without a key, run `symposion search opinion`.
To compare recorded experiments, [export an HTML replay](docs/research/evaluation.md#debate-replay-ui).

## Follow the argument

Open **Arguments** and select Epictetus in round two. Follow the target link
to the point he chose in Epicurus's opening. Read the inference and compare it
with his response. The [three-round walkthrough](docs/architecture/multi-agent.md)
traces one example through delivery, belief revision and memory.

| To explore | Open |
| --- | --- |
| Which passage supports this claim? | **Inspect** on a saved contribution to read its cited passages. |
| Who saw which argument? | **Inspector → Overview** to trace deliveries by round. |
| What did the speakers agree on? | [**Inspector → Memory → Shared**](docs/guides/user-guide.md#shared-memory) to inspect agreements and their sources. |
| Did a speaker change their mind? | **Arguments** to [inspect recorded revisions](docs/guides/user-guide.md#argument-graph-and-belief-evolution) in a session with belief revision enabled. |
| Where did the time and tokens go? | **Metrics** to compare rounds and find retries or failures. |

The speakers offer interpretations of historical texts. Symposion checks that
cited passages were read. You decide whether they support the argument.

Saved debates stay in a local SQLite database. You can close the browser and
return to the discussion, or [resume an interrupted session](docs/guides/user-guide.md#browser-workspace)
from its last completed round.

## Compare recorded experiments

The [topology evaluation](docs/research/evaluation.md) compares the same question under
four delivery rules. The three controls remain available to the evaluator and
to saved sessions. New debates always use direct peer exchange.

| Evaluation condition | What the speakers receive |
| --- | --- |
| **Independent** | Each answers the question without seeing the other's answer. |
| **Decentralized** | Speakers exchange arguments directly and respond to each other. |
| **Centralized** | A chair selects a claim and assigns a challenge to each speaker. |
| **Hybrid** | Speakers see the full opposing opening alongside the chair's assignment. |

In an [archived Hybrid debate](docs/multi-agent/topologies.md#recorded-example-from-hybrid-01),
**Chair focus** opens the claim assigned to the speaker.

![An archived Hybrid debate showing a premise, inference and thesis alongside the chair's assignments to both speakers](docs/images/arguments.png)

## Explore further

- **Use Symposion** — [Workspace guide](docs/guides/user-guide.md) · [CLI](docs/guides/cli-reference.md) · [Model setup](docs/guides/configuration.md)
- **Build on it** — [Execution walkthrough](docs/architecture/multi-agent.md) · [Repository map](docs/architecture/overview.md#repository-map) · [API and event streaming](docs/guides/api.md) · [Tests](tests/README.md)
- **Study the experiments** — [Research design](docs/research/experiment-design.md#research-questions) · [Evaluation and replay](docs/research/evaluation.md) · [Learning notes in Chinese](docs/README.md#symposion-学习笔记)
- **Study single-agent memory** — [Agent Memory Lab](docs/archive/agent-memory-lab.md) continues the named Mill chats and semantic recall experiments. Debate memory and replay stay in Symposion.
- **Follow development** — [Roadmap](plan.md) · [Deferred work](TODO.md)
