"""Check a comparison goal before and after reading a source passage."""

from symposion.agent.actions import Answer, Read, Search
from symposion.agent.intent import TaskIntent, check_goal
from symposion.agent.runtime import run
from symposion.knowledge.corpus import Corpus


def main():
    corpus = Corpus()
    question = "Compare the last position with Mill's view on silencing an opinion."
    goal = TaskIntent("compare", "hybrid", "recent")
    key = corpus.search("opinion")[0].id
    print(question, goal)
    for has_history in (False, True):
        print("Recent turn available:", has_history)
        actions = iter([Search("opinion"), Read(key),
                        Answer("", "Fixture for citation checks only.", "", (key,))])

        def decide(state):
            print(f"  Step {state.step}", check_goal(state, has_history=has_history))
            return next(actions)

        final, answer = run(question, decide, corpus, agentic=True, task_intent=goal)
        print("  Final", check_goal(final, answer, has_history=has_history))


if __name__ == "__main__":
    main()
