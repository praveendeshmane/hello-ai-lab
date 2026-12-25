## Phase A on AWS

Start with [local setup](../../docs/phase-a/local.md), then [AWS provisioning](../../docs/phase-a/aws.md) and the [deployment and recovery guide](../../docs/phase-a/operations.md). See the [network diagrams](../../docs/phase-a/Phase_A_Architecture.md) for the base topology.

Install both requirements files from the repository root. Launch locally with `python scripts/local.py`. For the integrated AWS deployment use `python deploy/phase-a/scripts/deploy.py deploy` after provisioning. Use this guide for monitoring, TLS, access keys and cleanup. Older commands below describe the original deployment.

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
