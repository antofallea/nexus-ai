#!/usr/bin/env bash
# Use a fresh cluster, kubeconfig and secret. Never touch the operator's current cluster.
set -euo pipefail
tmp=$(mktemp -d)
export KUBECONFIG="$tmp/kubeconfig"
cluster="nexus-${RANDOM}-$$"
created=0
cleanup() {
  if [[ "$created" == 1 ]]; then
    "$tmp/kind" delete cluster --name "$cluster"
  fi
  rm -r -- "$tmp"
}
trap cleanup EXIT
curl -fsSL --retry 3 https://github.com/kubernetes-sigs/kind/releases/download/v0.33.0/kind-linux-amd64 -o "$tmp/kind"
echo "aee6151561422756b764a4ae28e7f44cda5af5a9eead3cc9985112b1de8d8e0d  $tmp/kind" | sha256sum -c -
chmod +x "$tmp/kind"
image=$(awk '$1=="image:" {print $2}' deploy/kubernetes.yaml)
docker build -t "$image" .
"$tmp/kind" create cluster --name "$cluster" --wait 120s
created=1
"$tmp/kind" load docker-image "$image" --name "$cluster"
kubectl cluster-info
openssl rand -hex 32 | tr -d '\n' >"$tmp/token"
kubectl create secret generic nexus-auth --from-file=token="$tmp/token"
kubectl apply -f deploy/kubernetes.yaml
kubectl rollout status deployment/nexus --timeout=180s
kubectl get pvc nexus-state
before=$(kubectl get pod -l app=nexus -o jsonpath='{.items[0].metadata.uid}')
kubectl exec -i deploy/nexus -- python - write < scripts/acceptance/probe.py
kubectl rollout restart deployment/nexus
kubectl rollout status deployment/nexus --timeout=180s
after=$(kubectl get pod -l app=nexus -o jsonpath='{.items[0].metadata.uid}')
test "$before" != "$after"
kubectl exec -i deploy/nexus -- python - recover < scripts/acceptance/probe.py
