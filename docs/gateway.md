# Gateway and integrations

## Providers

Use `NEXUS_CONFIG` to load a TOML or JSON policy. The default [demo](../src/nexus_ai/demo.toml) cannot mix with live providers. [FORGE](../configs/forge.toml) keeps one checkpoint resident and serves it at different context budgets. [Hybrid](../configs/hybrid.toml) illustrates a local HTTP provider and a cloud provider.

Copy the hybrid file to `configs/site.local.toml`, which Git ignores. Replace example model IDs, prices in USD per million tokens, expected latency and quality scores. Set `NEXUS_API_KEY` for inbound access and `UPSTREAM_API_KEY` separately for the cloud route using a secret manager. Set `NEXUS_CONFIG=configs/site.local.toml` before starting. Ensure the upstream implements non-streaming Chat Completions with text messages, `max_tokens` and `temperature`. URLs end at the API base, such as `/v1`. The client appends `/chat/completions` and does not follow redirects.

**Cloud routing is possible whenever the operator enables a cloud route and the caller omits local_only.** An operator wanting strict local processing should omit cloud routes and restrict network egress. The server trusts the configured backend label. There is no automatic cloud retry after a provider failure.

## Python client

The client reads `NEXUS_URL` (default `http://127.0.0.1:8000`) and `NEXUS_API_KEY`. Run with a trusted workspace and a live backend for meaningful language responses.

```python
from nexus_ai.sdk import Nexus

with Nexus() as gateway:
    gateway.remember("rome", "The station code for Rome is 7391.", "schedule")
    question = "What is the station code for Rome?"
    print(gateway.plan(question, memory=True, local_only=True))
    result = gateway.chat(question, memory=True, local_only=True, max_tokens=24)
    print(result["choices"][0]["message"]["content"], result["nexus"])
```

An OpenAI Python client can target the same API. Install `openai` separately. The client can retry by default, so disable retries for this example.

```python
import os
from openai import OpenAI

with OpenAI(
    base_url="http://127.0.0.1:8000/v1", api_key=os.environ["NEXUS_API_KEY"], max_retries=0
) as client:
    print(
        client.chat.completions.create(
            model="auto",
            messages=[{"role": "user", "content": "What is the capital of Italy?"}],
            max_tokens=32,
            extra_body={"nexus": {"local_only": True}},
        )
        .choices[0]
        .message.content
    )
```

## HTTP surface

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/healthz` | Liveness only. No provider call |
| GET | `/v1/models` | Configured route names and auto |
| POST | `/v1/plan` | Preview the selected plan and expected usage |
| POST | `/v1/chat/completions` | Execute a plan and return choices, usage and diagnostics |
| POST | `/v1/memory` | Store key, text, source, optional support and contradiction |
| GET | `/v1/activity` | Route names and 100 most recent successful calls without prompt or response text |
| GET | `/metrics` | Prometheus exposition for this process |

Interactive schemas are at `/docs`. Except for liveness, these endpoints require `Authorization: Bearer <gateway key>` when a key is set. Only demo policies permit anonymous use. Unknown request fields, unsupported capabilities or infeasible constraints return 422. Provider errors return 502. A failed review can incur upstream costs for prior stages.

The chat subset accepts 1–128 text messages with roles `system`, `user` and `assistant`. End with a user message. The default `model` is `auto`. An explicit name pins the route while retaining constraints. The default output cap is 128 (maximum 4096) per call. Temperature defaults to zero. Streaming, multimodal inputs, tool calls and the Responses API are outside this release.

| Field under nexus | Default | Behavior |
| --- | --- | --- |
| task | auto | Heuristic on the last message or explicit general, code, math, lookup |
| quality | 0.75 | Minimum configured score in [0,1] |
| budget_usd | unset | Upper limit on the preflight price estimate |
| latency_ms | unset | Upper limit on the predicted duration, separate from the provider timeout |
| local_only | false | Excludes cloud routes. The console and MCP default to true |
| context | [] | Up to 64 optional excerpts, ranked and packed as reference data |
| memory | false | Retrieve evidence from the shared ChronoWeave instance |
| cache | off | off, exact or semantic. Console starts in exact mode |
| swarm | false | Three sequential calls with separate roles on one selected model |
| output_format | text | Use integer for strict numeric answers on FORGE |

## Interpreting a decision

A route includes the model, permitted context size and maximum memory count. The planner ranks eligible routes by estimated USD plus a latency price (default 0.0001 USD per second). Ties prefer the first configured route. Fit empirical scores with [BenchLab](../benchmarks/README.md). Never interpret a score of 0.80 as a promised 80% chance of correctness for this request.

Preflight uses an offline proxy of one token per three UTF-8 bytes rounded up, plus message framing. Provider usage overrides that proxy after a call when available. `usage_estimated` flags estimated counts. `cost_usd` applies configured rates to these counts, including intermediate calls. Cached requests report no new model tokens. Cache entries expire after 120 seconds by default and the process holds at most 256. The original conversation, packed references, route, cache mode and output cap scope reuse. Nonzero temperature and review disable caching. Semantic mode only handles a few English paraphrases using a normalized intent prefix, matching remaining lexical tokens and a hashed similarity threshold. This deliberately limited matcher may still be wrong.

Memory uses 512-dimensional feature hashing and ChronoWeave's flat backend. Upserting a key updates its payload and adds source evidence. Use separate keys for distinct claims. Only explicit writes are stored. Set `NEXUS_STATE` to a private directory for durable storage. The optional excerpt header and JSON quoting count toward `context_after`, so a single small excerpt can grow. Unrelated or oversized excerpts may be omitted. Inspect `memory_keys` to see which memories fit.

SWARM reserves prompt and output space for draft, critique and revision. The intermediate outputs remain private to this flow. `nexus.verification` reports `unverified` by default. For standalone two-integer addition, subtraction and multiplication with no memory, extra context or conversation, a calculator can confirm or replace the reviewed answer. An override is explicitly labeled `calculator_override` and the original usage is preserved. No general correctness guarantee is available.

## Optional bridges

Install `.[rpc]`, start the HTTP gateway and export the same key and URL to each bridge. Each process talks to that gateway, so it shares the same cache, metrics and memory.

- `nexus mcp` runs an MCP stdio server with `plan`, `chat`, `remember`. Configure the absolute executable path and argument `mcp` in your MCP client. Treat memory writes as privileged actions.
- `nexus grpc --port 50051` listens on 127.0.0.1 and requires a gateway key. [The service definition](../src/nexus_ai/nexus.proto) wraps HTTP JSON strings in protobuf StringValue. Pass authorization metadata. Use a protected tunnel outside loopback.

```python
import grpc, json, os
from google.protobuf.wrappers_pb2 import StringValue

with grpc.insecure_channel("127.0.0.1:50051") as channel:
    plan = channel.unary_unary(
        "/nexus.v1.Gateway/Plan",
        request_serializer=StringValue.SerializeToString,
        response_deserializer=StringValue.FromString,
    )
    body = {"messages": [{"role": "user", "content": "3+3"}], "nexus": {"local_only": True}}
    result = plan(
        StringValue(value=json.dumps(body)),
        timeout=5,
        metadata=(("authorization", "Bearer " + os.environ["NEXUS_API_KEY"]),),
    )
    print(json.loads(result.value))
```

## Numeric answers and concurrent requests

The optional `nexus.output_format` defaults to `text`. The console offers **Integer only** when FORGE is available. The equivalent SDK call is `gateway.chat("What is 4 + 3?", output_format="integer", local_only=True)`. The only guarantee for successful formatting is syntax. The model can produce a wrong number.

- `integer` adds a short format instruction before retrieval, pricing and inference unless the same instruction is already present. The gateway recognizes an integer, a simple equation or a narrow English sentence with one final integer. Truncated or ambiguous generations return 502 and are not cached. They still consume model resources. The formatter uses no answer key and does no calculation.
- `integer_grammar` is an experimental ablation in BenchLab. It restricts token generation directly. It produced only 16 correct answers in 256 automatic trials. Avoid using it as a quality shortcut.
- Both numeric modes require FORGE and are incompatible with SWARM. An unsupported request returns 422.

With caching enabled, identical simultaneous zero-temperature requests on the same route can share one generation. Each caller gets its own request ID. The leader records model usage. Followers report `cache=coalesced`, zero additional tokens and zero calls. Their preflight estimates still reflect the original plan. A cancelled follower cannot cancel the underlying request. A failed leader releases all followers with an error and there is no automatic retry. A memory write separates pending work across revisions. Generated outputs ending at the token cap can be shared in flight but never enter the in-memory TTL cache.
