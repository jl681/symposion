"""Replay three outcomes of a comparison goal without a model or database."""

from symposion.agent.actions import Answer, AnswerFromMemory, Read, RecallMemory, Search
from symposion.agent.intent import TaskIntent, check_goal
from symposion.agent.runtime import run
from symposion.evaluation.memory_dataset import load_pilot
from symposion.knowledge.corpus import Corpus


def main():
    pilot = load_pilot()
    corpus = Corpus()
    question = "请比较我目前对限制言论的立场和 Mill 的立场，并引用他的原著。"
    intent = TaskIntent("compare", "hybrid", "older")
    print(question, intent)
    query = "opinion"
    key = corpus.search(query)[0].id
    memory = next(m for m in pilot.memories if m.turn_id == 8)
    research = [
        RecallMemory("speech", subject="user", temporal_intent="latest", evidence_scope="hybrid"),
        Search(query), Read(key), Answer("", "Fixture for citation checks only.", "", (key,)),
    ]
    for name, actions, hits in [
        ("Early exit", [AnswerFromMemory("I can only summarize the conversation.")], ()),
        ("Empty recall", research, ()),
        ("Both sources", research, (memory,)),
    ]:
        def decide(state):
            print(f"  Step {state.step}", check_goal(state))
            return actions[state.step - 1]

        print(name)
        final, answer = run(question, decide, corpus, max_steps=6, agentic=True,
                            task_intent=intent, recall=lambda _: hits)
        print("  Final", check_goal(final, answer))


if __name__ == "__main__":
    main()
