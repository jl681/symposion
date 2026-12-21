"""Preview or run one extraction on a synthetic philosophical dialogue."""

import argparse
import json
from dataclasses import asdict

from symposion.agent.actions import Answer
from symposion.agent.dialogue import Turn
from symposion.agent.memory_extractor import build_extraction_request, extract_memories, parse_candidates
from symposion.agent.structured_memory import validate_memory
from symposion.models.client import ModelClient, add_model_options

TURN = Turn(
    "我认为自由意味着不受任意干涉。假如有人主张禁止一切批评，这和我的定义冲突吗？",
    Answer("谁来判断干涉是否任意？", "密尔认为，压制讨论预设了判断者不会犯错。",
           "如果批评者没有申辩机会，决策者就更难发现自己的错误。", ("example_p1",)),
)


def scripted_response():
    items = [
        dict(kind="definition", quote="我认为自由意味着不受任意干涉。", subject="user",
             commitment="endorsed", source_field="question"),
        dict(kind="open_question", quote=TURN.answer.clarification, subject="mill_agent",
             commitment="unknown", source_field="clarification"),
    ]
    function = {"name": "record_memories", "arguments": json.dumps({"memories": items})}
    return {"choices": [{"finish_reason": "tool_calls", "message": {
        "tool_calls": [{"type": "function", "function": function}],
    }}]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    add_model_options(parser)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--live", action="store_true", help="Call the model once")
    mode.add_argument("--preview", action="store_true", help="Print the request without sending")
    args = parser.parse_args()
    try:
        client = ModelClient.configure(args.provider, args.model, live=args.live)
        if args.preview:
            request = build_extraction_request(TURN, client.model)
            print(json.dumps(client.prepare(request), ensure_ascii=False, indent=2))
            return
        if args.live:
            candidates = extract_memories(TURN, client)
        else:
            candidates = parse_candidates(scripted_response())
    except (ValueError, OSError) as exc:
        parser.error(str(exc))

    source = f"{client.provider}/{client.model}" if args.live else "Scripted response"
    print(f"{source} | {len(candidates)} candidates")
    rejected = 0
    for candidate in candidates:
        print(json.dumps(asdict(candidate), ensure_ascii=False))
        try:
            memory = validate_memory(candidate, TURN, turn_id=1)
        except ValueError as exc:
            rejected += 1
            print(f"Rejected: {exc}")
        else:
            print(f"Source checked: {memory.speaker}")
    if rejected:
        raise SystemExit(f"Rejected {rejected} candidates")


if __name__ == "__main__":
    main()
