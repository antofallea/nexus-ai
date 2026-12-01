import json

import httpx
import pytest
from fastapi.testclient import TestClient

from nexus_ai.api import create_app
from nexus_ai.schema import Policy

url = "/v1/chat/completions"


def chat(text="7 * 9", **opts):
    return {"messages": [{"role": "user", "content": text}], "nexus": opts}


@pytest.fixture
def client(monkeypatch):
    for name in ("NEXUS_API_KEY", "NEXUS_CONFIG", "NEXUS_STATE"):
        monkeypatch.delenv(name, raising=False)
    with TestClient(create_app()) as c:
        yield c


def test_plan_and_route(client):
    assert client.get("/healthz").json()["status"] == "ok"
    assert client.get("/v1/models").json()["data"][0]["id"] == "auto"
    assert client.post("/v1/plan", json=chat("write Python")).json()["route"] == "atlas"
    assert not client.get("/v1/activity").json()["events"]
    r = client.post(url, json=chat()).json()
    assert r["choices"][0]["message"]["content"] == "63"
    assert r["model"] == "swift" and r["nexus"]["calls"] == 1
    assert "7 * 9" not in client.get("/v1/activity").text
    assert "nexus_requests_total" in client.get("/metrics").text
    for opts in (dict(quality=1), dict(budget_usd=0), dict(latency_ms=1)):
        assert client.post(url, json=chat(**opts)).status_code == 422
    assert client.post(url, json=chat("a" * 14000)).status_code == 422


def test_cache_budget_memory(client):
    query = chat(cache="exact")
    first = client.post(url, json=query).json()
    assert first["nexus"]["cache"] == "miss"
    replay = client.post(url, json=chat(cache="exact", budget_usd=0)).json()
    assert replay["nexus"]["cost_usd"] == 0 and replay["usage"]["total_tokens"] == 0
    assert (
        client.post(
            "/v1/memory", json={"key": "a", "text": "launch date is May", "source": "wiki"}
        ).status_code
        == 200
    )
    assert client.post(url, json=query).json()["nexus"]["cache"] == "miss"
    recall = client.post("/v1/plan", json=chat("launch date", memory=True)).json()
    assert recall["memory_keys"] == ["a"]


def test_swarm(client):
    r = client.post(url, json=chat(swarm=True, cache="exact")).json()
    assert r["choices"][0]["message"]["content"] == "63"
    assert r["nexus"]["calls"] == 3 and r["nexus"]["cache"] == "off"
    assert r["nexus"]["estimated_usd"] >= r["nexus"]["cost_usd"]
    assert client.post(url, json=chat(swarm=True, latency_ms=100)).status_code == 422


def test_auth_and_no_fallback(monkeypatch):
    monkeypatch.delenv("NEXUS_API_KEY", raising=False)
    policy = Policy.load("configs/hybrid.toml")
    with pytest.raises(RuntimeError):
        create_app(policy)
    calls = []

    def handler(req):
        calls.append(json.loads(req.content))
        return httpx.Response(500, text="private body")

    app = create_app(policy, token="abc", transport=httpx.MockTransport(handler))
    with TestClient(app) as c:
        assert c.get("/metrics").status_code == 401
        assert c.post(url, json=chat()).status_code == 401
        c.headers.update({"Authorization": "Bearer abc"})
        assert c.post(url, json=chat("Python code", local_only=True)).status_code == 422
        r = c.post(url, json=chat())
        assert len(calls) == 1 and r.status_code == 502 and "private body" not in r.text
        assert "secret-prompt" not in c.post(url, json=chat("secret-prompt", quality=2)).text


def test_swarm_narrow_check():
    def handler(req):
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": "I am unsure"}}],
                "usage": {"prompt_tokens": 12, "completion_tokens": 3},
            },
        )

    policy = Policy.load("configs/hybrid.toml")
    app = create_app(policy, token="test", transport=httpx.MockTransport(handler))
    with TestClient(app, headers={"Authorization": "Bearer test"}) as c:
        r = c.post(url, json=chat("Quanto fa 7 - 12?", swarm=True)).json()
        assert r["choices"][0]["message"]["content"] == "-5"
        assert r["nexus"]["verification"] == "calculator_override"
        assert r["usage"]["total_tokens"] == 45
        for other in (
            chat("7 - 12"),
            chat("Explain 7 - 12", swarm=True),
            chat(swarm=True, memory=True),
        ):
            r = c.post(url, json=other).json()
            assert r["nexus"]["verification"] == "unverified"
            assert r["choices"][0]["message"]["content"] == "I am unsure"


def test_unsupported_output_format(client):
    assert client.post(url, json=chat(output_format="integer")).status_code == 422
    assert client.post(url, json=chat(output_format="integer", swarm=True)).status_code == 422
