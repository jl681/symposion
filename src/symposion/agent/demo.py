"""Run the scripted promise example."""

from symposion.agent.actions import Answer, Read
from symposion.agent.state import State
from symposion.agent.runtime import run


QUESTION = "Is a sincere promise binding if keeping it would cause harm?"
MILL = {
    "Mill, Utilitarianism, ch. II (Gutenberg 11224)":
        "actions are right in proportion as they tend to promote happiness, "
        "wrong as they tend to produce the reverse of happiness."
}


def mill_demo(state: State) -> Read | Answer:
    """Scripted fixture for one question. No model inference."""
    if state.question != QUESTION:
        raise ValueError("This fixture only covers the promise question")
    if not state.observations:
        return Read(next(iter(MILL)))
    return Answer(
        clarification="Who would be harmed, and could the promise be renegotiated?",
        interpretation="Mill evaluates actions by their tendency to promote happiness.",
        application="Compare the harm of keeping the promise with the loss of "
                    "trust from breaking it. The premise alone leaves that balance open.",
        citations=(state.observations[0].passage_id,),
    )


def configure(parser):
    parser.description = __doc__


def main(args):
    state, answer = run(QUESTION, mill_demo, MILL)
    print(state.question)
    for item in state.observations:
        print(f"Read [{item.passage_id}]\n{item.text}")
    print(answer.clarification, answer.interpretation, answer.application, sep="\n")
