import os
from unittest.mock import patch

import pytest

from nexus_ai.cache import Cache
from nexus_ai.cortex import Cortex, similarities
from nexus_ai.schema import Chat, Memory, Policy


def chat(text="What is the launch date?", **opts):
    return Chat(messages=[{"role": "user", "content": text}], nexus=opts)


def test_memory_persistent_explicit(tmp_path):
    c = Cortex(str(tmp_path))
    c.remember(Memory(key="plan", text="The launch date is April", source="roadmap"))
    other = Cortex(str(tmp_path))
    assert not other.prepare(chat()).ranked
    q = chat(memory=True)
    ctx = other.prepare(q)
    assert ctx.ranked[0].key == "plan"
    assert ctx.pack(q, Policy.load().routes[0], 100)[1] == ["plan"]


def test_compression():
    c = Cortex()
    q = chat(context=["long" * 500, "launch date", "launch date"])
    ctx = c.prepare(q)
    msgs, _, used = ctx.pack(q, Policy.load().routes[0], 80)
    assert used < ctx.raw_tokens and "launch date" in msgs[0].content
    assert "long" not in msgs[0].content
    assert msgs[-1] == q.messages[-1]
    assert ctx.pack(q, Policy.load().routes[0], 1)[0] == q.messages


def test_similarity_parity():
    args = ([[0.1, 0.2], [0.4, 0.6]], [0.2, 0.3])
    actual = similarities(*args)
    with patch.dict(os.environ, NEXUS_SIMILARITY=""):
        assert actual == pytest.approx(similarities(*args))


def test_semantic_scope():
    cache = Cache(60, 0.97)

    def key(text, route="a"):
        q = chat(text, cache="semantic")
        return cache.key(q, route, q.messages)

    cache.put(key("What is the price of A1?"), "10", "stop")
    assert cache.get(key("Tell me the price of A1"))[1] == "semantic"
    for text in ["Tell me the price of A2", "Tell me the price of a1", "Tell me the price of A1!"]:
        assert not cache.get(key(text))[0]
    assert not cache.get(key("Tell me the price of A1", "b"))[0]
    with patch("nexus_ai.cache.time.monotonic", return_value=float("inf")):
        assert not cache.get(key("What is the price of A1?"))[0]
