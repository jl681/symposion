"""Evaluate corpus retrieval, debate memory, termination and topologies."""

from . import add_commands

TARGETS = {
    "topology": ("evaluation.topology.pilot", "Compare four debate topologies at two structured turns per speaker."),
    "topology-freeze": ("evaluation.topology.fixed", "Freeze paired pilot openings and their cited passages for controlled second rounds."),
    "topology-dataset": ("evaluation.topology.dataset", "Build blinded contribution and interaction samples from a matched topology run."),
    "topology-rubric": ("evaluation.topology.rubric", "Preview the debate grading rubric and validate sample-specific grading schemas offline."),
    "topology-judge": ("evaluation.topology.judge", "Grade blinded debate samples with one isolated model request per view and sample."),
    "topology-quality": ("evaluation.topology.quality", "Compare each speaker's opening and second turn using recorded blind grades offline."),
    "topology-costs": ("evaluation.topology.costs", "Audit topology costs offline, separating failures, matched debates and blind grading."),
    "topology-budget": ("evaluation.topology.budget", "Compare complete fixed-input debates under equal standalone token limits."),
    "termination": ("evaluation.termination", "Replay progress checks on committed public rounds of a structured debate."),
    "target-selection": ("evaluation.target_selection", "Compare message selection with previous-round routing on fixed debate histories."),
    "dialogue-dataset": ("evaluation.dialogue.dataset", "Prepare matched debate slots and fixed dialogue scenarios offline."),
    "dialogue-metrics": ("evaluation.dialogue.report", "Measure public dialogue links and recorded execution costs offline."),
    "dialogue-ablation": ("evaluation.dialogue.ablation", "Compare matched debates and fixed decisions on the dialogue pilot."),
    "dialogue-reliability": ("evaluation.dialogue.reliability", "Audit structured answer failures, retries and publication offline."),
    "dialogue-drafts": ("evaluation.dialogue.drafts", "Compare claim formats on fixed speaker tasks with one correction at most."),
    "dialogue-graphs": ("evaluation.dialogue.graphs", "Compare strict and relaxed graphs on the same speaker decisions."),
    "dialogue-revisions": ("evaluation.dialogue.revisions", "Compare embedded and separate belief changes against saved strict replies."),
    "dialogue-traces": ("evaluation.dialogue.traces", "Reconstruct speaker decisions and prepare blind response samples offline."),
    "dialogue-understanding": ("evaluation.dialogue.understanding", "Grade peer readings against the exact messages seen by their readers."),
    "dialogue-beliefs": ("evaluation.dialogue.beliefs", "Audit belief updates and grade revision decisions separately from answer consistency."),
    "dialogue-acts": ("evaluation.dialogue.acts", "Assess dialogue act choices against the selected focus and earlier discussion before answering."),
    "memory-isolation": ("evaluation.memory.isolation", "Check debate memory isolation offline with marked inputs and real SQLite checkpoints."),
    "debate-memory-retrieval": ("evaluation.memory.retrieval", "Evaluate debate memory ranking and the evidence that reaches the answer request offline."),
    "debate-memory-ablation": ("evaluation.memory.ablation", "Compare full, window and recall answers on the same frozen debate prefixes."),
    "debate-memory-judge": ("evaluation.memory.judge", "Blindly score valid fixed-prefix debate answers against authorized history."),
    "debate-memory-costs": ("evaluation.memory.costs", "Compare answer costs and paired blind scores on frozen debate prefixes."),
    "retrieval": ("evaluation.retrieval.bm25", "Evaluate BM25 against the Mill pilot pool"),
}


def configure(parser):
    add_commands(parser, "target", TARGETS)
