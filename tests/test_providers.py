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


def test_integer_constraint():
    from nexus_ai.forge import integer_constraint

    class Tiny:
        eos_token_id = 9

        def get_vocab(self):
            return {"9": 0, "0": 1, "-": 2, "A": 3, "12": 4}

    tokenizer = Tiny()
    rule = integer_constraint(tokenizer, 2, 4)
    assert rule(0, [0, 0]) == [0, 1, 4, 2]
    assert rule(0, [0, 0, SimpleNamespace(item=lambda: 2)]) == [0, 1, 4]
    assert 9 in rule(0, [0, 0, SimpleNamespace(item=lambda: 1)])
    assert 2 not in integer_constraint(tokenizer, 0, 1)(0, [])


@pytest.mark.skipif(not os.getenv("NEXUS_MODELS"), reason="requires local checkpoint")
@pytest.mark.parametrize("mode", ["integer", "integer_grammar"])
async def test_real_integer(mode):
    import re

    from nexus_ai import forge
    from nexus_ai.engine import Engine

    engine = Engine(Policy.load("configs/forge.toml"))
    try:
        query = Chat(
            messages=[{"role": "user", "content": "What is 4 + 3?"}],
            max_tokens=24,
            nexus={"output_format": mode, "cache": "exact"},
        )
        result = await engine.chat(query)
        assert re.fullmatch("-?[0-9]+", result["choices"][0]["message"]["content"])
        if os.getenv("NEXUS_DEVICE") == "cuda":
            assert forge._resident[-1].device.type == "cuda"
        assert not result["nexus"]["usage_estimated"]
        query.nexus.output_format = "text"
        assert engine.plan(query).cached is None
    finally:
        await engine.client.aclose()


def test_integer_extraction():
    from nexus_ai.providers import Answer
    from nexus_ai.verify import format_integer

    for s, expected in [
        ("42", "42"),
        ("Answer: 99.", "99"),
        ("7 - 10 = -3", "-3"),
        ("4 + 8 is 12.", "12"),
        ("The code for Rome is 0021.", "0021"),
    ]:
        result = format_integer(Answer(s, 13, 9))
        assert result.text == expected and result.completion == 9
    for s in [
        "1.234",
        "3 or 4",
        "A is 1 and B is 2",
        "The answer is 2.50",
        "I don't know.",
        "3+4",
        "1 or 2 is 3",
    ]:
        with pytest.raises(BackendError):
            format_integer(Answer(s, 10, 5))
    with pytest.raises(BackendError):
        format_integer(Answer("The answer is 12", 10, 5, "length"))


async def test_numeric_instruction_precedes_context_selection(monkeypatch):
    from nexus_ai.cortex import Context
    from nexus_ai.engine import Engine

    seen = []
    engine = Engine(Policy.load("configs/forge.toml"))
    try:

        def record(chat):
            seen.append(chat.messages[-1].content)
            return Context([], 0)

        monkeypatch.setattr(engine.cortex, "prepare", record)
        original = Chat(
            messages=[{"role": "user", "content": "2 + 5"}], nexus={"output_format": "integer"}
        )
        prepared = engine.plan(original)
        assert seen == ["2 + 5 Answer with the number only."]
        assert prepared.messages[-1].content == seen[0]
        assert original.messages[-1].content == "2 + 5"
    finally:
        await engine.client.aclose()
