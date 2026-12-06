"""Loopback HTTP stress test using an isolated FORGE instance and synthetic duplicate traffic."""

import argparse
import asyncio
import json
import math
import os
import secrets
import socket
import statistics
import tempfile
import time
from collections import Counter
from pathlib import Path

import httpx
import uvicorn

from nexus_ai.api import create_app
from nexus_ai.schema import Policy


def summary(rows):
    if len({r["id"] for r in rows}) != len(rows):
        raise ValueError("duplicate IDs")
    groups = {}
    for mode in ("off", "exact"):
        group = [r for r in rows if r["mode"] == mode]
        latency = sorted(r["ms"] for r in group)
        groups[mode] = dict(
            requests=len(group),
            generations=sum(r["calls"] for r in group),
            outcomes=dict(Counter(r["cache"] for r in group)),
            tokens=sum(r["tokens"] for r in group),
            p50_ms=round(statistics.median(latency), 3),
            p95_ms=latency[math.ceil(0.95 * len(latency)) - 1],
        )
    batches = {r["batch"] for r in rows}
    return dict(
        results=groups,
        batches=len(batches),
        same_answer_batches=sum(
            len({r["text"] for r in rows if r["batch"] == n}) == 1 for n in batches
        ),
    )


async def burst(client, mode, batch, clients):
    req = {
        "messages": [{"role": "user", "content": f"What is {batch + 10} + 5?"}],
        "max_tokens": 12,
        "nexus": {"cache": mode, "local_only": True},
    }

    async def once(i):
        start = time.perf_counter()
        data = (await client.post("/v1/chat/completions", json=req)).raise_for_status().json()
        return dict(
            id=data["id"],
            batch=batch,
            mode=mode,
            client=i,
            ms=round(1000 * (time.perf_counter() - start), 3),
            cache=data["nexus"]["cache"],
            calls=data["nexus"]["calls"],
            tokens=data["usage"]["total_tokens"],
            text=data["choices"][0]["message"]["content"],
        )

    return await asyncio.gather(*(once(i) for i in range(clients)))


async def measure():
    key = secrets.token_urlsafe(24)
    policy = Policy.load("configs/forge.toml")
    if any(r.backend != "forge" for r in policy.routes):
        raise ValueError("only local checkpoints allowed")
    with socket.socket() as sock, tempfile.TemporaryDirectory() as state:
        sock.bind(("127.0.0.1", 0))
        url = "http://127.0.0.1:" + str(sock.getsockname()[1])
        cfg = uvicorn.Config(
            create_app(policy, state=state, token=key), ws="none", log_level="error"
        )
        ready = asyncio.Event()

        class LocalServer(uvicorn.Server):
            async def startup(self, sockets=None):
                await super().startup(sockets=sockets)
                if self.started:
                    ready.set()

        server = LocalServer(cfg)
        task = asyncio.create_task(server.serve(sockets=[sock]))
        try:
            async with asyncio.timeout(10):
                await ready.wait()
            async with httpx.AsyncClient(
                base_url=url,
                headers={"Authorization": "Bearer " + key},
                trust_env=False,
                timeout=120,
            ) as client:
                await burst(client, "off", 999, 1)
                rows = []
                for i in range(16):
                    for mode in ("exact", "off") if i % 2 else ("off", "exact"):
                        rows.extend(await burst(client, mode, i, 16))
                return rows
        finally:
            server.should_exit = True
            await task


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--replay", type=Path)
    args = parser.parse_args()
    args.out.mkdir(exist_ok=True, parents=True)
    if args.replay:
        rows = json.loads(args.replay.read_text())
    else:
        if os.getenv("NEXUS_DEVICE") != "cuda":
            raise ValueError("set NEXUS_DEVICE=cuda to replicate")
        rows = await measure()
        (args.out / "raw.json").write_text(json.dumps(rows, separators=(",", ":")) + "\n")
    if len(rows) != 512 or any(
        sum(r["batch"] == b and r["mode"] == mode for r in rows) != 16
        for b in range(16)
        for mode in ("exact", "off")
    ):
        raise ValueError("incomplete trial")
    result = json.dumps(summary(rows), indent=2)
    (args.out / "summary.json").write_text(result + "\n")
    print(result)


if __name__ == "__main__":
    asyncio.run(main())
