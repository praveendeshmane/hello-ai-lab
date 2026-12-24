# Troubleshooting
- CoreDNS absent at boot: scripts/node.sh waits for both add-on Deployments before rollout checks.
- Docker helper error: scripts/deploy.py uses temporary Docker credentials. The old Downloads scripts assume the retired stack directory.
- Run Command AccessDenied: the lab used an interactive SSM session. The bootstrap runner still uses SendCommand and can encounter the same account restriction.
- Connection refused: check hello-ai-tunnel and port 18080 on the host. Readiness and liveness are unauthenticated. Other requests require a valid key.
- A13 evaluation after hardening: adapt the runner for authorized headers before sending requests. Never place credentials in a committed file.
- Mongo invalid URI: retain the corrected backup script that joins the JavaScript into one --eval argument.
