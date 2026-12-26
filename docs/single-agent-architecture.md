# Single-agent architecture

[Documentation](README.md) · [System architecture](architecture.md)

> How does my current view on restricting speech compare with Mill’s? Cite his work.

The word **my** sends us to the conversation. **Current** matters because the user changed their mind. **Cite** calls for a passage from Mill. This question, R07 in the routing evaluation, shows how one agent brings those sources together and keeps their origins clear.

## 1. System overview

Start at **User** and follow the top row. A **session** holds a conversation across requests. Each question starts a **turn**. The runtime builds the model’s context, offers the available tools and checks the actions the model proposes. The session saves the completed question and answer together.

![A question passes through the session to the runtime. The model selects actions. RecallMemory looks up earlier statements in SQLite, while Search and Read access Mill’s books.](diagrams/single-agent-overview.svg)

The lower branches answer different questions. **RecallMemory** returns attributed excerpts from this session. **Search** finds candidate passages in the books. **Read** opens a passage so the agent can cite it. **Answer** submits a cited response. **AnswerFromMemory** can finish a conversation-only turn without opening a book.

The example uses on-demand recall and a one-turn history window. The [memory lifecycle](#5-memory-lifecycle) shows what a named chat saves before a later question can retrieve it.

## 2. Knowledge corpus

| When | What happens | Result |
| --- | --- | --- |
| Import a book | The importer finds the chapters in the Gutenberg text, checks their order, removes front matter and footnotes, and splits on paragraph breaks. Paragraphs over 4,000 characters split near a sentence boundary or space. | One JSONL file per book, one passage per line. A manifest records the source, checksum and chapter counts. |
| Load the corpus | The loader maps each ID to its passage. It lowercases English words and numbers, counts each term per passage, counts how many passages contain each term and computes average passage length. | An in-memory lookup table and the statistics needed for BM25. The loader rebuilds them on startup. |
| Search | The model proposes English keywords. BM25 scores matching passages, giving rare terms more weight, limiting the benefit of repetition and accounting for passage length. | Up to five hits by default, each with an ID, title, chapter, snippet and score. |
| Read | The runtime looks up a previously discovered ID and adds the full passage to this turn. | The passage becomes eligible for citation. |

For example, `mill_on_liberty_ch2_p26` identifies paragraph 26 of chapter II of *On Liberty*. Its record also contains the author, text and source URL. Split paragraphs carry a part suffix such as `_s1`. These locations refer to the imported edition.

## 3. One turn, four model decisions

In [R07, trial 3](29-single-agent-review.md), the session had nine completed turns. The only visible turn, T9, concerned education. In T1 the user had opposed all restrictions on speech. In T8 they had revised that view to support restricting direct incitement to violence. Both statements lay outside the window.

![Four requests to the model produce six actions. The first two decisions each pair a search with another action. Two passages are read before the final answer.](diagrams/agent-execution.svg)

The first decision recovered **T8 followed by T1** and found passages about free expression. The second paired a new search with a read of a passage already found by the first search. The third opened a second passage. The fourth submitted the comparison with both citations.

The answer attributed the direct-incitement exception to the user. It presented that exception as a possible application of Mill’s reasoning, leaving open whether Mill would draw the boundary in exactly the same place.

**Why six actions in four calls?** The runtime can accept compatible read-only tools together. It executes them against the same starting state, then merges their results. A read that depends on a new search result has to wait for the next decision. The standard turn budget is six actions. A rejected retrieval or malformed answer can trigger a bounded retry.

This trial used prepared excerpts. Its four model calls cover answer generation only. A live chat with structured memory enabled also calls the extractor after saving the turn.

## 4. What the model sees

| Concept | Lifetime | In R07 |
| --- | --- | --- |
| Conversation history | Completed turns in the session | T1 through T9 remain available to the session. |
| History window | Selected when the turn starts | Only T9 goes into the initial request. A larger window would expose more turns without deleting any history. |
| State | One active turn | The question, step, search results, passages read, recall intent and retrieved excerpts accumulate as tools run. |
| Context | One model request | The runtime combines instructions, selected history, relevant state, remaining budget and available tools. After recall, it includes the text of T8 and T1. |

The runtime rebuilds context at each decision. It uses the tool registry to check prerequisites and remaining steps. For example, **Read** becomes available when a search returns an unread ID. Full history leaves no older turns for recall. With a window, the session can fetch older excerpts up front or let the model request them once during the turn.

## 5. Memory lifecycle

A named chat uses **one SQLite database**, `data/sessions/chat.sqlite3`. Its three tables record different things at different times. An unnamed chat keeps its conversation and excerpts in the running process.

![Write path from completed turn to turns, optional extraction and memories. A later recall filters older excerpts, uses the memory_embeddings cache, ranks quotes and returns text to the model.](diagrams/memory-lifecycle.svg)

### Write after answering

The session first appends the question, interpretation, application, clarification and citations to **turns**. If structured memory is enabled, a separate model call proposes excerpts. The runtime checks each quote against its source field, validates the labels and saves zero or more distinct excerpts in **memories**. If extraction fails, the completed turn survives.

For a conversation-only answer in agentic mode, the extractor sees just the new user message. This prevents an assistant repeating an old opinion from making it look like a fresh statement by the user.

| Excerpt field | Question it answers | Why it matters |
| --- | --- | --- |
| `turn_id` | When did this appear? | Links back to the saved turn and orders revisions. |
| `source_field` | Where did the words occur? | Locates the question, interpretation, application or clarification. A user position must come from the question. |
| `quote` | What was actually said? | Must match the source verbatim. Provides the text for recall and inspection. |
| `subject` | Whose view is being described? | A user can report Mill’s view without adopting it. |
| `kind` | What role does the excerpt play? | Distinguishes a claim, definition, argument, objection or open question. |
| `commitment` | How strongly is the position held? | Separates endorsement from tentative, hypothetical, reported or unclear statements. |

### Recall on a later turn

Semantic similarity alone can bring back a highly relevant view the user has since abandoned. In R07, both T1 and T8 discuss restrictions on speech. **Structured retrieval intent** lets the model ask for the user’s latest position while keeping book search available for the comparison.

1. **Select candidates.** Restrict excerpts to the same session and turns outside the window. Apply any subject, kind and literal term constraints. If none survive, return an empty result without loading the encoder.
2. **Encode the question and excerpts.** Multilingual E5 embeds the current question together with any distinct search rewrite. It reuses cached quote vectors from **memory_embeddings** and computes missing ones. The cache identifies the excerpt and encoder revision and checks the quote hash. The query vector lasts for this request.
3. **Rank and select.** Compare normalized vectors by cosine similarity and remove duplicate excerpts. For earliest or latest, reorder the best semantic matches by turn. For change over time, seek related excerpts from distinct turns and return them chronologically.
4. **Return evidence.** The next model request receives the selected quotes and labels. Dialogue-only recall before any book search restricts the next step to a conversation answer, even with no hits. Hybrid recall keeps the corpus tools available.

**Why keep both records and vectors?** The excerpt preserves wording, attribution and chronology. The vector lets a paraphrased question find that wording. Switching encoders can require new vectors while leaving the evidence intact.

The sample retrieval exercise uses `runs/retrieval-demo.sqlite3` when caching sample excerpts. Multi-agent debate checkpoints live in `data/sessions/debates.sqlite3`. Neither file is required for a named single-agent chat.

## 6. What the checks establish

| Check | Remaining limitation |
| --- | --- |
| BM25 finds matching terms and the runtime verifies that cited passages were read this turn. | A paraphrase may share no keywords. A valid citation alone cannot establish that Mill endorsed the user’s exact exception for incitement. |
| An excerpt matches the original words and passes the field rules. | The extractor can still mislabel the subject or commitment. Older claims remain in the record after a revision. |
| Cached vectors save repeated encoding work. | Recall still compares every eligible vector. Time ordering works within a semantic shortlist, so a missed revision can produce a stale answer. |

[BM25](BM25.md) · [Memory retrieval](memory-retrieval.md) · [Tool registry and execution policy](26-tool-registry.md)
