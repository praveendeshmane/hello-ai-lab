set -euo pipefail
export IMAGE=$(cat image)
bash node.sh
k(){ k3s kubectl -n hello-ai-a "$@"; }
k apply -f access.yaml
secret(){
  if [ -z "$(k get secret "$1" --ignore-not-found -o name)" ]; then
    name=$1
    shift
    dir=$(mktemp -d)
    for key in "$@"; do openssl rand -hex 32 | tr -d '\n' > "$dir/$key"; done
    k create secret generic "$name" --from-file="$dir"
    rm -rf "$dir"
  fi
}
secret phase-keys reader admin
secret ext-docs password
secret ext-metrics token
secret ext-grafana password
k create configmap ext-guard --from-file=guard.py --dry-run=client -o yaml | k apply -f -
k apply -f api.yaml
k rollout restart deploy/hello-ai
k rollout status deploy/hello-ai --timeout=600s
bash tunnel.sh
python3 monitor.py | k apply -f -
for svc in prometheus grafana; do k rollout status deploy/$svc --timeout=420s; done
bash forward.sh prometheus 19090 9090
bash forward.sh grafana 13000 3000
python3 verify.py
