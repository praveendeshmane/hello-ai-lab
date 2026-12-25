set -eu
cat >/etc/systemd/system/ext-$1.service <<EOF
[Unit]
After=k3s.service
[Service]
ExecStart=/usr/local/bin/k3s kubectl -n hello-ai-a port-forward --address 127.0.0.1 ${4:-service}/$1 $2:$3
Restart=always
RestartSec=5
[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable --now ext-$1
