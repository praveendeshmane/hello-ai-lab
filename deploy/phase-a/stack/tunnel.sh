#!/bin/bash
set -eu
cat >/etc/systemd/system/hello-ai-tunnel.service <<'UNIT'
[Unit]
Description=Private loopback endpoint for Phase A SSM port forwarding
After=k3s.service
[Service]
ExecStart=/usr/local/bin/k3s kubectl -n hello-ai-a port-forward --address 127.0.0.1 service/hello-ai 18080:8000
Restart=always
RestartSec=5
[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
systemctl enable --now hello-ai-tunnel
for attempt in {1..20}; do
  if curl -fsS http://127.0.0.1:18080/health/live; then exit 0; fi
  sleep 2
done
exit 1
