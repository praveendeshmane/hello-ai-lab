#!/bin/bash
set -euo pipefail
umask 077
export PATH=/usr/local/bin:/usr/bin:/bin
k(){ k3s kubectl -n hello-ai-a "$@"; }
root=/var/lib/hello-a14
install -d -m 700 "$root"
exec 9>"$root/lock"
flock -n 9 || exit 1
echo A14
k get deploy hello-ai mongo postgres ollama
k apply -f access.yaml
k auth can-i list pods --as=system:serviceaccount:hello-ai-a:phase-observer
test "$(k auth can-i get secrets --as=system:serviceaccount:hello-ai-a:phase-observer || true)" = no
test "$(k auth can-i get secrets --as=system:serviceaccount:hello-ai-a:phase-api || true)" = no
if [ -z "$(k get secret phase-keys --ignore-not-found -o name)" ]; then
 python3 -c 'import json,secrets;print(json.dumps(dict(apiVersion="v1",kind="Secret",metadata=dict(name="phase-keys"),stringData={r:secrets.token_urlsafe(32) for r in ("reader","admin")})))' | k create -f -
fi
name=guard-$(sha256sum guard.py | cut -c1-12)
k create configmap "$name" --from-file=guard.py --dry-run=client -o yaml | k apply -f -
old=$(k get deploy hello-ai -o jsonpath='{.spec.template.spec.containers[0].image}')
test "${old%@*}" = "${IMAGE%@*}"
echo "$old" >"$root/previous-image"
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
login
sed "s|GUARD_NAME|$name|g;s|IMAGE_URI|$IMAGE|g" patch.yaml >ready.yaml
k patch deployment hello-ai --type=strategic --patch-file ready.yaml
k rollout status deployment/hello-ai --timeout=240s
systemctl restart hello-ai-tunnel
for n in {1..30}; do if curl -fsS http://127.0.0.1:18080/health/live >/dev/null; then break; fi; sleep 2; done
python3 probe.py security
echo A15
install -m 700 monitor.sh "$root/monitor"
cat >/etc/systemd/system/hello-a15.service <<'EOF'
[Unit]
Description=Phase A private health and resource check
After=k3s.service hello-ai-tunnel.service
[Service]
Type=oneshot
ExecStart=/var/lib/hello-a14/monitor
TimeoutStartSec=50
EOF
cat >/etc/systemd/system/hello-a15.timer <<'EOF'
[Timer]
OnActiveSec=1min
OnUnitActiveSec=2min
[Install]
WantedBy=timers.target
EOF
systemctl daemon-reload
systemctl enable --now hello-a15.timer
bash monitor.sh
echo A16
python3 probe.py perf | tee "$root/performance.jsonl"
echo 'A17 digest deployed. GitHub workflow activation is separate.'
echo A18
bash backup.sh
echo 'A14-A16 and A18 finished. Review performance. A19 has NOT run.'
systemctl stop hello-a18-export.service 2>/dev/null || true
install -m 600 export.py "$root/export.py"
systemd-run --collect --unit=hello-a18-export --property=RuntimeMaxSec=20min /usr/bin/python3 "$root/export.py"
echo 'Backup export available on loopback for 20 minutes.'
