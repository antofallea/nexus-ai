"""Probe the cloud HTTP adapter against a separate llama.cpp process over real TLS."""

import os
import secrets

from fastapi.testclient import TestClient

from nexus_ai.api import create_app
from nexus_ai.schema import Policy

policy = Policy(
    routes=[
        dict(
            name="runner",
            backend="cloud",
            url="https://127.0.0.1:18519/v1",
            model="smol",
            key_env="TEST_LLAMA_KEY",
            quality={"general": 0.8},
            input_per_m=1,
            output_per_m=2,
            latency_ms=150,
        )
    ]
)
url = "/v1/chat/completions"
request = {
    "messages": [{"role": "user", "content": "What is the capital of Italy?"}],
    "max_tokens": 24,
}
key = secrets.token_urlsafe(24)
headers = {"Authorization": "Bearer " + key}
certificate = os.environ.pop("NEXUS_CA_FILE")
with TestClient(create_app(policy, token=key), headers=headers) as client:
    assert client.post(url, json=request).status_code == 502, "untrusted certificate accepted"
os.environ["NEXUS_CA_FILE"] = certificate
with TestClient(create_app(policy, token=key), headers=headers) as client:
    assert client.post(url, json={**request, "nexus": {"local_only": True}}).status_code == 422
    real = os.environ["TEST_LLAMA_KEY"]
    os.environ["TEST_LLAMA_KEY"] = "deliberately-invalid"
    assert client.post(url, json=request).status_code == 502, (
        "upstream did not enforce authentication"
    )
    os.environ["TEST_LLAMA_KEY"] = real
    result = client.post(url, json=request).raise_for_status().json()
    assert result["nexus"]["backend"] == "cloud" and not result["nexus"]["usage_estimated"]
    p = result["usage"]["prompt_tokens"]
    c = result["usage"]["completion_tokens"]
    assert p > 0 and 0 < c <= 24 and result["nexus"]["cost_usd"] == (p + 2 * c) / 1e6
    assert result["choices"][0]["message"]["content"].strip()
    print("Authenticated TLS completion, measured usage:", result["usage"])
