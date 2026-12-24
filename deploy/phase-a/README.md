# Phase A | Self-hosted RAG
Start at the repository root. The AWS lab has been retired. This source organization change does not provision a replacement.

| Path | Responsibility |
| --- | --- |
| namespace | hello-ai-a namespace |
| fastapi | API Deployment, Service and Dockerfile |
| postgres, mongodb | Separate ConfigMaps, PVCs, Deployments and Services |
| ollama | Model PVC, Deployment and Service |
| scripts | Bootstrap, tunnel, hardening and backup retry orchestration |
| ops | Windows launchers and operator guidance |
| security | Guard middleware, pod patch, RBAC and network policies |
| monitoring | Local systemd health checks |
| backup | Logical exports and isolated restore verification |
| tests | Guard, smoke and performance checks |

Read [architecture](../../docs/phase-a/architecture.md), [execution](../../docs/phase-a/execution.md), [troubleshooting](../../docs/phase-a/troubleshooting.md) and [recovery](../../docs/phase-a/disaster-recovery.md).
The local runner assembles the split manifests into temporary archive members. Never apply the API YAML directly with the IMAGE_URI placeholder. Public ingress was deferred.
