import asyncio

import httpx
import pytest

from nexus_ai.engine import Engine
from nexus_ai.schema import BackendError, Chat, Memory, Policy


class Upstream:
    def __init__(self):
        self.started = asyncio.Event()
        self.resume = asyncio.Event()
        self.count = 0
        self.fail = False

    async def __call__(self, req):
        self.count += 1
        self.started.set()
        await asyncio.wait_for(self.resume.wait(), timeout=5)
        if self.fail:
            return httpx.Response(503)
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": "yes"}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 1},
            },
        )


@pytest.fixture
async def service():
    upstream = Upstream()
    engine = Engine(Policy.load("configs/hybrid.toml"), transport=httpx.MockTransport(upstream))
    try:
        yield engine, upstream
    finally:
        await engine.client.aclose()


def query(text="hello", temperature=0, mode="exact"):
    return Chat(
        messages=[{"role": "user", "content": text}],
        temperature=temperature,
        nexus={"cache": mode, "local_only": True},
    )


async def test_coalescing(service):
    engine, up = service
    jobs = [asyncio.create_task(engine.chat(query())) for _ in range(32)]
    await up.started.wait()
    jobs[-1].cancel()
    up.resume.set()
    results = await asyncio.gather(*jobs, return_exceptions=True)
    assert isinstance(results[-1], asyncio.CancelledError)
    rows = results[:-1]
    assert len({x["id"] for x in rows}) == 31
    assert sum(x["nexus"]["calls"] for x in rows) == up.count == 1
    assert sum(x["usage"]["total_tokens"] for x in rows) == 11
    assert sum(x["nexus"]["cache"] == "coalesced" for x in rows) == 30
    assert (await engine.chat(query()))["nexus"]["cache"] == "exact"
    assert not engine.pending


async def test_no_sharing_across_settings_or_memory_writes(service):
    engine, up = service
    jobs = [
        asyncio.create_task(engine.chat(q))
        for q in (
            query(),
            query("other"),
            query(temperature=0.5),
            query(temperature=0.5),
            query(mode="off"),
            query(mode="off"),
        )
    ]
    await up.started.wait()
    engine.cortex.remember(Memory(key="x", source="test", text="value"))
    jobs.append(asyncio.create_task(engine.chat(query())))
    up.resume.set()
    await asyncio.gather(*jobs)
    assert up.count == 7
    assert len(engine.cache.entries) == 1
    assert not engine.pending


@pytest.mark.parametrize("cancel", [False, True])
async def test_failure_does_not_hang_or_retry(service, cancel):
    engine, up = service
    up.fail = True
    leader = asyncio.create_task(engine.chat(query()))
    await up.started.wait()
    follower = asyncio.create_task(engine.chat(query()))
    await asyncio.sleep(0)
    if cancel:
        leader.cancel()
    else:
        up.resume.set()
    errors = await asyncio.wait_for(
        asyncio.gather(leader, follower, return_exceptions=True), timeout=2
    )
    assert isinstance(errors[0], asyncio.CancelledError if cancel else BackendError)
    assert isinstance(errors[1], BackendError)
    assert up.count == 1 and not engine.pending and not engine.cache.entries
    up.fail = False
    up.resume.set()
    assert (await engine.chat(query()))["nexus"]["calls"] == 1
