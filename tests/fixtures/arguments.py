from dataclasses import asdict

from symposion.domain.argument import Argument, ArgumentNode, Inference


def valid_argument(citations=("mill_p1",)):
    return Argument(
        nodes=(
            ArgumentNode("t1", "thesis", "interpretation", "Suppression is unjustified."),
            ArgumentNode("p1", "premise", "textual", "Mill warns that opinion may be true.", citations),
            ArgumentNode("a1", "assumption", "interpretation", "People can always err."),
            ArgumentNode("q1", "question", "interpretation", "Who decides whether an opinion is false?"),
        ),
        inferences=(
            Inference("i1", ("p1", "a1"), "t1", "Fallibility blocks justified suppression."),
        ),
    )


def graph(question=True):
    nodes = [
        dict(id="t1", role="thesis", basis="interpretation", text="Choice matters.", citations=[]),
        dict(id="p1", role="premise", basis="textual", text="One can choose.", citations=["source_1"]),
    ]
    if question:
        nodes.append(dict(id="q1", role="question", basis="application",
                          text="What would limit choice?", citations=[]))
    return asdict(Argument.from_submission(dict(
        nodes=nodes, inferences=[dict(premises=["p1"], conclusion="t1", warrant="Choice allows action.")])))


def entry(*refs, score=1):
    return dict(score=score, reason="The inference is only partially supported.", evidence_refs=list(refs))
