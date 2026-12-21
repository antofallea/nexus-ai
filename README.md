# NEXUS AI

<p align="left">
  <a href="https://github.com/antofallea/nexus-ai/actions/workflows/ci.yml">
    <img src="https://img.shields.io/github/actions/workflow/status/antofallea/nexus-ai/ci.yml?style=for-the-badge&label=CI&logo=githubactions" alt="CI" />
  </a>
  <a href="https://github.com/antofallea/nexus-ai/actions/workflows/acceptance.yml">
    <img src="https://img.shields.io/github/actions/workflow/status/antofallea/nexus-ai/acceptance.yml?style=for-the-badge&label=Acceptance&logo=githubactions" alt="Acceptance" />
  </a>
  <img src="https://img.shields.io/badge/Python-3.11+-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python 3.11+" />
  <img src="https://img.shields.io/badge/Rust_%2F_C%2B%2B17-Optional_FFI_Kernels-f59e0b?style=for-the-badge&logo=rust&logoColor=black" alt="Optional Rust and C++17 FFI Kernels" />
  <img src="https://img.shields.io/badge/MCP-Stdio_Server-7c3aed?style=for-the-badge" alt="MCP Server" />
  <a href="https://github.com/antofallea/nexus-ai/releases">
    <img src="https://img.shields.io/github/v/release/antofallea/nexus-ai?include_prereleases&style=for-the-badge&color=0ea5e9" alt="Latest Release" />
  </a>
  <img src="https://img.shields.io/badge/License-MIT-22c55e?style=for-the-badge" alt="MIT License" />
</p>

[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-antofallea-nexus-ai-080f4e0b/badge.svg)](https://www.tensorblock.co/mcp/servers/github-antofallea-nexus-ai-080f4e0b)

<p align="left">
  <a href="https://github.com/TensorBlock/awesome-mcp-servers/pull/11152">
    <img src="https://img.shields.io/badge/Listed_In-TensorBlock_Awesome_MCP-7c3aed?style=flat-square&logo=awesomelists&logoColor=white" alt="TensorBlock awesome-mcp-servers" />
  </a>
  <a href="https://github.com/abordage/awesome-mcp/pull/476">
    <img src="https://img.shields.io/badge/Listed_In-abordage_Awesome_MCP-0ea5e9?style=flat-square&logo=awesomelists&logoColor=white" alt="abordage awesome-mcp" />
  </a>
  <a href="https://github.com/AIAnytime/Awesome-MCP-Servers/pull/1311">
    <img src="https://img.shields.io/badge/Listed_In-AIAnytime_Awesome_MCP-00c835?style=flat-square&logo=awesomelists&logoColor=white" alt="AIAnytime Awesome-MCP-Servers" />
  </a>
  <a href="https://github.com/Sagargupta16/awesome-mcp-servers/pull/1419">
    <img src="https://img.shields.io/badge/Listed_In-Sagargupta16_Awesome_MCP-10b981?style=flat-square&logo=awesomelists&logoColor=white" alt="Sagargupta16 awesome-mcp-servers" />
  </a>
</p>

**Choose a model and a context budget before spending tokens.** NEXUS compares inference routes on predicted cost, latency, quality and locality. A preflight request explains the choice without invoking a model. An infeasible request returns a rejection.

[Italiano](docs/italiano.md) · [API and SDK](docs/gateway.md) · [Deployment](docs/deploy.md) · [BenchLab](benchmarks/README.md) · [CPU report](paper/nexus-ai.pdf) · [GPU report](paper/validation.pdf)

![NEXUS AI local console with a routing diagram, cost estimate, response and cache outcomes](docs/console.png)

## Run the offline demo

With Docker Compose, start the gateway, built-in dashboard and monitoring stack.

```bash
git clone https://github.com/antofallea/nexus-ai.git
cd nexus-ai
docker compose up --build -d
```

Open [the console](http://127.0.0.1:8000), [API explorer](http://127.0.0.1:8000/docs), [Grafana](http://127.0.0.1:3000) or [Prometheus](http://127.0.0.1:9090). Use `docker compose down` to stop. Building fetches dependencies. Once running, the demo evaluates integer arithmetic and echoes other prompts, with simulated model prices. No cloud key or model download is needed.

For a Python-only installation, use Python 3.11+ and Git. The dashboard build requires Node 24 and npm. Skip the npm steps for API-only use or install the [release wheel](https://github.com/antofallea/nexus-ai/releases) with the dashboard bundled.

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -c constraints.txt -e '.[rpc]'
npm --prefix dashboard ci
npm --prefix dashboard run build
nexus serve
```

Try a preflight. Change the path to `/v1/chat/completions` to execute it.

```bash
curl -sS http://127.0.0.1:8000/v1/plan -H 'Content-Type: application/json' \
  -d '{"messages":[{"role":"user","content":"27 * 14"}],"nexus":{"quality":0.8,"local_only":true}}'
```

## Run a real model on CPU

In the Python environment above, install the optional FORGE backend. On Linux CPU the following fetches [SmolLM2-135M-Instruct](https://huggingface.co/HuggingFaceTB/SmolLM2-135M-Instruct) at a pinned revision and verifies its files. Stop any previous server on port 8000 first.

```bash
python -m pip install --index-url https://download.pytorch.org/whl/cpu 'torch==2.10.0+cpu'
python -m pip install -c constraints.txt -e '.[forge]' 'transformers==4.57.6'
export NEXUS_MODELS="$PWD/models" NEXUS_DEVICE=cpu OMP_NUM_THREADS=4
python scripts/fetch_smol.py
export NEXUS_CONFIG=configs/forge.toml NEXUS_STATE="$PWD/state"
export NEXUS_API_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
nexus serve
```

Supply the gateway key in the console or via a Bearer header. Keep it private. [Provider configuration](docs/gateway.md) covers local HTTP servers and opt-in cloud integration. The base Docker image uses HTTP providers and omits PyTorch.

## What runs on each request

| Component | Responsibility |
| --- | --- |
| Gateway | FastAPI chat completions for text, a Python client, optional gRPC and MCP adapters |
| CORTEX | Explicit [ChronoWeave](https://github.com/antofallea/ChronoWeave) evidence retrieval, duplicate removal and ranked excerpt packing |
| Router | Constrained minimum-cost route selection in Python with an optional native Rust FFI kernel (`native/select.rs`) and per-task calibration |
| FORGE | Local PyTorch generation, one resident checkpoint, KV cache estimation and a CUDA memory precheck |
| SWARM | Optional draft, critique and revision on the chosen model with narrow arithmetic verification |
| BenchLab | Fit route scores, compare fixed context policies, replay measurements and report rejected requests |

## MCP server (stdio)

NEXUS AI ships with a **stdio Model Context Protocol (MCP) server** (`nexus mcp`) that exposes budget-aware preflight planning, routed inference, and ChronoWeave memory writes to Claude Desktop, Cursor, Windsurf, Codex, and other stdio MCP clients.

Install with the `rpc` extra and start the local HTTP gateway (`nexus serve`):

```bash
python -m pip install -c constraints.txt -e '.[rpc]'
nexus serve
```

**Exposed MCP tools:**

- `plan` — preflight route, cost, latency, and token budget estimation without invoking a model (`prompt`, `quality=0.75`, `local_only=true`).
- `chat` — execute routed inference (`prompt`, `quality=0.75`, `local_only=true`, `memory=false`).
- `remember` — write explicit evidence to the workspace's ChronoWeave store (`key`, `text`, `source`; treat memory writes as privileged actions).

**MCP client configuration (`mcpServers`):**

```json
{
  "mcpServers": {
    "nexus-ai": {
      "command": "/path/to/.venv/bin/nexus",
      "args": ["mcp"],
      "env": {
        "NEXUS_URL": "http://127.0.0.1:8000",
        "NEXUS_API_KEY": ""
      }
    }
  }
}
```

Or invoke directly via `python -m nexus_ai.cli mcp`. Set `NEXUS_API_KEY` when targeting an authenticated gateway; leave unset for the local offline demo. See [Gateway and integrations](docs/gateway.md#optional-bridges) for details.

## GPU validation and simultaneous requests

On an RTX 4050 Laptop GPU, the automatic policy used **31,313 tokens** on 256 synthetic prompts, compared with 77,869 for expanded context. Numeric scoring favored the compact route.

| Route | Correct number | Median elapsed | Total tokens |
| --- | ---: | ---: | ---: |
| Expanded | 210/256 | 123.71 ms | 77,869 |
| Compact | 220/256 | 121.26 ms | 48,319 |
| Automatic | 214/256 | 120.76 ms | 31,313 |

The three text routes scored zero strict number-only replies. A grammar-only trial enforced syntax but answered just 16/256 correctly. On **128 fresh questions** with a larger output cap, the optional integer formatter produced 110 exact answers. The other 18 contained arithmetic mistakes.

When 16 identical HTTP requests arrived together, the exact cache allowed one in-flight generation to serve the group. Across 16 groups this reduced model calls from 256 to 16. Unique requests cannot obtain this reduction.

[GPU results and failure analysis](paper/validation.md) · [Raw data and reproduction](benchmarks/README.md#gpu-validation-in-rc2) · [Kubernetes, browser and HTTPS acceptance tests](.github/workflows/acceptance.yml)

## CPU pilot

In a fresh replication on **32 synthetic questions**, every strategy used the same 135M model on CPU. The adaptive route chose no context for 16 additions and compact context for 16 lookups.

| Strategy | Actual total tokens | Median elapsed | Correct number | Number only |
| --- | ---: | ---: | ---: | ---: |
| Expanded context | 9,712 | 370.63 ms | 28/32 | 0/32 |
| Compact context | 6,032 | 292.35 ms | 27/32 | 0/32 |
| Adaptive, floor 0.50 | 3,909 | 268.71 ms | 26/32 | 0/32 |

Adaptive routing used **59.8% fewer tokens** than expanded context and lost two correct answers. Every strategy failed the strict format check. These numbers characterize a small controlled workload. These data do not establish cloud savings, energy savings, general model quality or production throughput.

[Inspect all 96 fresh outputs](benchmarks/replication/raw.json) · [Reproduce the study](benchmarks/README.md) · [Read the limitations](paper/report.md)

## Development

```bash
python -m pip install -c constraints.txt -e '.[dev,rpc]'
ruff check . && ruff format --check .
pytest -q
# Optional Linux native path with rustc and a C++17 compiler
scripts/native.sh
NEXUS_SELECTOR="$PWD/build/libselect.so" NEXUS_SIMILARITY="$PWD/build/libsim.so" pytest -q
```

The gateway is designed for **one trusted workspace per process**. Configure TLS, access controls and upstream spending limits before connecting a real provider. Price, latency, quality and token projections can be wrong. [Security and scope](SECURITY.md) · [MIT license](LICENSE)
