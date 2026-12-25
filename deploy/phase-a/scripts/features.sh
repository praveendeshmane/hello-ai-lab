set -euo pipefail
umask 077
cd /var/lib/hello-extended
k(){ k3s kubectl -n hello-ai-a "$@"; }
case "${1:-}" in
tls)
  if [ ! -f localhost.crt ]; then
    openssl req -x509 -newkey rsa:2048 -nodes -days 7 -subj /CN=localhost -addext 'subjectAltName=DNS:localhost,IP:127.0.0.1' -out localhost.crt -keyout localhost.key
  fi
  k create secret tls ext-cert --cert=localhost.crt --key=localhost.key --dry-run=client -o yaml | k apply --server-side -f -
  k patch deployment hello-ai --type=strategic --patch-file=tls.yaml
  bash forward.sh hello-ai 18443 8443 deployment
  openssl x509 -in localhost.crt -noout -fingerprint -sha256
  ;;
openai)
  read -rsp 'OpenAI key (paid and external): ' key
  test -n "$key"
  f=$(mktemp)
  trap 'rm -f "$f"' EXIT
  printf %s "$key" >"$f"
  k create secret generic ext-openai --from-file=OPENAI_API_KEY="$f" --dry-run=client -o yaml | k apply --server-side -f -
  unset key
  k apply -f external.yaml
  k set env deployment/hello-ai --containers=api --from=secret/ext-openai
  k set env deployment/hello-ai --containers=api ENABLE_OPENAI=true OPENAI_MODEL="${2:?supply model}"
  ;;
off)
  k set env deployment/hello-ai --containers=api ENABLE_OPENAI=false OPENAI_API_KEY- OPENAI_MODEL-
  k delete networkpolicy ext-external --ignore-not-found
  k delete secret ext-openai --ignore-not-found
  ;;
scale) k apply -f hpa.yaml; exit;;
single) k delete hpa hello-ai --ignore-not-found; k scale deployment hello-ai --replicas=1;;
restart) k rollout restart deployment/hello-ai;;
*) exit 2;;
esac
k rollout status deployment/hello-ai --timeout=420s
systemctl restart hello-ai-tunnel
bash tunnel.sh
