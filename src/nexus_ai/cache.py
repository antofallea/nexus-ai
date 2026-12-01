"""Bounded TTL memoization. Reuse across paraphrases is deliberately opt-in."""

import re
import time
from collections import OrderedDict
from dataclasses import dataclass

from chronoweave import hash_text_embedding

from .cortex import DIM, similarities
from .schema import Chat, Message


@dataclass
class Hit:
    text: str
    finish: str
    expires: float


def canonical(question: str) -> str:
    # Only fold approved intent prefixes. Never rewrite entities, operators or numbers.
    return re.sub(
        r"^(?:Please tell me|Tell me|Can you tell me|What is) (?:the )?",
        "what is ",
        question.rstrip("?"),
    )


class Cache:
    def __init__(self, ttl: int, threshold: float):
        self.ttl = ttl
        self.threshold = threshold
        self.entries = OrderedDict()

    def key(self, chat: Chat, name: str, messages: list[Message]):
        if chat.nexus.cache == "off" or chat.temperature or chat.nexus.swarm:
            return None
        return (
            name,
            chat.max_tokens,
            chat.nexus.cache,
            chat.nexus.output_format,
            tuple((m.role, m.content) for m in messages[:-1]),
            messages[-1].content,
        )

    def put(self, key, answer: str, finish: str):
        if key is not None and finish == "stop":
            self.entries[key] = Hit(answer, finish, time.monotonic() + self.ttl)
            self.entries.move_to_end(key)
            if len(self.entries) > 256:
                self.entries.popitem(last=False)

    def get(self, key) -> tuple[Hit | None, str]:
        if key is None:
            return None, "off"
        now = time.monotonic()
        for k in list(self.entries):
            if self.entries[k].expires <= now:
                del self.entries[k]
        if key in self.entries:
            self.entries.move_to_end(key)
            return self.entries[key], "exact"
        if key[2] == "semantic":
            query = canonical(key[-1])
            # Lexical identity after intent normalization is a safety gate on similarity.
            for k in reversed(self.entries):
                if k[:-1] != key[:-1]:
                    continue
                other = canonical(k[-1])
                if re.findall(r"\w+|[^\s\w]", query) != re.findall(r"\w+|[^\s\w]", other):
                    continue
                score = similarities(
                    [hash_text_embedding(other, DIM)], hash_text_embedding(query, DIM)
                )[0]
                if score >= self.threshold:
                    return self.entries[k], "semantic"
        return None, "miss"
