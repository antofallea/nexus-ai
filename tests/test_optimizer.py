import os
import random

import pytest
from pydantic import ValidationError

from nexus_ai.optimizer import classify, select
from nexus_ai.schema import Chat, Options, Policy


def test_constraints():
    rows = [(0.1, 0.4, 0.1, 10), (0.2, 0.8, 0.2, 100), (0.2, 0.8, 0.2, 100)]
    assert select(rows, Options()) == 1
    assert select(rows, Options(budget_usd=0)) == -1
    assert select(rows, Options(latency_ms=99)) == -1
    assert select(rows, Options(quality=0)) == 0
    assert classify("What is 4 + 2?") == "math"
    assert Policy.load().routes[0].name == "swift"


def test_strict_contract():
    for params in ({"stream": True}, {"tools": []}, {"nexus": {"quality": float("nan")}}):
        with pytest.raises(ValidationError):
            Chat(messages=[{"role": "user", "content": "Hi"}], **params)


@pytest.mark.skipif(not os.getenv("NEXUS_SELECTOR"), reason="native library optional")
def test_parity(monkeypatch):
    rng = random.Random(12)
    opts = Options(budget_usd=0.6, latency_ms=1, quality=0.3)
    for n in range(65):
        rows = [tuple(rng.random() for _ in range(4)) for i in range(n)]
        actual = select(rows, opts)
        with monkeypatch.context() as m:
            m.delenv("NEXUS_SELECTOR")
            assert actual == select(rows, opts)
