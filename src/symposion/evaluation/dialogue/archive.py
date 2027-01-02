"""Read verified debate records without trusting exported summaries or replaying a model."""

import json
import re
from dataclasses import asdict, dataclass

from symposion.mas.communication.messages import decode_message
from symposion.mas.deliberation.beliefs import initialize
from symposion.mas.deliberation.understanding import PeerReading
from symposion.mas.persistence.serialization import decode_revision

from ..shared.costs import totals
from ..shared.digest import json_digest
from .dataset import POLICIES
from .diagnostics import diagnose
from .matched import opening_digest, public_turn
from .transcript import audit_transcript


def read_record(path, signature):
    """Verify a saved unit against the run manifest before replay or offline analysis."""
    record = json.loads(path.read_text(encoding="utf-8"))
    if record["digest"] != json_digest([signature, path.stem, record["result"]]):
        raise ValueError(f"Changed trial record: {path.stem}")
    return record["result"]


def audit(rows, trial_id, policy=None):
    history = audit_transcript(rows)
    turns = []
    for row, attempt in zip(rows, history["attempts"], strict=True):
        if row["result"]["metrics"].get("replayed"):
            usage = attempt["usage"]
            if attempt["stage"] != "opening" or usage["llm_calls"] or usage["tokens"] != 0:
                raise ValueError("Invalid replayed opening")
            continue
        turns.append(diagnose(row, attempt, trial_id=trial_id, policy=policy))
    return history["execution"], turns


@dataclass
class MatchedRun:
    manifest: dict
    pairs: dict
    trials: dict
    turns: list
    digest: str

    def opening_source(self):
        if "opening_source" in self.manifest:
            raise ValueError("Expected an original run with generated opening pairs")
        return dict(baseline_digest=self.digest, pairs={
            key: opening_digest(rows) if rows else None for key, rows in self.pairs.items()
        })


def _check_settings(rows, manifest, policy):
    settings = manifest["settings"]
    if ([r["result"]["agent_id"] for r in rows[:2]] != [p["agent_id"] for p in manifest["profiles"]]
            or rows[0]["provider"] != settings["provider"] or not rows[0]["live"]
            or not all(rows[0].get(k) for k in ("explicit_targets", "belief_revision", "peer_understanding"))
            or rows[0].get("termination_policy") or bool(rows[0].get("act_responses")) != (policy == "C")):
        raise ValueError("Mismatched debate settings or response policy")
    for row in rows:
        metrics = row["result"]["metrics"]
        if metrics["model"] != settings["model"] or metrics.get("fixed_passage_ids"):
            raise ValueError("Unexpected speaker model or fixed retrieval")
        if policy == "A" and row["round_id"] > 1 and (
                metrics.get("target_selection", {}).get("llm_calls")
                or (row["message"] and row["message"]["target_message_id"] != row["inbox_ids"][-1])):
            raise ValueError("Previous-target policy selected an older message")


def _check_publications(rows):
    """Rebuild beliefs from the speaker's selected focus and validated public claims."""
    beliefs, messages = {}, {}
    for row in rows:
        result = row["result"]
        actor = result["agent_id"]
        if not row["message"]:
            if row["beliefs_after"] is not None:
                raise ValueError("Failed speaker changed beliefs")
            continue
        message = decode_message(row["message"])
        expected = public_turn(row["question"], message).answer
        if json_digest(asdict(expected)) != json_digest(result["answer"]):
            raise ValueError("Recorded answer differs from the publication")
        if row["round_id"] == 1:
            after = initialize(message)
        else:
            reading = PeerReading(**result["reading"])
            reading.check(actor, messages[reading.message_id], target_refs=message.target_refs)
            revision = decode_revision(result["revision"], reading)
            if json_digest(asdict(revision)) != json_digest(result["revision"]):
                raise ValueError("Revision differs from the selected focus")
            after = revision.apply(beliefs[actor], message)
            if message.passage_ids and "read" not in result["metrics"]["actions"]:
                raise ValueError("Cited response without a recorded read")
        # A staged reply can be valid even when its partner fails.
        if row["beliefs_after"] is not None:
            if [asdict(b) for b in after] != row["beliefs_after"]:
                raise ValueError("Unconfirmed belief change")
            beliefs[actor] = after
            messages[message.id] = message


def load_run(directory, *, allow_missing=False):
    """Verify the schedule, original attempts, opening identity and response-only usage."""
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    if (manifest["experiment"] != "dialogue_ablation_v1" or manifest["policies"] != POLICIES
            or not manifest["openings"]):
        raise ValueError("Expected a dialogue ablation run")
    signature = json_digest(manifest)
    records = directory / "records"
    frozen = manifest["opening_source"]["pairs"] if "opening_source" in manifest else None
    pairs, trials, turns, digests = {}, {}, [], {}

    def read(path):
        rows = read_record(path, signature)
        digests[path.stem] = json_digest(rows)
        return rows

    for block in manifest["openings"]:
        key = block["opening_id"]
        expected = {f"{key}-{p}" for p in POLICIES}
        if (not re.fullmatch(r"D[0-9]+-[0-9]+", key) or key in pairs
                or len(block["trials"]) != len(expected)
                or {t["id"] for t in block["trials"]} != expected):
            raise ValueError("Invalid or duplicate opening block")
        pairs[key] = None
        digest = None
        paths = [records / f"{key}.json", *sorted(records.glob(f"{key}-retry-*.json"))]
        if frozen is not None:
            if any(path.exists() for path in paths):
                raise ValueError("A frozen opening cannot be generated again")
            digest = frozen[key]
            paths = []
        for index, path in enumerate(paths):
            if digest or index > 2 or (index and path.stem != f"{key}-retry-{index}"):
                raise ValueError("Invalid opening retry sequence")
            pair = read(path)
            execution, opening = audit(pair, path.stem)
            if len(pair) != 2 or len(opening) != 2 or pair[0]["question"] != block["question"]:
                raise ValueError("Expected an original opening pair")
            _check_settings(pair, manifest, None)
            turns.extend(opening)
            if execution["status"] == "prefix":
                _check_publications(pair)
                digest = opening_digest(pair)
                pairs[key] = pair
            elif any(r.get("beliefs_after") is not None for r in pair):
                raise ValueError("Uncommitted opening changed beliefs")

        for trial in block["trials"]:
            name, policy = trial["id"], trial["policy"]
            if name != f"{key}-{policy}":
                raise ValueError("Trial policy differs from its ID")
            path = records / f"{name}.json"
            if not path.exists() and (digest is None or allow_missing):
                trials[name] = dict(status="blocked_opening" if digest is None else "missing")
                continue
            rows = read(path)
            if opening_digest(rows) != digest or rows[0]["question"] != block["question"]:
                raise ValueError("Mismatched opening or response policy")
            execution, responses = audit(rows, name, policy)
            _check_settings(rows, manifest, policy)
            if (len(responses) != len(rows) - 2 or len(rows) not in (4, 6)
                    or execution["status"] not in ("completed", "agent_failure")):
                raise ValueError("Expected a finished trial with two replayed openings")
            if execution["status"] == "agent_failure" and any(r["beliefs_after"] is not None for r in rows[-2:]):
                raise ValueError("Uncommitted round changed beliefs")
            _check_publications(rows)
            trials[name] = dict(status=execution["status"], usage=execution["total_usage"],
                                rounds={str(n): totals([r["result"]["metrics"] for r in rows if r["round_id"] == n])
                                        for n in range(2, rows[-1]["round_id"] + 1)})
            turns.extend(responses)
    return MatchedRun(manifest, pairs, trials, turns, json_digest([signature, digests]))
