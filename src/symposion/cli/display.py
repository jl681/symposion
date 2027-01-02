"""Format completed answers for the terminal."""

from symposion.agent.actions import StructuredAnswer
from symposion.domain.profile import MILL_PROFILE


def display(answer, profile=MILL_PROFILE):
    if isinstance(answer, StructuredAnswer):
        if answer.argument.dialogue_only:
            graph = answer.argument
            if graph.thesis is None:
                print(f"\n{profile.name} > {graph.render()}\n")
                return
            print(f"\n{profile.name} > {graph.thesis.text}\n{graph.inferences[0].warrant}")
            for q in graph.questions:
                print(f"Question for {q.addressed_to} > {q.text}")
            print()
            return
        print(f"\n{profile.name} > {answer.argument.render()}\n"
              f"Sources: {', '.join(answer.citations)}\n")
        return
    if not answer.citations:
        print(f"\nConversation > {answer.application}\n")
        return
    sections = (answer.interpretation, answer.application, answer.clarification)
    body = "\n\n".join(section for section in sections if section)
    print(f"\n{profile.name} > {body}\nSources: {', '.join(answer.citations)}\n")
