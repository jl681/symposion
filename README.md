# Symposion

**Explore a philosophical question through a debate between AI philosophers.**

Follow an objection back to the claim it challenges. Read the passage behind that claim.
See whether the speaker defends it, revises it, or lets it go.

[Quick start](#quick-start) · [Workspace guide](docs/user-guide.md) · [Architecture](docs/architecture.md) · [Research](docs/evaluation.md)

![The Symposion workspace showing Epictetus and Epicurus debating happiness, with their exchange mapped in the inspector](docs/images/debate.png)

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
[configure a model and import the texts](docs/configuration.md), then
restart with `symposion serve --allow-live`. Choose **New debate**, enter a
name and question, select **Hybrid** and confirm the provider charge.

Prefer the terminal? Use `symposion debate --live --session happiness --topology hybrid --metrics`
after setup. See the [CLI reference](docs/cli-reference.md) for replay and resume.

To try the passage search without a key, run `symposion search opinion`.
To compare recorded experiments, [export an HTML replay](docs/evaluation.md#debate-replay-ui).

## Follow the argument

In a saved Hybrid debate, open **Arguments** and select a speaker in round two.
Click the **Inference** to see how a premise supports the thesis. Follow
**Chair focus** to find the claim that prompted the response.

![An archived Hybrid debate showing a premise, inference and thesis alongside the chair's assignments to both speakers](docs/images/arguments.png)

| To explore | Open |
| --- | --- |
| Which passage supports this claim? | **Inspect** on a saved contribution to read its cited passages. |
| Who saw which argument? | **Inspector → Overview** to trace deliveries by round. |
| What did the speakers agree on? | [**Inspector → Memory → Shared**](docs/user-guide.md#shared-memory) to inspect agreements and their sources. |
| Did a speaker change their mind? | **Arguments** to [inspect recorded revisions](docs/user-guide.md#argument-graph-and-belief-evolution) in an opted-in decentralized session. |
| Where did the time and tokens go? | **Metrics** to compare rounds and find retries or failures. |

The speakers offer interpretations of historical texts. Symposion checks that
cited passages were read. You decide whether they support the argument.

## Change the conversation

Try the same question with different rules for what each speaker can see.

| Debate mode | What the speakers receive |
| --- | --- |
| **Independent** | Each answers the question without seeing the other's answer. |
| **Decentralized** | Speakers exchange arguments directly and respond to each other. |
| **Centralized** | A chair selects a claim and assigns a challenge to each speaker. |
| **Hybrid** | Speakers see the full opposing opening alongside the chair's assignment. |

Saved debates stay in a local SQLite database. You can close the browser and
return to the discussion, or [resume an interrupted session](docs/user-guide.md#browser-workspace)
from its last completed round.

## Explore further

- **Use Symposion** — [Workspace guide](docs/user-guide.md) · [CLI](docs/cli-reference.md) · [Model setup](docs/configuration.md)
- **Build on it** — [Repository map](docs/architecture.md#repository-map) · [API and event streaming](docs/api.md) · [Execution walkthrough](docs/46-debate-execution-walkthrough.md) · [Tests](tests/README.md)
- **Study the experiments** — [Research design](docs/mas-experiment.md) · [Evaluation and replay](docs/evaluation.md) · [Learning notes in Chinese](docs/README.md)
- **Study single-agent memory** — [Agent Memory Lab](docs/agent-memory-lab.md) continues the named Mill chats and semantic recall experiments. Debate memory and replay stay in Symposion.
- **Follow development** — [Roadmap](plan.md) · [Deferred work](TODO.md)
