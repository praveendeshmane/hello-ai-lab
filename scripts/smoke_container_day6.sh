#!/usr/bin/env bash
# Used by CI on the disposable Linux runner; no database or paid model.
set -euo pipefail
image=${1:?Usage: smoke_container_day6.sh IMAGE}
name="hello-ai-day6-ci-$$"
base="http://127.0.0.1:18000"
cleanup() {
  status=$?
  if (( status != 0 )); then docker logs "$name" >&2 || true; fi
  docker rm -f "$name" >/dev/null 2>&1 || true
}
trap cleanup EXIT
docker run --pull=never --name "$name" -d \
  -p 127.0.0.1:18000:8000 \
  -e ENABLE_OPENAI=false \
  -e LANGSMITH_TRACING=false \
  -e LANGCHAIN_TRACING_V2=false "$image"
for attempt in $(seq 1 60); do
  if curl --noproxy '*' -fsS --max-time 3 "$base/health/live" >/dev/null; then
    break
  fi
  sleep 2
done
python - "$base" <<'PY'
import json, sys, urllib.request
base = sys.argv[1]
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def get(path):
    with opener.open(base + path, timeout=5) as response:
        return json.load(response)
assert get("/")["message"] == "Hello World from Recursive AI Lab!"
assert get("/health/live")["status"] == "alive"
assert get("/health/ready")["status"] == "ready"
assert get("/api/v1/runtime")["version"] == "0.7.0"
with opener.open(base + "/metrics", timeout=5) as response:
    assert b"hello_ai_http_requests_total" in response.read()
with opener.open(base + "/", timeout=5) as response:
    assert response.headers.get("X-Request-ID")
print("Container HTTP smoke: PASS (API only)")
PY
