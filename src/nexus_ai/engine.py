"""Plan before calling any model. No implicit retries or remote fallback."""

import asyncio
import os
import ssl
import time
import uuid
from collections import deque
from dataclasses import dataclass

import httpx
from prometheus_client import CollectorRegistry, Counter, Histogram

from .cache import Cache
from .cortex import Cortex
from .optimizer import classify, price, prompt_size, select
from .providers import Answer, complete
from .schema import BackendError, Chat, Message, Policy, Rejected, Route
from .verify import format_integer, verify_review

CRITIC = "Review the draft for factual errors and missing constraints. Return only your critique."
REVISE = "Answer the original question using the review. Return only your final answer."


def follow_up(messages: list[Message], draft: str, review: str | None = None):
    parts = [Message(role="assistant", content=draft), Message(role="user", content=CRITIC)]
    if review is not None:
        parts.extend(
            [Message(role="assistant", content=review), Message(role="user", content=REVISE)]
        )
    return messages + parts


@dataclass
class Plan:
    route: Route
    messages: list[Message]
    info: dict
    key: tuple | None
    cached: Answer | None


class Engine:
    def __init__(self, policy: Policy, state: str | None = None, transport=None):
        self.policy = policy
        self.cortex = Cortex(state)
        self.cache = Cache(policy.cache_ttl, policy.semantic_threshold)
        # A supplied CA replaces public roots for this instance. Never disable verification.
        ca = os.getenv("NEXUS_CA_FILE")
        self.client = httpx.AsyncClient(
            verify=ssl.create_default_context(cafile=ca) if ca else True,
            timeout=policy.timeout_s,
            transport=transport,
            trust_env=False,
        )
        self.pending: dict[tuple, asyncio.Future[Answer | None]] = {}
        self.history = deque(maxlen=100)
        self.registry = CollectorRegistry()
        self.requests = Counter(
            "nexus_requests", "Completed chats", ["route", "cache"], registry=self.registry
        )
        self.cost = Counter(
            "nexus_cost_usd",
            "Estimated inference charges including completed swarm stages",
            ["route"],
            registry=self.registry,
        )
        self.duration = Histogram(
            "nexus_duration_seconds", "End-to-end duration", ["route"], registry=self.registry
        )
        self.errors = Counter("nexus_failures", "Failed chats", ["reason"], registry=self.registry)

    def plan(self, chat: Chat) -> Plan:
        o = chat.nexus
        task = classify(chat.messages[-1].content) if o.task == "auto" else o.task
        ctx = self.cortex.prepare(chat)
        if o.output_format == "integer":
            # Account for the instruction before checking route context and price.
            question = chat.messages[-1].content
            hint = "Answer with the number only."
            if not question.rstrip().endswith(hint):
                value = question + " " + hint
                if len(value) > 64000:
                    raise Rejected("insufficient prompt space for output format")
                last = Message(role="user", content=value)
                chat = chat.model_copy(update={"messages": [*chat.messages[:-1], last]})
        plans = []
        rows = []
        for r in self.policy.routes:
            if o.output_format != "text" and r.backend != "forge":
                continue
            if chat.model not in ("auto", r.name) or (o.local_only and r.backend == "cloud"):
                continue
            # Reserve enough room for both intermediate messages before scheduling review.
            extra = 0
            if o.swarm:
                extra = prompt_size(follow_up([], "x", "x")) - 5 + 2 * chat.max_tokens
            room = r.window - prompt_size(chat.messages) - chat.max_tokens - extra
            if room < 0:
                continue
            messages, sources, used = ctx.pack(chat, r, room)
            key = self.cache.key(chat, r.name, messages)
            hit, cache = self.cache.get(key)
            cached = Answer(hit.text, 0, 0, hit.finish) if hit else None
            prompt = prompt_size(messages)
            calls = 0 if hit else 3 if o.swarm else 1
            total = prompt * calls
            if o.swarm:
                total += extra + prompt_size(follow_up([], "x")) - 4 + chat.max_tokens
            estimate = price(r, total, calls * chat.max_tokens)
            delay = r.latency_ms * calls
            score = r.quality.get(task, r.quality["general"])
            loss = estimate + self.policy.latency_usd_per_s * delay / 1000
            rows.append((loss, score, estimate, delay))
            info = dict(
                route=r.name,
                backend=r.backend,
                task=task,
                output_format=o.output_format,
                quality_prior=score,
                estimated_usd=estimate,
                expected_ms=delay,
                context_before=ctx.raw_tokens,
                context_after=used,
                memory_keys=sources,
                cache=cache,
                calls=calls,
                estimated_input=total,
            )
            plans.append(Plan(r, messages, info, key, cached))
        selected = select(rows, o)
        if selected < 0:
            raise Rejected(
                "No route satisfies the model, format, locality, window, quality and estimated budget constraints"
            )
        return plans[selected]

    async def chat(self, chat: Chat) -> dict:
        start = time.perf_counter()
        try:
            plan = self.plan(chat)
        except Rejected:
            self.errors.labels("policy").inc()
            raise
        r = plan.route
        billed = []
        verification = "unverified"

        async def run(messages):
            # Reject unexpectedly long drafts before another potentially billable call.
            size = prompt_size(messages)
            prior = sum(price(r, a.prompt, a.completion) for a in billed)
            if size + chat.max_tokens > r.window or (
                chat.nexus.budget_usd is not None
                and prior + price(r, size, chat.max_tokens) > chat.nexus.budget_usd
            ):
                raise BackendError("intermediate response exceeds planned limits")
            a = await complete(self.client, r, messages, chat)
            billed.append(a)
            self.cost.labels(r.name).inc(price(r, a.prompt, a.completion))
            return format_integer(a) if chat.nexus.output_format == "integer" else a

        async def shared_completion():
            # Only exact matches for deterministic, cache-enabled requests share work.
            # A memory write separates old and new workspaces even if the prompt is unchanged.
            generation = self.cortex.writes
            key = (generation, plan.key)
            if key in self.pending:
                result = await asyncio.shield(self.pending[key])
                if result is None:
                    raise BackendError("shared generation failed")
                plan.info.update(cache="coalesced", calls=0)
                return result
            future = asyncio.get_running_loop().create_future()
            self.pending[key] = future
            result = None
            try:
                result = await run(plan.messages)
                if self.cortex.writes == generation:
                    self.cache.put(plan.key, result.text, result.finish)
                return result
            finally:
                self.pending.pop(key)
                future.set_result(result)

        try:
            answer = plan.cached
            if not answer and plan.key is not None:
                answer = await shared_completion()
            if not answer:
                answer = await run(plan.messages)
                if chat.nexus.swarm:
                    if not answer.text:
                        raise BackendError("empty draft")
                    review = await run(follow_up(plan.messages, answer.text))
                    if not review.text:
                        raise BackendError("empty review")
                    answer = await run(follow_up(plan.messages, answer.text, review.text))
                    answer, verification = verify_review(chat, answer)
        except BackendError:
            self.errors.labels("backend").inc()
            raise
        elapsed = time.perf_counter() - start
        self.duration.labels(r.name).observe(elapsed)
        self.requests.labels(r.name, plan.info["cache"]).inc()
        p = sum(x.prompt for x in billed)
        a = sum(x.completion for x in billed)
        usage = dict(prompt_tokens=p, completion_tokens=a, total_tokens=p + a)
        uid = "chatcmpl-" + uuid.uuid4().hex
        now = int(time.time())
        info = dict(
            **plan.info,
            verification=verification,
            cost_usd=price(r, p, a),
            usage_estimated=any(x.estimated for x in billed),
            elapsed_ms=round(elapsed * 1000, 3),
        )
        self.history.appendleft(
            dict(
                id=uid,
                created=now,
                **usage,
                **{k: v for k, v in info.items() if k != "memory_keys"},
            )
        )
        return dict(
            id=uid,
            object="chat.completion",
            created=now,
            model=r.name,
            usage=usage,
            nexus=info,
            choices=[
                dict(
                    index=0,
                    message=dict(role="assistant", content=answer.text),
                    finish_reason=answer.finish,
                )
            ],
        )
