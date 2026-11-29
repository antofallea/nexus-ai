#!/usr/bin/env bash
# Independent OpenAI-compatible provider on a disposable Linux x86_64 runner.
set -euo pipefail
tmp=$(mktemp -d)
pid=
cleanup() {
  if [[ -n "$pid" ]]; then kill "$pid" 2>/dev/null || true; wait "$pid" || true; fi
  rm -r -- "$tmp"
}
trap cleanup EXIT
curl -fsSL --retry 3 -o "$tmp/server.tar.gz" https://github.com/ggml-org/llama.cpp/releases/download/b13502/llama-b13502-bin-ubuntu-x64.tar.gz
echo "fc10d9e6e9af5306287d5a97d2f001302b5391273f51c87b44b6e03b77a841ca  $tmp/server.tar.gz" | sha256sum -c -
tar -xzf "$tmp/server.tar.gz" --strip-components=1 -C "$tmp"
curl -fsSL --retry 3 -o "$tmp/smol.gguf" https://huggingface.co/bartowski/SmolLM2-135M-Instruct-GGUF/resolve/09816acd5d99df7be770d85ea30822623dab342c/SmolLM2-135M-Instruct-Q8_0.gguf
echo "5a1395716f7913741cc51d98581b9b1228d80987a9f7d3664106742eb06bba83  $tmp/smol.gguf" | sha256sum -c -
openssl req -x509 -newkey rsa:2048 -nodes -days 1 -subj '/CN=localhost' \
   -addext "subjectAltName=IP:127.0.0.1" -keyout "$tmp/server.key" -out "$tmp/server.crt" 2>/dev/null
openssl rand -hex 32 > "$tmp/token"
"$tmp/llama-server" --model "$tmp/smol.gguf" --alias smol --port 18519 --host 127.0.0.1 \
    --ssl-key-file "$tmp/server.key" --ssl-cert-file "$tmp/server.crt" --api-key-file "$tmp/token" \
    --ctx-size 2048 --threads 2 --parallel 1 > "$tmp/server.log" 2>&1 &
pid=$!
for i in {1..60}; do
  if ! kill -0 "$pid"; then tail -30 "$tmp/server.log"; exit 1; fi
  if curl -fs --cacert "$tmp/server.crt" https://127.0.0.1:18519/health >/dev/null; then break; fi
  sleep 1
done
NEXUS_CA_FILE="$tmp/server.crt" TEST_LLAMA_KEY="$(cat "$tmp/token")" python scripts/acceptance/provider.py
