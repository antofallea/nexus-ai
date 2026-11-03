"""Fresh inputs, frozen scoring and policy. Run the adaptive and fixed strategies live."""

import argparse
import asyncio
import json
import random
from pathlib import Path

from study import NAMES, metrics, request, score

from nexus_ai.engine import Engine
from nexus_ai.schema import Policy


def fresh():
    rng = random.Random(910)
    codes = iter(rng.sample(range(1000, 10000), 16 * 16))
    for i in range(16):
        entries = {n: next(codes) for n in rng.sample(NAMES, 16)}
        ctx = [f"The station code for {name} is {code}." for name, code in entries.items()]
        city = list(entries)[i]
        yield dict(
            id=f"new-lookup-{i}",
            task="lookup",
            split="test",
            context=ctx,
            prompt=f"What is the station code for {city}? Answer with the number only.",
            expected=entries[city],
        )
        yield dict(
            id=f"new-math-{i}",
            task="math",
            split="test",
            context=ctx,
            prompt=f"What is {i + 34} + 3? Answer with the number only.",
            expected=i + 37,
        )


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--replay", type=Path)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    cases = list(fresh())
    rows = []
    strategies = ["auto", "small", "expanded"]
    if args.replay:
        rows = json.loads(args.replay.read_text())
    else:
        policy = Policy.load("benchmarks/results/policy.json")
        if any(r.backend != "forge" for r in policy.routes):
            raise ValueError("only local inference")
        engine = Engine(policy)
        rng = random.Random(238)
        try:
            await engine.chat(request(cases[0], "bare"))
            for case in cases:
                for name in rng.sample(strategies, len(strategies)):
                    result = await engine.chat(request(case, name, 0.5))
                    rows.append(
                        dict(
                            id=case["id"],
                            split="test",
                            strategy=name,
                            route=result["model"],
                            text=result["choices"][0]["message"]["content"],
                            ms=result["nexus"]["elapsed_ms"],
                            **result["usage"],
                        )
                    )
        finally:
            await engine.client.aclose()
        (args.out / "raw.json").write_text(json.dumps(rows, indent=2) + "\n")
    score(rows, cases)
    report = {s: metrics([r for r in rows if r["strategy"] == s], len(cases)) for s in strategies}
    (args.out / "summary.json").write_text(json.dumps(report, indent=2) + "\n")
    print(report)


if __name__ == "__main__":
    asyncio.run(main())
