"""Fresh inputs for a matched text versus integer-format comparison with a longer cap."""

import argparse
import asyncio
import json
import random
from pathlib import Path

from study import NAMES, request

from nexus_ai.engine import Engine
from nexus_ai.providers import Answer
from nexus_ai.schema import BackendError, Policy
from nexus_ai.verify import format_integer


def cases():
    rng = random.Random(30144)
    codes = iter(rng.sample(range(1000, 10000), 16 * 64))
    pairs = rng.sample([(i, j) for i in range(10, 100) for j in range(10, 20)], 64)
    for i, (a, b) in enumerate(pairs):
        records = {n: next(codes) for n in rng.sample(NAMES, 16)}
        city = list(records)[i % 16]
        ctx = [f"The station code for {name} is {code}." for name, code in records.items()]
        for task, prompt, answer in (
            ("lookup", f"What is the station code for {city}?", records[city]),
            ("math", f"What is {a} + {b}?", a + b),
        ):
            yield dict(
                id=f"format-{task}-{i}", task=task, context=ctx, prompt=prompt, expected=str(answer)
            )


async def measure():
    policy = Policy.load("benchmarks/results/policy.json")
    if any(r.backend != "forge" for r in policy.routes):
        raise ValueError("only local checkpoints allowed")
    engine = Engine(policy)
    rows = []
    try:
        for case in cases():
            pair = {"id": case["id"]}
            for mode in ("text", "integer"):
                chat = request(case, floor=0.5)
                chat.max_tokens = 24
                chat.nexus.output_format = mode
                if mode == "text":
                    chat.messages[-1].content += " Answer with the number only."
                try:
                    result = await engine.chat(chat)
                except BackendError as e:
                    if mode == "text" or str(e) not in (
                        "ambiguous numeric output",
                        "incomplete numeric output",
                    ):
                        raise
                    pair[mode] = None
                    continue
                reply = result["choices"][0]
                pair[mode] = reply["message"]["content"]
                if mode == "text":
                    pair["finish"] = reply["finish_reason"]
                    pair["route"] = result["model"]
                    pair["tokens"] = result["usage"]["total_tokens"]
                elif (
                    pair["route"] != result["model"]
                    or pair["tokens"] != result["usage"]["total_tokens"]
                ):
                    raise ValueError("route or generation size changed between runs")
            rows.append(pair)
    finally:
        await engine.client.aclose()
    return rows


def analyze(rows):
    by_id = {r["id"]: r for r in rows}
    if len(by_id) != len(rows) or set(by_id) != {c["id"] for c in cases()}:
        raise ValueError("missing or duplicate rows")
    summary = {}
    for task in ("math", "lookup"):
        group = [c for c in cases() if c["task"] == task]
        raw = correct = rejected = 0
        for c in group:
            row = by_id[c["id"]]
            try:
                computed = format_integer(Answer(row["text"], 0, 0, row["finish"])).text
            except BackendError:
                computed = None
            if row["integer"] != computed:
                raise ValueError("observed formatting diverged from replay")
            raw += row["text"].strip() == c["expected"]
            correct += computed == c["expected"]
            rejected += computed is None
        summary[task] = dict(
            cases=len(group),
            raw_exact=raw,
            formatted_exact=correct,
            rejected=rejected,
            wrong=len(group) - correct - rejected,
        )
    return summary


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--replay", type=Path)
    args = parser.parse_args()
    args.out.mkdir(exist_ok=True, parents=True)
    if args.replay:
        rows = json.loads(args.replay.read_text())
    else:
        rows = await measure()
        (args.out / "raw.json").write_text(json.dumps(rows, separators=(",", ":")) + "\n")
    report = json.dumps(analyze(rows), indent=2)
    (args.out / "summary.json").write_text(report + "\n")
    print(report)


if __name__ == "__main__":
    asyncio.run(main())
