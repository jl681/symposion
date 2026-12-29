"""Control the peer view and who selects the focal claim in a fixed-input run."""

import json
from dataclasses import asdict

from symposion.domain.argument import Argument
from symposion.mas.communication.messages import AssignmentMessage, ChairResult, supporting_claims

from ..shared.digest import json_digest
from ..shared.reports import write_json
from .fixed import key

POLICY = "shared-chair-scope-v1"
CHAIRED = ("centralized", "hybrid")


def _path(run, trial):
    return run / f"{trial['probe']}-{trial['iteration']}-assignment.json"


def _load(path, block):
    data = json.loads(path.read_text(encoding="utf-8"))
    fingerprint = data.pop("sha256")
    if (data["policy"] != POLICY or data["opening"] != block["opening_sha256"]
            or data.get("token_budget") != block.get("token_budget")
            or json_digest(data) != fingerprint):
        raise ValueError("Shared assignment changed or belongs to different openings")
    saved = data["chair"]
    tasks = saved["assignments"]
    if saved["error"]:
        if tasks:
            raise ValueError("A failed chair cannot deliver assignments")
        return saved
    if [task["recipient"] for task in tasks] != list(block["answers"]):
        raise ValueError("Expected one shared task per speaker in roster order")
    for task in tasks:
        peer = next(a for a in block["answers"] if a != task["recipient"])
        graph = Argument.from_dict(block["answers"][peer]["argument"])
        if (task["source_message"] != f"1-{peer}" or task["challenge"] != "scope"
                or task["source_node"] not in supporting_claims(graph)
                or task["excerpt"] != next(n.text for n in graph.nodes if n.id == task["source_node"])):
            raise ValueError("Invalid shared assignment")
    return saved


def _delivery(saved, block, topology):
    """One recorded expense, even when the second condition runs after a restart."""
    if topology == block["chair_owner"]:
        return saved
    metrics = dict(saved["metrics"], replayed=True)
    if "calls" in metrics:
        metrics["calls"] = []
    for field in ("request_errors", "llm_ms", "llm_calls", "input_tokens", "output_tokens",
                  "cache_hits", "cache_misses"):
        metrics[field] = 0
    return dict(saved, metrics=metrics)


def shared_plan(run, trial, block, question, client):
    """Persist the decision before either author responds, including failed assignments."""
    path = _path(run, trial)

    def select(openings):
        cached = path.exists()
        if not cached:
            from symposion.mas.topology.centralized import chair

            plan = chair(question, openings, client, scope_only=True)
            data = dict(policy=POLICY, opening=block["opening_sha256"], chair=plan.transcript())
            if "token_budget" in block:
                data["token_budget"] = block["token_budget"]
            write_json(path, dict(data, sha256=json_digest(data)))
        original = _load(path, block)
        if cached and "token_budget" in block:
            client.charge(original["metrics"])
        saved = _delivery(original, block, trial["topology"])
        by_id = {m.id: m for m in openings}
        tasks = []
        for task in saved["assignments"]:
            peer = by_id[task["source_message"]]
            message = AssignmentMessage.from_opening(peer, task["recipient"], task["source_node"], task["challenge"])
            if asdict(message.payload) != task:
                raise ValueError("Invalid shared assignment")
            tasks.append(message)
        return ChairResult(tuple(tasks), saved["reason"], saved["metrics"], saved["error"])

    return select


def opening_tokens(block):
    usage = block["source_usage"]
    counts = [m[k] for m in usage.values() for k in ("input_tokens", "output_tokens")]
    if usage.keys() != block["answers"].keys() or any(type(n) is not int or n < 0 for n in counts):
        raise ValueError("Expected known opening usage for each author")
    return sum(counts)


def prepare(config, blocks):
    if "token_budget" in config:
        limit = config["token_budget"]
        if type(limit) is not int or limit <= 0 or "communication_ablation" not in config:
            raise ValueError("Expected a positive token budget for a communication ablation")
        for pair, block in blocks.items():
            blocks[pair] = dict(block, token_budget=limit, opening_tokens=opening_tokens(block))
    if "communication_ablation" not in config:
        return
    if config["communication_ablation"] != POLICY or not blocks:
        raise ValueError("Communication ablation requires fixed openings")
    for trial in config["schedule"]:
        if trial["topology"] in CHAIRED:
            pair = key(trial)
            if "chair_owner" not in blocks[pair]:
                blocks[pair] = dict(blocks[pair], chair_owner=trial["topology"])


def _check_budget(block, rows, original_chair):
    """Recompute standalone use in call order, even for a replayed assignment."""
    used, limit = block["opening_tokens"], block["token_budget"]
    for row in rows[2:]:
        result = original_chair if "chair" in row else row["result"]
        metrics = result["metrics"]
        calls = metrics["calls"]
        if len(calls) != metrics["llm_calls"] or len(calls) > 1 + metrics.get("correction_count", 0):
            raise ValueError("Invalid budget call count")
        for field in ("input_tokens", "output_tokens", "cache_hits", "cache_misses"):
            values = [call[field] for call in calls]
            if any(v is not None and (type(v) is not int or v < 0) for v in values):
                raise ValueError("Invalid per-call usage")
            if (None if None in values else sum(values)) != metrics[field]:
                raise ValueError("Per-call usage differs from stage totals")
        for call in calls:
            if used is None or used >= limit or call["llm_calls"] != 1:
                raise ValueError("Unexpected call after budget stop")
            counts = call["input_tokens"], call["output_tokens"]
            used = None if None in counts else used + sum(counts)
        stop = metrics["budget_stop"]
        if used is None:
            expected = None if metrics["request_errors"] else "unknown_usage"
        elif not calls or stop == "exhausted":
            if used < limit:
                raise ValueError("Premature budget stop")
            expected = "exhausted"
        else:
            expected = "over_limit" if used > limit else None
        if stop != expected or (stop and result["error"] != f"BudgetStop: {stop}"):
            raise ValueError("Budget stop differs from recorded usage")


def check(run, config, trial, block, rows):
    policy = config.get("communication_ablation")
    if any(row.get("token_budget") != config.get("token_budget") for row in rows):
        raise ValueError("Incompatible token budget")
    if any(row.get("communication_ablation") != policy for row in rows):
        raise ValueError("Incompatible communication policy")
    if not policy:
        return
    topology = trial["topology"]
    targets = {}
    original = None
    if topology in CHAIRED:
        original = _load(_path(run, trial), block)
        saved = _delivery(original, block, topology)
        actual = rows[2]["chair"]
        if actual != saved:
            raise ValueError("Transcript differs from shared assignment")
        targets = {task["recipient"]: task["source_node"] for task in saved["assignments"]}
    if "token_budget" in config:
        _check_budget(block, rows, original)
    for row in rows:
        if row.get("round_id") != 2:
            continue
        result = row["result"]
        answer = result["answer"]
        if result["metrics"]["correction_count"] not in (0, 1):
            raise ValueError("Unexpected correction budget")
        if answer is None:
            continue
        graph = Argument.from_dict(answer["argument"])
        if len(graph.questions) != 1:
            raise ValueError("Expected one focused question")
        refs = list(answer["target_refs"])
        if topology == "independent":
            if refs:
                raise ValueError("Unexpected peer target in self-critique")
            continue
        agent = result["agent_id"]
        peer = next(a for a in config["agents"] if a != agent)
        eligible = supporting_claims(Argument.from_dict(block["answers"][peer]["argument"]))
        if len(refs) != 1 or refs[0] not in eligible or (targets and refs != [targets[agent]]):
            raise ValueError("Invalid controlled target")


def contrasts(pairs):
    """Pair each available score by question, repetition and author across two arms."""
    slots = {}
    for row in pairs:
        slots.setdefault((*key(row), row["agent_id"]), {})[row["topology"]] = row

    def compare(reference, blocks):
        counts = {}
        targets = []
        for block in blocks:
            left, right = block["hybrid"], block[reference]
            if left.get("peer_target") and right.get("peer_target"):
                targets.append(left["peer_target"] == right["peer_target"])
            for view in ("response", "interaction"):
                for metric, score in left[view].items():
                    if metric in right[view]:
                        counts.setdefault(metric, []).append(score - right[view][metric])
        scores = {metric: dict(n=len(values), mean_difference=sum(values) / len(values),
                               higher=sum(v > 0 for v in values), tied=values.count(0),
                               lower=sum(v < 0 for v in values))
                  for metric, values in counts.items()}
        return dict(planned=len(blocks), targets_compared=len(targets),
                    same_target=sum(targets), scores=scores)

    result = {}
    for name, reference in (("visibility", "centralized"), ("selection", "decentralized")):
        result[name] = dict(difference=f"hybrid - {reference}", **compare(reference, slots.values()),
                            by_probe={p: compare(reference, [s for k, s in slots.items() if k[0] == p])
                                      for p in sorted({k[0] for k in slots})})
    return result
