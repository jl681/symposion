# Theoretical Foundations of Argument Graphs

*How agents can share reasons, challenge an inference, and remember who said what*

> “I accept your evidence. I still don't see how you reached that conclusion.”

What should a reply like this point to? A link to the previous message identifies the speaker and the occasion. A link to a passage identifies the evidence. To locate the disagreement, the reader needs a way to point to **the step from the evidence to the conclusion**.

An **argument graph** represents claims and the relationships offered to justify or challenge them. It brings together two questions. Argumentation theory asks what makes a reason count in favor of a claim. Computational argumentation asks how to represent and analyze that relationship.

## What travels between agents?

Two AI agents discuss whether Mira leads a happy life. Ari consults a private notebook of philosophical arguments. Bea recalls earlier objections and concessions. The agents can examine the same argument even though they organize their memories differently.

| Record | What it represents | Example |
| --- | --- | --- |
| Private memory | What one agent has retained or inferred | Bea suspects that Ari treats happiness as an all-or-nothing condition. |
| Message | A communicative act by a speaker for an audience | Ari sends Bea a message called `m1`. |
| Argument graph | The reasons and conclusion made available for scrutiny | Inside `m1`, a premise and an assumption jointly support a conclusion. |
| Reply link | The specific object a later contribution addresses | Bea challenges the assumption in `m1`. |

The message carries the graph. Bea can remember her interpretation and later publish an objection. Readers can compare that objection with Ari's words without access to either agent's private notes.

The **Toulmin model** and **AIF** explain how to represent reasons and inferences. **IAT** and **IBIS** connect those structures to speakers and open questions. **GroundWork** illustrates how people and language models can edit arguments together.

## 1. Toulmin and the missing warrant

Consider a first draft of Ari's message, `m1`. The discussion is fictional.

> “Mira's life includes pain. So she does not lead a happy life.”

What makes even one episode of pain decisive? In the final version of `m1`, Ari makes his general rule explicit. He believes **a happy life must be entirely free of pain**. Now Bea can challenge that rule while accepting the observation about Mira.

In [*The Uses of Argument*, chapter III](https://www.cambridge.org/core/books/abs/uses-of-argument/layout-of-arguments/0CF09834F2802518330E754858CC0655), Stephen Toulmin distinguished the data offered for a claim from the warrant that licenses the move between them. His [six-part model](https://owl.purdue.edu/owl/general_writing/academic_writing/historical_perspectives_on_argumentation/toulmin_argument.html) helps us find where a disagreement starts.

| Component | Question it answers | In Ari's argument |
| --- | --- | --- |
| Grounds | What do we have to go on? | Mira's life includes pain. |
| Claim | What are we asked to accept? | Mira does not lead a happy life. |
| Warrant | Why would the grounds support the claim? | Any pain rules out a happy life. |
| Backing | What justifies using that warrant? | Ari has yet to defend his account of happiness. |
| Qualifier | How strong is the claim? | Ari states it categorically. |
| Rebuttal | What circumstances could defeat the inference? | Bea asks whether brief pain during an otherwise fulfilling life could be an exception. |

### When should a warrant become a node?

Suppose Bea wants to dispute the rule itself. The graph can make it an explicit assumption, `a1`, and record how it is applied in the inference, `i1`. The text of `i1` can then explain that Mira lacks a condition Ari considers necessary for happiness.

This is a modeling choice. The same sentence can function as a warrant in one reconstruction and as a premise requiring its own defense in another. Giving it an identifier lets the discussion shift from Mira's experience to Ari's theory of happiness.

**A useful test for hidden assumptions** is to imagine someone who accepts every observation but rejects the conclusion. What further principle would you have to persuade them to accept?

## 2. AIF and the identity of an inference

The **Argument Interchange Format (AIF)** gives different systems a common vocabulary for exchanging arguments. Information nodes (*I-nodes*) hold propositions. Scheme nodes (*S-nodes*) describe how propositions relate. A rule application (*RA-node*) is one kind of scheme node. Others represent conflict or preference. See Rahwan, Reed and Zablith, [*On Building Argumentation Schemes Using the Argument Interchange Format*, section 2.1](https://fouad.zablith.org/docs/cmna2007.pdf#page=1).

### One inference, two inputs

In this simplified graph, a *premise* is a reason offered in support of a conclusion. The *thesis* is the main conclusion. The arrows show how Ari uses the premises together.

```mermaid
flowchart LR
    P["p1 · Observation<br/>Mira's life includes pain."] --> I
    A["a1 · Assumption<br/>A happy life must be free of pain."] --> I
    I(["i1 · Inference<br/>A necessary condition is absent."]) --> T["t1 · Claim<br/>Mira does not lead a happy life."]
```

The observation `p1` says something about Mira. The assumption `a1` says something about happiness. **Ari needs both for this inference.** Two arrows straight to the claim would leave open whether each reason was supposed to suffice on its own. Two independent lines of reasoning would have two inference identifiers, even if they reached the same conclusion.

Here `p1`, `a1` and `t1` play the role of I-nodes. The inference `i1` plays the role of an RA-node. An implementation can store it as a record with a list of inputs, one conclusion and an explanation of the step.

Because these names are local to a message, **the target needs two identifiers**. A reader who disputes the observation can cite `m1/p1`. A reader who disputes the step from those premises to that conclusion can cite `m1/i1`. A later message can safely reuse the name `i1`.

### What counts as a node?

In [Dung's abstract argumentation framework, Definition 2](https://cse-robotics.engr.tamu.edu/dshell/cs631/papers/dung95acceptability.pdf#page=6), a whole argument can be a single node, and an arrow represents an attack. That level of abstraction is useful for asking which arguments can be accepted together. To ask whether Bea disputes Ari's observation, his general rule or his application of it, we need the internal structure shown above.

## 3. IAT and the meaning of a reply

Consider three utterances that bring the same proposition into the conversation.

| Speaker | Utterance | What the speaker is doing |
| --- | --- | --- |
| Ari | “A happy life must be free of pain.” | Asserting the requirement |
| Bea | “Must a happy life be free of pain?” | Asking whether it holds |
| Bea | “Ari says a happy life must be free of pain.” | Reporting Ari's position |

**Inference Anchoring Theory (IAT)** relates dialogue to argument structure. A *locution* is a particular utterance. Its *propositional content* is what it puts into discussion. Its *illocutionary force* captures what the speaker does with that content. IAT also connects relations between propositions, such as inference, conflict and rephrasing, to moves in the dialogue. See the Centre for Argument Technology's [*A Quick Start Guide to Inference Anchoring Theory*, sections 2.2 and 3](https://www.arg.tech/f/IAT_guidelines_and_tutorials-2023-10.pdf#page=4).

### A message that challenges an assumption

Bea replies to Ari. The following is one possible message format. The target belongs to Ari's earlier message. The new question belongs to Bea.

```json
{
  "id": "m2",
  "speaker": "Bea",
  "recipients": ["Ari"],
  "act": "challenge",
  "target": {"message": "m1", "element": "a1"},
  "question": {
    "id": "q1",
    "text": "Would one painful afternoon rule out a happy life?"
  }
}
```

The target gives us **what** Bea challenges. The act gives us **how** she engages with it. A record of Bea's commitments should leave her own answer open. Even a faithful quotation of Ari's claim in Bea's memory would give us no reason to conclude that she endorses it.

There is a second distinction. The link tells us that Bea's message addresses `m1/a1`. To say that one particular premise of hers refutes Ari's assumption, we would need to identify that premise and justify the stronger relation.

## 4. IBIS and the life of a question

Bea's question, `m2/q1`, introduces an issue that can outlive the message containing it. Ari may answer now, ask for clarification or revisit the question after someone proposes a counterexample.

The **Issue-Based Information System (IBIS)** organizes deliberation around issues, possible positions and arguments for or against those positions. Conklin and Begeman's [gIBIS paper, pp. 304-305](https://www.gerrystahl.net/teaching/winter12/Conklin_gIBIS.pdf#page=2) describes how those links let readers follow a discussion by subject.

### Two possible positions on Bea's question

```mermaid
flowchart BT
    P["Yes, one afternoon is enough."] -->|answers| Q["Would one painful afternoon rule out a happy life?"]
    N["No, a happy life can include pain."] -->|answers| Q
    A["Happiness requires complete freedom from pain."] -->|supports| P
    B["A life can remain fulfilling through a painful episode."] -->|supports| N
```

The map shows candidate positions. Nobody has yet established that a fulfilling life counts as a happy one. That gap could become the next issue. The map also leaves open who, if anyone, endorses the second position.

### When is a question settled?

Suppose Ari sends `m3` in reply to `m2/q1`.

> “No. One afternoon would not be enough. I withdraw my claim that happiness requires a life entirely free of pain.”

We can now record three distinct facts. Ari replied to Bea's question, he answered it in the negative, and he withdrew the requirement in `m1/a1`. The original message remains part of the history. A view of Ari's current commitments should show the withdrawal.

**The original question about Mira remains open.** Removing Ari's reason for ruling out happiness does not establish that Mira is happy. A discussion record that treated every answered question as a resolved debate would lose this distinction.

## 5. GroundWork and the limits of validation

[Vink and colleagues' *GroundWork*](https://arxiv.org/abs/2611.09840) turns a Toulmin-inspired model into a typed graph that people and large language models (LLMs) can edit together. The study examines how people reason about documents with an LLM. Whether the same representation improves an exchange between autonomous agents is a separate empirical question.

One design a researcher could test is to have an agent propose a graph, check the references and then ask a second agent to critique the reasoning. The distinction between structural and semantic checks matters even in a four-element graph.

### Change one assumption

Keep the observation, the conclusion and every identifier in Ari's original graph fixed. Change only the direction of the condition in `a1`.

| Version | Assumption | What follows from Mira's pain? |
| --- | --- | --- |
| A | Freedom from pain is **necessary** for happiness. | Mira lacks a required condition. The conclusion follows if we grant the assumption. |
| B | Freedom from pain is **sufficient** for happiness. | Mira lacks one sufficient condition. Her happiness remains undetermined. |

Both graphs can pass exactly the same checks for valid references, connected premises and absence of cycles. In B, the explanation recorded at `i1` still describes a necessary condition. A reader who understands the change should now challenge **the inference** even if they accept the revised assumption.

### What to evaluate

| Test | Evidence to look for |
| --- | --- |
| Structural validity | Every target resolves and each inference has the declared inputs and conclusion. |
| Faithful interpretation | The reader preserves the direction of the condition and attributes it to Ari. |
| Use in dialogue | The critique changes when the assumption changes and explains why. |
| Memory accuracy | After the withdrawal, the record distinguishes Ari's earlier position from his current one. |

Rules such as one thesis per message, acyclic support or one target per reply are design choices. They can simplify validation and can also exclude useful moves, including a question like Bea's that offers no thesis of its own.

The practical value of an argument graph is clearest when the reader can say **which step they accept, which step they dispute, and what would change their mind**.
