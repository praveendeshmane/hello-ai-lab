#!/bin/bash
set -euo pipefail
k(){ /usr/local/bin/k3s kubectl -n hello-ai-a "$@"; }
date -u
free -m
df -h /
k get pods,pvc
curl --max-time 15 -fsS http://127.0.0.1:18080/api/v1/rag/readiness | python3 -c 'import json,sys; r=json.load(sys.stdin);print(r);sys.exit(0 if r["postgres"] and r["mongo"] else 1)'
k exec deploy/ollama -- ollama ps
