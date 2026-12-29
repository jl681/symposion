"""Format completed answers for the terminal."""

from symposion.agent.actions import StructuredAnswer
from symposion.domain.profile import MILL_PROFILE


def display(answer, profile=MILL_PROFILE):
    if isinstance(answer, StructuredAnswer):
        print(f"\n{profile.name} > {answer.argument.render()}\n"
              f"Sources: {', '.join(answer.citations)}\n")
        return
    if not answer.citations:
        print(f"\nConversation > {answer.application}\n")
        return
    sections = (answer.interpretation, answer.application, answer.clarification)
    body = "\n\n".join(section for section in sections if section)
    print(f"\n{profile.name} > {body}\nSources: {', '.join(answer.citations)}\n")
