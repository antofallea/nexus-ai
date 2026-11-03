"""Paired inference study. All examples are generated locally, with no external API calls."""

import argparse
import asyncio
import json
import random
import re
from collections import Counter
from pathlib import Path
from statistics import median

from nexus_ai.calibrate import Trial, fit
from nexus_ai.engine import Engine
from nexus_ai.optimizer import classify
from nexus_ai.schema import Chat, Policy, Rejected

NAMES = "Avalon Berlin Cairo Dijon Essex Florence Glasgow Hanoi Istanbul Jaipur Kyoto Lisbon Madrid Naples Oslo Paris Quito Rome Seoul Tokyo Utrecht Venice Warsaw Xian York Zurich".split()


def cases():
    rng = random.Random(741)
    numbers = iter(rng.sample(range(1000, 10000), 32 * 16))
    for i in range(32):
        names = rng.sample(NAMES, 16)
        codes = {name: next(numbers) for name in names}
        context = [f"The station code for {name} is {code}." for name, code in codes.items()]
        city = names[i % 16]
        split = "cal" if i < 16 else "test"
        for task, prompt, answer in [
            (
                "lookup",
                f"What is the station code for {city}? Answer with the number only.",
                codes[city],
            ),
            ("math", f"What is {i + 2} + 3? Answer with the number only.", i + 5),
        ]:
            yield dict(
                id=f"{task}-{i}",
                split=split,
                task=task,
                prompt=prompt,
                expected=answer,
                context=context,
            )


def request(case, model="auto", floor=0):
    return Chat(
        model=model,
        messages=[dict(role="user", content=case["prompt"])],
        max_tokens=12,
        nexus=dict(quality=floor, context=case["context"]),
    )


async def measure(policy):
    engine = Engine(policy)
    rng = random.Random(59)
    rows = []
    try:
        await engine.chat(request(next(cases()), "bare"))  # exclude model loading
        for case in cases():
            for route in rng.sample(policy.routes, len(policy.routes)):
                result = await engine.chat(request(case, route.name))
                text = result["choices"][0]["message"]["content"]
                rows.append(
                    dict(
                        id=case["id"],
                        split=case["split"],
                        route=route.name,
                        ms=result["nexus"]["elapsed_ms"],
                        text=text,
                        **result["usage"],
                    )
                )
    finally:
        await engine.client.aclose()
    return rows


def score(rows, examples):
    by_id = {c["id"]: c for c in examples}
    for row in rows:
        case = by_id[row["id"]]
        text = row["text"].strip()
        expected = str(case["expected"])
        task = classify(case["prompt"])
        if task != case["task"] or row["split"] != case["split"]:
            raise ValueError(f"mislabeled case {case['id']}")
        # A sentence with one integer, or an arithmetic equation with one integer RHS.
        field = text.split("=", 1)[-1] if task == "math" else text
        numbers = re.findall(r"[-+]?\d+(?:\.\d+)?", field)
        row.update(task=task, correct=numbers == [expected], strict=text == expected)


def metrics(rows, n):
    return dict(
        served=len(rows),
        rejected=n - len(rows),
        correct=sum(x["correct"] for x in rows),
        strict=sum(x["strict"] for x in rows),
        tokens=sum(x["total_tokens"] for x in rows),
        median_ms=round(median(x["ms"] for x in rows), 2) if rows else None,
        routes=dict(Counter(x["route"] for x in rows)),
    )


async def report(policy, rows, out):
    tests = [c for c in cases() if c["split"] == "test"]
    cal = [Trial(**{k: r[k] for k in Trial.model_fields}) for r in rows if r["split"] == "cal"]
    fitted = fit(policy, cal)
    (out / "policy.json").write_text(fitted.model_dump_json(indent=2) + "\n")
    engine = Engine(fitted)
    index = {(r["id"], r["route"]): r for r in rows}
    summary = {}
    try:
        for route in policy.routes:
            summary[route.name] = metrics([index[c["id"], route.name] for c in tests], len(tests))
        for floor in (0, 0.25, 0.5, 0.75, 0.9):
            chosen = []
            for case in tests:
                try:
                    plan = engine.plan(request(case, floor=floor))
                except Rejected:
                    continue
                chosen.append(index[case["id"], plan.route.name])
            summary[f"floor-{floor}"] = metrics(chosen, len(tests))
    finally:
        await engine.client.aclose()
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--replay", type=Path)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    policy = Policy.load("configs/forge.toml")
    if args.replay:
        rows = json.loads(args.replay.read_text())
    else:
        if any(r.backend != "forge" for r in policy.routes):
            raise ValueError("study only supports offline inference")
        rows = await measure(policy)
        (args.out / "raw.json").write_text(json.dumps(rows, indent=2) + "\n")
    score(rows, cases())
    await report(policy, rows, args.out)


if __name__ == "__main__":
    asyncio.run(main())
