#!/bin/bash
set -Eeuo pipefail
umask 077
export PATH=/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
ns=hello-ai-a
k() { k3s kubectl -n "$ns" "$@"; }
fail() { echo "Failed at node.sh line $1"; k get pods -o wide || true; k get events --sort-by=.lastTimestamp | tail -12 || true; }
trap 'fail $LINENO' ERR
retry() { for attempt in 1 2 3 4 5; do if "$@"; then return 0; fi; sleep 10; done; return 1; }
echo 'A8 - K3s'
test "$(uname -m)" = x86_64
test "$(df -Pk / | awk 'NR==2{print $4}')" -gt 6291456
if ! command -v k3s >/dev/null; then
  curl -fsSL --proto '=https' --proto-redir '=https' https://get.k3s.io -o install.sh
  INSTALL_K3S_CHANNEL=stable sh install.sh server --disable traefik --disable servicelb --disable metrics-server --secrets-encryption --write-kubeconfig-mode 600
fi
node_exists() { test -n "$(k3s kubectl get nodes -o name)"; }
retry node_exists
k3s kubectl wait --for=condition=Ready node --all --timeout=240s
retry k3s kubectl -n kube-system get deployment coredns local-path-provisioner
k3s kubectl -n kube-system rollout status deployment/coredns --timeout=300s
k3s kubectl -n kube-system rollout status deployment/local-path-provisioner --timeout=300s
k3s kubectl apply -f namespace.yaml
echo 'A9 - private registry access via node IAM role'
if ! command -v aws >/dev/null; then
  curl -fsSL https://awscli.amazonaws.com/awscli-exe-linux-x86_64.zip -o aws.zip
  python3 - <<'PY'
from zipfile import ZipFile
import os
with ZipFile('aws.zip') as z:
    z.extractall()
    for x in z.infolist():
        if x.external_attr>>16 & 0o111: os.chmod(x.filename,0o755)
PY
  ./aws/install
fi
login() {
  aws ecr get-authorization-token --region ap-south-1 --output json |
  python3 -c 'import json,sys,base64
x=json.load(sys.stdin)["authorizationData"][0]
reg=x["proxyEndpoint"].split("//")[-1]
assert reg==sys.argv[1]
auth=json.dumps({"auths":{reg:{"auth":x["authorizationToken"]}}})
print(json.dumps({"apiVersion":"v1","kind":"Secret","metadata":{"name":"ecr-pull"},"type":"kubernetes.io/dockerconfigjson","data":{".dockerconfigjson":base64.b64encode(auth.encode()).decode()}}))' "${IMAGE%%/*}" |
  k apply --server-side --field-manager=phase-a -f -
}
retry login
echo 'A10 - databases'
existing=$(k get secret postgres-db mongo-db api-db --ignore-not-found -o name | wc -l)
if [[ $existing == 0 ]]; then
  test -z "$(k get pvc postgres-data mongo-data --ignore-not-found -o name)"
  python3 - <<'PY' | k create -f -
import json,secrets
pg,mg,p,m=[secrets.token_hex(24) for _ in range(4)]
items={"postgres-db":{"POSTGRES_PASSWORD":pg,"APP_PASSWORD":p},"mongo-db":{"MONGO_PASSWORD":mg,"APP_PASSWORD":m},"api-db":{"POSTGRES_DSN":f"postgresql://ragapp:{p}@postgres:5432/hello_ai","MONGO_URI":f"mongodb://ragapp:{m}@mongo:27017/hello_ai?authSource=hello_ai"}}
print(json.dumps({"apiVersion":"v1","kind":"List","items":[{"apiVersion":"v1","kind":"Secret","metadata":{"name":k},"stringData":v} for k,v in items.items()]}))
PY
else
  test "$existing" = 3
fi
k apply -f db.yaml
for name in postgres mongo; do k rollout status deployment/$name --timeout=600s; done
echo 'A11 - Ollama and models'
k apply -f ollama.yaml
k rollout status deployment/ollama --timeout=900s
for name in nomic-embed-text:v1.5 qwen3:1.7b; do
  if ! k exec deployment/ollama -- ollama show "$name" >/dev/null 2>&1; then
    k exec deployment/ollama -- ollama pull "$name" >pull.log 2>&1 || { tail -c 400 pull.log; exit 1; }
  fi
done
k exec deployment/ollama -- ollama list
echo 'A12 - API and smoke test'
retry login
sed "s|IMAGE_URI|$IMAGE|" api.yaml | k apply -f -
k rollout status deployment/hello-ai --timeout=600s
k get pods,svc,pvc
k exec -i deployment/hello-ai -- python - <smoke.py
