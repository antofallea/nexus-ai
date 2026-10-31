"""Small synchronous Python SDK shared by the loopback bridges."""

import os

import httpx


class Nexus:
    def __init__(self, url: str | None = None, key: str | None = None, **kwargs):
        token = key or os.getenv("NEXUS_API_KEY")
        self.http = httpx.Client(
            base_url=url or os.getenv("NEXUS_URL", "http://127.0.0.1:8000"),
            headers={"Authorization": "Bearer " + token} if token else {},
            timeout=200,
            trust_env=False,
            **kwargs,
        )

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.http.close()

    def request(self, path: str, body: dict):
        return self.http.post("/v1/" + path, json=body).raise_for_status().json()

    def chat(self, prompt: str, *, model="auto", max_tokens=128, **options):
        return self.request(
            "chat/completions",
            dict(
                model=model,
                max_tokens=max_tokens,
                messages=[dict(role="user", content=prompt)],
                nexus=options,
            ),
        )

    def plan(self, prompt: str, **options):
        return self.request(
            "plan", dict(messages=[dict(role="user", content=prompt)], nexus=options)
        )

    def remember(self, key: str, text: str, source: str):
        return self.request("memory", dict(key=key, text=text, source=source))
