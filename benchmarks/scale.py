"""Frozen-policy GPU stress study. Replay needs only the base gateway dependencies."""

import argparse
import asyncio
import json
import math
import random
import re
import time
from pathlib import Path

from study import NAMES, metrics, request, score

from nexus_ai.engine import Engine
from nexus_ai.schema import Policy

STRATEGIES = ("expanded", "small", "auto", "expanded_integer", "auto_integer")


def fresh():
    rng = random.Random(14413)
    values = iter(rng.sample(range(1000, 10000), 128 * 16))
    pairs = rng.sample([(i, j) for i in range(10, 100) for j in range(1, 10) if j != 3], 128)
    for i, (a, b) in enumerate(pairs):
        records = {n: next(values) for n in rng.sample(NAMES, 16)}
        ctx = [f"The station code for {name} is {code}." for name, code in records.items()]
        city = list(records)[i % 16]
        for task, prompt, answer in (
            (
                "lookup",
                f"What is the station code for {city}? Answer with the number only.",
                records[city],
            ),
            ("math", f"What is {a} + {b}? Answer with the number only.", a + b),
        ):
            yield dict(
                id=f"scale-{task}-{i}",
                task=task,
                split="test",
                context=ctx,
                prompt=prompt,
                expected=answer,
            )


def make_request(case, strategy):
    name, _, mode = strategy.partition("_")
    q = request(case, name, 0.5)
    if mode:
        q.nexus.output_format = "integer_grammar"
    return q


async def run(cases):
    import pynvml as nv
    import torch
    import transformers

    from nexus_ai import forge

    if not torch.cuda.is_available():
        raise RuntimeError("CUDA device required")
    policy = Policy.load("benchmarks/results/policy.json")
    if any(r.backend != "forge" for r in policy.routes):
        raise RuntimeError("only local inference allowed")
    engine = Engine(policy)
    nv.nvmlInit()
    gpu = nv.nvmlDeviceGetHandleByUUID(
        "GPU-" + str(torch.cuda.get_device_properties(0).uuid).removeprefix("GPU-")
    )
    rng = random.Random(517)
    rows = []
    try:
        for strategy in STRATEGIES:
            await engine.chat(make_request(cases[0], strategy))
        model = forge._resident[-1]
        if model.device.type != "cuda":
            raise RuntimeError("checkpoint is not on CUDA")
        torch.cuda.synchronize()
        torch.cuda.reset_peak_memory_stats()
        start_energy = nv.nvmlDeviceGetTotalEnergyConsumption(gpu)
        start = time.perf_counter()
        for i, case in enumerate(cases):
            temp = nv.nvmlDeviceGetTemperature(gpu, nv.NVML_TEMPERATURE_GPU)
            if temp >= 85:
                raise RuntimeError("device temperature limit reached")
            for strategy in rng.sample(STRATEGIES, len(STRATEGIES)):
                result = await engine.chat(make_request(case, strategy))
                info = result["nexus"]
                if (
                    info["calls"] != 1
                    or info["usage_estimated"]
                    or info["verification"] != "unverified"
                ):
                    raise RuntimeError("expected one measured generation")
                choice = result["choices"][0]
                rows.append(
                    dict(
                        id=case["id"],
                        split="test",
                        strategy=strategy,
                        route=result["model"],
                        text=choice["message"]["content"],
                        finish=choice["finish_reason"],
                        ms=info["elapsed_ms"],
                        **result["usage"],
                    )
                )
            if i % 16 == 15:
                print(f"{len(rows)} generations, {temp} C", flush=True)
        torch.cuda.synchronize()
        elapsed = time.perf_counter() - start
        energy = nv.nvmlDeviceGetTotalEnergyConsumption(gpu) - start_energy
        metadata = dict(
            gpu=nv.nvmlDeviceGetName(gpu),
            torch=torch.__version__,
            transformers=transformers.__version__,
            dtype=str(model.dtype),
            peak_allocated_bytes=torch.cuda.max_memory_allocated(),
            elapsed_seconds=round(elapsed, 3),
            board_energy_joules=energy / 1000,
        )
        return dict(metadata=metadata, rows=rows)
    finally:
        await engine.client.aclose()
        nv.nvmlShutdown()


def report(data, cases):
    rows = data["rows"]
    keys = {(r["id"], r["strategy"]) for r in rows}
    expected = {(c["id"], s) for c in cases for s in STRATEGIES}
    if keys != expected or len(rows) != len(expected):
        raise ValueError("incomplete or duplicated observations")
    score(rows, cases)
    summary = {}
    for strategy in STRATEGIES:
        group = [r for r in rows if r["strategy"] == strategy]
        stats = metrics(group, len(cases))
        stats.update(
            p95_ms=sorted(x["ms"] for x in group)[math.ceil(0.95 * len(group)) - 1],
            math_correct=sum(x["task"] == "math" and x["correct"] for x in group),
            lookup_correct=sum(x["task"] == "lookup" and x["correct"] for x in group),
            format_valid=sum(bool(re.fullmatch(r"-?[0-9]+", x["text"])) for x in group),
            at_cap=sum(x["finish"] == "length" for x in group),
        )
        summary[strategy] = stats
    return dict(metadata=data["metadata"], results=summary)


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--replay", type=Path)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    cases = list(fresh())
    if args.replay:
        data = json.loads(args.replay.read_text())
    else:
        data = await run(cases)
        (args.out / "raw.json").write_text(
            json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n"
        )
    summary = json.dumps(report(data, cases), indent=2)
    (args.out / "summary.json").write_text(summary + "\n")
    print(summary)


if __name__ == "__main__":
    asyncio.run(main())
