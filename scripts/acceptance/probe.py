"""Run inside the gateway pod and address its ClusterIP service via DNS."""

import os
import sys
import time

import httpx

with httpx.Client(base_url="http://nexus:8000", trust_env=False, timeout=5) as client:
    for _ in range(20):
        try:
            if client.get("/healthz").is_success:
                break
        except httpx.TransportError:
            pass
        time.sleep(1)
    else:
        raise RuntimeError("service not available")
    assert client.get("/metrics").status_code == 401
    client.headers["authorization"] = "Bearer " + os.environ["NEXUS_API_KEY"]
    assert client.get("/").status_code == 200
    if sys.argv[1] == "write":
        client.post(
            "/v1/memory",
            json={"key": "seed", "source": "ci", "text": "Station code for Rome is 7391"},
        ).raise_for_status()
    req = {
        "messages": [{"role": "user", "content": "Station code for Rome"}],
        "nexus": {"memory": True, "local_only": True},
    }
    assert client.post("/v1/plan", json=req).raise_for_status().json()["memory_keys"] == ["seed"]
    req["messages"][0]["content"] = "7 * 9"
    answer = client.post("/v1/chat/completions", json=req).raise_for_status().json()
    assert answer["choices"][0]["message"]["content"] == "63"
    assert "nexus_requests_total" in client.get("/metrics").raise_for_status().text
    print(sys.argv[1], "passed: DNS, bearer authentication, memory, completion and metrics")
