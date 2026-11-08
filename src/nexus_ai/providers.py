"""Non-streaming adapters. Upstream addresses and secrets are operator-controlled."""

import operator
import os
import re
from dataclasses import dataclass

import httpx

from .optimizer import prompt_size, tokens
from .schema import BackendError, Chat, Message, Route


@dataclass(frozen=True)
class Answer:
    text: str
    prompt: int
    completion: int
    finish: str = "stop"
    estimated: bool = False


def demo(messages: list[Message], max_tokens: int, question: str) -> Answer:
    match = re.fullmatch(r"\s*(\d{1,8})\s*([+*-])\s*(\d{1,8})\s*[?]?\s*", question)
    if match:
        a, op, b = match.groups()
        text = str({"+": operator.add, "-": operator.sub, "*": operator.mul}[op](int(a), int(b)))
    else:
        text = "Offline demo · " + question
    cut = text.encode()[: max_tokens * 3].decode(errors="ignore")
    return Answer(
        cut, prompt_size(messages), tokens(cut), "length" if cut != text else "stop", True
    )


async def complete(
    client: httpx.AsyncClient, r: Route, messages: list[Message], chat: Chat
) -> Answer:
    if r.backend == "demo":
        return demo(messages, chat.max_tokens, chat.messages[-1].content)
    if r.backend == "forge":
        from .forge import generate

        return await generate(r, messages, chat)
    headers = {}
    if r.key_env:
        secret = os.getenv(r.key_env)
        if not secret:
            raise BackendError("upstream key missing")
        headers["Authorization"] = "Bearer " + secret
    body = {
        "model": r.model,
        "messages": [m.model_dump() for m in messages],
        "max_tokens": chat.max_tokens,
        "temperature": chat.temperature,
        "stream": False,
    }
    try:
        response = await client.post(
            r.url.rstrip("/") + "/chat/completions", headers=headers, json=body
        )
        response.raise_for_status()
        data = response.json()
        choice = data["choices"][0]
        text = choice["message"]["content"]
        if not isinstance(text, str) or not text or len(text) > 64000:
            raise ValueError("invalid completion")
        usage = data.get("usage") or {}
        p = usage.get("prompt_tokens")
        a = usage.get("completion_tokens")
        if not all(type(v) is int and 0 <= v <= 10**9 for v in (p, a)):
            return Answer(
                text,
                prompt_size(messages),
                tokens(text),
                str(choice.get("finish_reason", "stop")),
                True,
            )
        return Answer(text, p, a, str(choice.get("finish_reason", "stop")))
    except (httpx.HTTPError, ValueError, TypeError, KeyError, IndexError, AttributeError) as e:
        raise BackendError("invalid or unavailable upstream") from e
