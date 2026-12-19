# Running NEXUS

## Local service

Run `nexus serve` in the active environment. It binds to 127.0.0.1:8000. Use a single HTTP worker. The optional CLI bridges are separate HTTP clients. The React bundle is served from the Python package when built, including in the release wheel and Docker image. During development, run `npm --prefix dashboard run dev` with the gateway on port 8000 for a Vite proxy.

| Variable | Purpose |
| --- | --- |
| NEXUS_CONFIG | Operator policy file. Defaults to the bundled offline demo |
| NEXUS_API_KEY | Shared Bearer key. Required with a live backend |
| NEXUS_STATE | ChronoWeave directory. Omit for transient memory |
| NEXUS_URL | HTTP base for SDK and bridges, without the /v1 suffix |
| NEXUS_CA_FILE | Optional PEM trust bundle for upstream HTTPS. Replaces the default roots for all routes |
| NEXUS_MODELS | Directory of trusted local checkpoints, one subdirectory per model ID |
| NEXUS_DEVICE | auto, cpu or cuda for FORGE |
| NEXUS_SELECTOR | Absolute path to a trusted Rust selection library |
| NEXUS_SIMILARITY | Absolute path to a trusted CPU or CUDA similarity library |

## Native extensions on Linux

```bash
scripts/native.sh
export NEXUS_SELECTOR="$PWD/build/libselect.so"
export NEXUS_SIMILARITY="$PWD/build/libsim.so"
pytest -q
```

With a compatible NVIDIA driver, CUDA toolkit and C++ host compiler, use `CUDA=1 scripts/native.sh`, set `NEXUS_SIMILARITY="$PWD/build/libsim_cuda.so"` and repeat the tests. The optional CUDA kernel computes dot products for context and cache matching. Small batches can be slower on the GPU. PyTorch generation uses its own device selection and requires a suitable PyTorch build. The one-checkpoint worker serializes inference and uses float32 on CPU, and bfloat16 or float16 on CUDA. It enables the generation KV cache and estimates its memory for decoder models before generation. Loading weights or allocating temporary buffers can still exhaust memory. Automatic quantization, cross-device sharding and speculative decoding are outside the current scope.

## Compose

The Compose file starts a loopback-only demo gateway with a named state volume, a Prometheus scrape every five seconds and a provisioned Grafana dashboard. Ports are 8000, 9090 and 3000. No external provider is enabled. Grafana allows anonymous viewing. Generate requests to populate the charts. Metrics reset on process restart. Run `docker compose down` to stop without dropping the volume.

The image includes Rust and CPU similarity libraries, HTTP adapters, gRPC and MCP tooling. To use live HTTP models, mount a reviewed policy file read-only, inject the keys as runtime secrets, set `NEXUS_CONFIG`, and configure Prometheus Bearer credentials using a mounted credentials file. A local provider running on the host needs a reachable address from inside the container. Store credentials separately from the repository. Use a reverse proxy for TLS, authentication, rate limiting, payload limits and timeouts.

## Kubernetes example

The example uses a single replica, a Recreate strategy, a private ClusterIP, a persistent volume claim and a secret called `nexus-auth`. It starts the demo policy behind authentication. The cluster needs a default storage class. Build and load the local image into a disposable kind cluster, or change the manifest to an image accessible in your registry.

```bash
docker build -t nexus-ai:1.0.0-rc.2 .
kind load docker-image nexus-ai:1.0.0-rc.2
# In the intended namespace, supply a fresh workspace key in NEXUS_API_KEY
printf '%s' "${NEXUS_API_KEY:?Set a gateway key first}" | kubectl create secret generic nexus-auth --from-file=token=/dev/stdin
kubectl apply -f deploy/kubernetes.yaml
kubectl rollout status deployment/nexus
kubectl port-forward service/nexus 8000:8000
```

For a live service, mount the policy and inject upstream credentials separately. Back up the memory volume, restrict access to secrets and test recovery before relying on persistence. The CI workflow runs Compose. The acceptance workflow also deploys the manifest to an ephemeral kind cluster, writes a memory entry, replaces the pod and checks that the new pod retrieves it.

## Acceptance tests

The [acceptance workflow](../.github/workflows/acceptance.yml) runs manually and for release tags. It has read-only repository permissions and three independent jobs.

1. `scripts/acceptance/cluster.sh` builds the image, downloads a checksum-pinned kind binary, creates an isolated kubeconfig and cluster, and deletes that cluster after the checks. Run with Docker, kubectl, curl and OpenSSL on Linux x86_64.
2. `scripts/acceptance/provider.sh` starts a separate llama.cpp process with a pinned [Q8 checkpoint](https://huggingface.co/bartowski/SmolLM2-135M-Instruct-GGUF/tree/09816acd5d99df7be770d85ea30822623dab342c), temporary TLS credentials and a generated API token. It checks trust rejection, locality, bearer authentication, real generation and cost accounting on the HTTP cloud adapter. The test runs on loopback and uses no commercial keys or actual provider invoices.
3. `python scripts/acceptance/console.py` drives Chromium against the built console and a local PyTorch checkpoint. See the workflow for browser setup. It also runs the full Python suite with native backends before the browser check.

These jobs create temporary test environments. They do not expose a public inference endpoint or deploy into an existing production namespace.
