"""Public request contract and operator-owned routing configuration."""

import tomllib
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Name = Annotated[str, Field(pattern=r"^[a-zA-Z0-9._/-]{1,96}$")]
Score = Annotated[float, Field(ge=0, le=1)]
Task = Literal["general", "math", "code", "lookup"]


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, str_strip_whitespace=False)


class Message(Record):
    role: Literal["system", "assistant", "user"]
    content: str = Field(min_length=1, max_length=64000)


class Options(Record):
    task: Task | Literal["auto"] = "auto"
    quality: Score = 0.75
    budget_usd: float | None = Field(default=None, ge=0)
    latency_ms: int | None = Field(default=None, gt=0, le=100000000)
    local_only: bool = False
    cache: Literal["off", "exact", "semantic"] = "off"
    memory: bool = False
    context: list[Annotated[str, Field(min_length=1, max_length=12000)]] = Field(
        default_factory=list, max_length=64
    )
    swarm: bool = False
    output_format: Literal["text", "integer", "integer_grammar"] = "text"


class Chat(Record):
    model: Name = "auto"
    messages: list[Message] = Field(min_length=1, max_length=128)
    max_tokens: int = Field(default=128, ge=1, le=4096)
    temperature: float = Field(default=0, ge=0, le=2)
    stream: Literal[False] = False
    nexus: Options = Field(default_factory=Options)

    @model_validator(mode="after")
    def check_chat(self):
        if self.nexus.swarm and self.nexus.output_format != "text":
            raise ValueError("review requires free text")
        if self.messages[-1].role != "user":
            raise ValueError("the last message must be from the user")
        if sum(len(m.content) for m in self.messages) + sum(map(len, self.nexus.context)) > 128000:
            raise ValueError("request exceeds 128000 characters")
        return self


class Memory(Record):
    key: Name
    text: str = Field(min_length=1, max_length=12000)
    source: Name
    support: float = Field(default=1, ge=0, le=100)
    contradiction: float = Field(default=0, ge=0, le=100)


class Route(Record):
    name: Name
    backend: Literal["demo", "local", "cloud", "forge"]
    model: Name
    url: str | None = None
    key_env: str | None = None
    window: int = Field(default=4096, ge=64, le=10000000)
    context_tokens: int = Field(default=512, ge=0, le=1000000)
    memories: int = Field(default=2, ge=0, le=10)
    input_per_m: float = Field(ge=0, le=1e6)
    output_per_m: float = Field(ge=0, le=1e6)
    latency_ms: int = Field(gt=0, le=3600000)
    quality: dict[Task, Score]

    @model_validator(mode="after")
    def valid(self):
        if self.name == "auto" or "general" not in self.quality:
            raise ValueError("route needs a unique name and a general quality prior")
        if self.backend in ("cloud", "local"):
            from urllib.parse import urlsplit

            url = urlsplit(self.url or "")
            if not url.hostname or url.username or url.password or url.query or url.fragment:
                raise ValueError("invalid upstream URL")
            if url.scheme != "https" and not (self.backend == "local" and url.scheme == "http"):
                raise ValueError("cloud endpoints require HTTPS")
        return self


class Policy(Record):
    routes: list[Route] = Field(min_length=1, max_length=64)
    latency_usd_per_s: float = Field(default=0.0001, ge=0, le=100)
    cache_ttl: int = Field(default=120, ge=1, le=86400)
    semantic_threshold: float = Field(default=0.97, ge=0.9, le=1)
    timeout_s: float = Field(default=60, gt=0, le=600)

    @model_validator(mode="after")
    def check_routes(self):
        if len(set(r.name for r in self.routes)) != len(self.routes):
            raise ValueError("duplicate route")
        if len({r.backend == "demo" for r in self.routes}) != 1:
            raise ValueError("demo routes must be isolated from real routes")
        return self

    @classmethod
    def load(cls, path: str | None = None):
        if path and Path(path).suffix == ".json":
            return cls.model_validate_json(Path(path).read_text())
        return cls.model_validate(
            tomllib.loads(
                (Path(path) if path else Path(__file__).with_name("demo.toml")).read_text()
            )
        )


class Rejected(Exception):
    """Client-safe policy rejection."""


class BackendError(Exception):
    """Never include private upstream errors in API responses."""
