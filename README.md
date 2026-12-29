# Symposion

**Explore a philosophical question through a debate between AI philosophers.**

Follow an objection back to the claim it challenges. Read the passage behind that claim.
See whether the speaker defends it, revises it, or lets it go.

[Quick start](#quick-start) · [Workspace guide](docs/user-guide.md) · [Architecture](docs/architecture.md) · [Research](docs/evaluation.md)

![The Symposion workspace showing Epictetus and Epicurus debating happiness, with their exchange mapped in the inspector](docs/images/debate.png)

## Can a virtuous person be happy despite lifelong pain?

In the built-in **Virtue and happiness** example, Epictetus asks whether pain can
take away our ability to choose well. Epicurus presses a different question.
We might admire someone's courage and still want their pain to end. What does
that courage alone tell us about their happiness?

Open the example and follow the exchange into round two. Where would you
challenge either speaker's reasoning?

## Quick start

Try the examples and run a scripted debate locally **without an API key**.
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

- **Read an example** — Select **Virtue and happiness** in the sidebar to explore the discussion above.
- **Run a debate** — Choose **New debate**, give it a name, select **Hybrid** and start a **Scripted preview**. The preview uses a fixed question and bundled excerpts.
- **Ask your own question** — [Configure a model and import the texts](docs/configuration.md), then restart with `symposion serve --allow-live`. Live requests can incur provider charges.

Prefer the terminal? Start with `symposion debate --metrics` or see the [CLI reference](docs/cli-reference.md).

## Follow the argument

In the Hybrid preview, open **Arguments** and select a speaker in round two.
Click the **Inference** to see how a premise supports the thesis. Follow
**Chair focus** to find the claim that prompted the response.

![A scripted Hybrid debate showing a premise, inference and thesis alongside the chair's assignments to both speakers](docs/images/arguments.png)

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
- **Build on it** — [Architecture](docs/architecture.md) · [API and event streaming](docs/api.md) · [Execution walkthrough](docs/46-debate-execution-walkthrough.md)
- **Study the experiments** — [Research design](docs/mas-experiment.md) · [Evaluation and replay](docs/evaluation.md) · [Learning notes in Chinese](docs/README.md)
- **Study single-agent memory** — [Agent Memory Lab](docs/agent-memory-lab.md) continues the named Mill chats and semantic recall experiments. Debate memory and replay stay in Symposion.
- **Follow development** — [Roadmap](plan.md) · [Deferred work](TODO.md)
