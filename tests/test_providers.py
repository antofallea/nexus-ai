import os
from types import SimpleNamespace

import httpx
import pytest

from nexus_ai.forge import kv_bytes
from nexus_ai.providers import complete
from nexus_ai.schema import BackendError, Chat, Policy

q = Chat(
    messages=[{"role": "user", "content": "What is the capital of Italy? Answer in one word."}],
    max_tokens=12,
)


def test_kv_size():
    cfg = SimpleNamespace(
        hidden_size=576, num_attention_heads=9, num_key_value_heads=3, num_hidden_layers=30
    )
    assert kv_bytes(cfg, 1024, 2) == 23592960


async def test_remote(monkeypatch):
    def respond(request):
        assert request.url.path == "/v1/chat/completions"
        assert request.headers["authorization"] == "Bearer test-key"
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": "Rome"}}],
                "usage": {"prompt_tokens": 12, "completion_tokens": 1},
            },
        )

    route = Policy.load("configs/hybrid.toml").routes[-1]
    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
        monkeypatch.delenv("UPSTREAM_API_KEY", raising=False)
        with pytest.raises(BackendError):
            await complete(client, route, q.messages, q)
        monkeypatch.setenv("UPSTREAM_API_KEY", "test-key")
        result = await complete(client, route, q.messages, q)
        assert result.text == "Rome" and result.prompt == 12 and not result.estimated


@pytest.mark.skipif(not os.getenv("NEXUS_MODELS"), reason="requires local checkpoint")
async def test_forge():
    route = Policy.load("configs/forge.toml").routes[0]
    async with httpx.AsyncClient() as client:
        result = await complete(client, route, q.messages, q)
    assert result.text and result.prompt > 0 and 0 < result.completion <= 12
    print(result)
