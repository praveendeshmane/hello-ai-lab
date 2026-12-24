#!/bin/bash
set -euo pipefail
umask 077
export PATH=/usr/local/bin:/usr/bin:/bin
k(){ k3s kubectl -n hello-ai-a "$@"; }
root=/var/lib/hello-a14
install -d -m 700 "$root"
exec 9>"$root/lock"
flock -n 9 || exit 1
echo "A18 backup-only retry"
k get deploy postgres mongo
bash backup.sh
echo 'A18 restore drill finished. A19 has NOT run.'
systemctl stop hello-a18-export.service 2>/dev/null || true
install -m 600 export.py "$root/export.py"
systemd-run --collect --unit=hello-a18-export --property=RuntimeMaxSec=20min /usr/bin/python3 "$root/export.py"
echo 'Backup export available on loopback for 20 minutes.'
