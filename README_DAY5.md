# Hello AI – Day 5: Docker & local Kubernetes

**Revision 2 — 22 December 2026:** Windows PowerShell command corrections, live API access and database readiness troubleshooting. If you already installed the Day 5 project, replace only this README; no image rebuild or data reset is required.

This is an **incremental update** of Day 4. Extract the ZIP into the existing project
root (where app/, requirements.txt and compose.day3.yaml are located). Keep your
Day 1–4 files. It does not contain or require a real API key.

**Prerequisites:** Windows, VS Code, PowerShell, Rancher Desktop with Moby/dockerd,
Kubernetes enabled, existing Python virtual environment. Use only a personal,
approved learning cluster. No AWS resources, Docker Desktop, or paid OpenAI calls
are needed. Do not switch engines/reset Rancher Desktop, prune disks, or delete Day 3
volumes. Only fictional data.

Estimated time: 4–6 hours, depending on downloads. The optional Ollama server adds
a substantial image and duplicates model files from Windows; keep at least about
15–20 GB free on the runtime's disk before pulling it, monitor actual free space,
and skip if storage/RAM is tight. PVC requested sizes do NOT preallocate or impose
a reliable disk quota with local-path. Limit concurrency to 1 model request; stop
Windows Ollama during the optional Kubernetes inference phase if necessary
(quit the tray app, do not uninstall). CPU inference can be slow on a laptop.

## Phase 1 — Environment check (PowerShell)

Open the existing project (for example, D:\AI\hello_ai), activate its venv, and stop the old Uvicorn server (Ctrl+C in its terminal). Ensure port 8000 is not occupied.

    Set-Location D:\AI\hello_ai
    .\.venv\Scripts\Activate.ps1

    Get-PSDrive C,D
    wsl --status
    rdctl version
    docker context ls
    docker version
    docker info --format '{{.OperatingSystem}}'
    docker compose version
    docker system df
    kubectl config get-contexts

Check that Docker's **server** is Rancher Desktop's Moby engine, not a remote or
corporate server. In Rancher Desktop preferences enable Kubernetes (K3s).
Do not switch container engines if Moby is already selected. Wait for startup.

    kubectl --context rancher-desktop get nodes -o wide

Expected: local node Ready. If the actual Rancher context has another name,
confirm it before adapting every command. Never target a production cluster.
Define this convenience function for each new PowerShell terminal:

    function klab { & kubectl --context rancher-desktop -n hello-ai-lab @args }

This sets the context and namespace explicitly without changing your global
kubectl default. Use only that context.

**PowerShell 5.1 correction:** use the shortcut only for ordinary commands such
as get, apply, logs, scale and describe. A PowerShell function can consume the
standalone `--` token before forwarding its arguments to kubectl. For every
`exec` command in this guide, use the full native kubectl command directly.

    kubectl --context rancher-desktop -n hello-ai-lab exec deployment/hello-ai -- hostname

Run that example only after Phase 3 creates the Deployment. Do not change the
cluster or reinstall Rancher Desktop to resolve an exec syntax error.
Official syntax: https://kubernetes.io/docs/reference/kubectl/generated/kubectl_exec/


## Phase 2 — Docker build and Compose

    python -m pip install -r requirements.txt
    python -m unittest discover -s tests -v
    docker compose -f compose.day3.yaml -f compose.day5.yaml config --quiet
    docker compose -f compose.day3.yaml -f compose.day5.yaml up -d --build --wait
    docker compose -f compose.day3.yaml -f compose.day5.yaml ps
    docker image ls hello-ai
    docker compose -f compose.day3.yaml -f compose.day5.yaml logs --tail 50 api

57 offline tests expected. The Dockerfile copies only application code and
dependencies, runs as non-root user 10001, and provides a Docker health check.
Day 5 Compose overlay reuses the Day 3 network and volumes (project hello-ai-lab),
with service DNS names postgres and mongo instead of localhost. It intentionally
does NOT deploy or connect Ollama in this phase. Test HTTP and databases only;
the full inference stack is Phase 8.

    Invoke-RestMethod http://localhost:8000/
    Invoke-RestMethod http://localhost:8000/health/live
    Invoke-RestMethod http://localhost:8000/health/ready
    Invoke-RestMethod http://localhost:8000/api/v1/runtime
    Invoke-RestMethod http://localhost:8000/api/v1/rag/readiness
    Invoke-RestMethod http://localhost:8000/api/v1/rag/documents

Expected: hello message, three healthy/status responses, databases ready,
existing Day 3 documents if previously ingested. Now stop containers (volumes
are preserved):

    docker compose -f compose.day3.yaml -f compose.day5.yaml stop

Do not use down -v. The local image hello-ai:day5 remains. Because the K3s
cluster uses Rancher Desktop Moby here, the same image should be available
without pushing to a registry. If containerd is selected instead, check engine
and images before continuing; its Kubernetes namespace is k8s.io. Do not
switch engines just to fix an image issue.

## Phase 3 — API-only Kubernetes deployment

    kubectl --context rancher-desktop apply -f k8s/00-namespace.yaml
    klab apply --dry-run=server -f k8s/10-api.yaml
    klab apply -f k8s/10-api.yaml
    klab rollout status deployment/hello-ai --timeout=180s
    klab get deploy,rs,pods,svc -o wide
    klab describe deployment hello-ai
    klab logs deployment/hello-ai --tail=50

A Deployment creates a ReplicaSet, which maintains the desired Pods. A Service
uses stable DNS/virtual IP and selects ready matching Pods via labels. ClusterIP
is internal to Kubernetes; creating replicas does not create public URLs.

### 3.1 — Open the live API URL

Check that the deployment and service exist:

    klab get deployments
    klab get pods -o wide
    klab get service hello-ai
    klab get endpointslices -l kubernetes.io/service-name=hello-ai

In a SEPARATE PowerShell terminal, start the tunnel (the command blocks):

    kubectl --context rancher-desktop -n hello-ai-lab port-forward svc/hello-ai 8000:80 --address 127.0.0.1

Expected output: `Forwarding from 127.0.0.1:8000 -> 8000`.
Keep that terminal open. The local port (8000) forwards through Service port
80 to the selected container port 8000. The arrows in the output report the
resolved target port, not the Service port.

| Live URL | What to check |
|---|---|
| http://127.0.0.1:8000/ | Hello AI greeting |
| http://127.0.0.1:8000/docs | Swagger UI; interactively test APIs |
| http://127.0.0.1:8000/health | Original health endpoint |
| http://127.0.0.1:8000/health/startup | API startup |
| http://127.0.0.1:8000/health/live | API process health |
| http://127.0.0.1:8000/health/ready | API readiness |
| http://127.0.0.1:8000/api/v1/runtime | Pod hostname and version 0.5.0 |
| http://127.0.0.1:8000/api/v1/rag/readiness | PostgreSQL and MongoDB connectivity |

In your main terminal:

    Invoke-RestMethod http://127.0.0.1:8000/
    Invoke-RestMethod http://127.0.0.1:8000/health/startup
    Invoke-RestMethod http://127.0.0.1:8000/health/live
    Invoke-RestMethod http://127.0.0.1:8000/health/ready
    Invoke-RestMethod http://127.0.0.1:8000/api/v1/runtime

Compare the returned instance with a Pod name from `klab get pods` to make sure
you are testing the Kubernetes API, not an old Uvicorn or Docker Compose API.

If port 8000 is occupied, inspect it first:

    Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue

Stop only your known previous lab server, or choose port 8080 instead:

    kubectl --context rancher-desktop -n hello-ai-lab port-forward svc/hello-ai 8080:80 --address 127.0.0.1

Alternative URL: http://127.0.0.1:8080/docs. Use 8080 in manual HTTP tests if
you selected it. The Day 3 seed/smoke scripts assume port 8000, so switch back
to 8000 before running them. Do not expose the learning API on 0.0.0.0 or LAN.

Port forwarding selects one Pod; it is not a load-balancing test. When that
Pod is deleted/replaced, the session can end. Re-run port forwarding after
the replacement becomes Ready. Ctrl+C stops the tunnel, not the application.

Official reference: https://kubernetes.io/docs/reference/kubectl/generated/kubectl_port-forward/

### 3.2 — Understand API health versus database readiness

The API can work even when PostgreSQL, MongoDB and Ollama have not been
deployed. In Phase 3, `/health/ready` and `/health/live` should succeed,
but the database-specific endpoint may return HTTP 503:

    curl.exe -i http://127.0.0.1:8000/api/v1/rag/readiness

Expected BEFORE Phase 8 database deployment:

    {"status":"not_ready","postgres":false,"mongo":false}

This is not evidence that Kubernetes, FastAPI or port forwarding is broken.
It means the application reports that neither dependency is ready.
`Invoke-RestMethod` may throw on HTTP 503; `curl.exe -i` displays the response
status and body even when the check fails.

To resolve it immediately, perform **Phase 8.1 (database deployment)** below
and return to Phase 4. Otherwise, it is safe to continue the core API exercises
in Phases 4–7 before deploying databases. Do not deploy Ollama just to fix
this database-readiness error. The RAG/model routes are separate.

Production readiness should represent the endpoints that are serviceable;
a frequent liveness probe should not depend on a costly LLM call.

## Phase 4 — Replication, self-healing, service routing

    klab scale deployment hello-ai --replicas=2
    klab rollout status deployment/hello-ai
    klab get pods -l app=hello-ai -o wide
    klab get endpointslices -l kubernetes.io/service-name=hello-ai -o wide
    kubectl --context rancher-desktop -n hello-ai-lab exec deployment/hello-ai -- hostname
    kubectl --context rancher-desktop -n hello-ai-lab exec deployment/hello-ai -- python -c "import urllib.request; print(urllib.request.urlopen('http://hello-ai/api/v1/runtime', timeout=5).read().decode())"
    kubectl --context rancher-desktop -n hello-ai-lab exec deployment/hello-ai -- python -c "import urllib.request; [print(urllib.request.urlopen('http://hello-ai/api/v1/runtime', timeout=5).read().decode()) for i in range(12)]"

The direct command above fixes the observed Windows PowerShell error:
`exec [POD] [COMMAND] is not supported anymore. Use exec [POD] -- [COMMAND] instead`.
Copy the commands exactly: use `http://` (not `http\://`), a normal loop
variable `i`, and no trailing backslash. If the hostname test fails, check
`klab get pods` and verify the full command including the standalone `--`.

Example of two different instance names (actual names will vary):

    {"instance":"hello-ai-abc123-x1","version":"0.5.0"}
    {"instance":"hello-ai-abc123-y2","version":"0.5.0"}

Expect two ready pods and potentially two distinct pod hostnames in repeated
service requests. Exact distribution is not guaranteed. Port-forward attaches
to one selected Pod, so do NOT use port-forward as a load-balancing test.

Choose one actual Pod name from the list (not a literal placeholder):

    $pod = klab get pods -l app=hello-ai -o jsonpath='{.items[0].metadata.name}'
    klab delete pod $pod
    klab get pods -l app=hello-ai -w

Expect replacement with a new name and two Ready replicas again. Ctrl+C stops
watching, not the cluster. If your port-forward ended, restart it. This tests
controller reconciliation (replacement), not a liveness restart.

## Phase 5 — Probes and rollback

Now inject readiness failure into exactly one current API pod:

    $pod = klab get pods -l app=hello-ai -o jsonpath='{.items[0].metadata.name}'
    kubectl --context rancher-desktop -n hello-ai-lab exec $pod -- touch /tmp/hello-ai-not-ready
    Start-Sleep -Seconds 10
    klab get pods -l app=hello-ai
    klab get endpointslices -l kubernetes.io/service-name=hello-ai -o yaml

Expect a running 0/1 Ready Pod, no restart, and its EndpointSlice endpoint
condition ready:false. The other Pod serves traffic. Restore:

    kubectl --context rancher-desktop -n hello-ai-lab exec $pod -- rm -f /tmp/hello-ai-not-ready
    klab wait --for=condition=Ready pod/$pod --timeout=60s

Now demonstrate true liveness restart:

    kubectl --context rancher-desktop -n hello-ai-lab exec $pod -- touch /tmp/hello-ai-not-live
    klab get pods -l app=hello-ai -w

Within roughly 30–60 seconds expect same Pod name with increased RESTARTS and
eventual 1/1 Ready. The container's writable layer (including marker) is
recreated. Ctrl+C; inspect:

    klab describe pod $pod
    klab logs $pod --previous --tail=30

If it doesn't recover, inspect events and remove the marker if possible or
delete that one API Pod; do not delete database Pods during a write.
Startup probe gates initial liveness/readiness until startup succeeds.
Docker HEALTHCHECK alone does not trigger Kubernetes container restarts.

Optional rollout and rollback without downloading another image:

    docker tag hello-ai:day5 hello-ai:day5-demo
    klab set image deployment/hello-ai api=hello-ai:day5-demo
    klab rollout status deployment/hello-ai
    klab rollout history deployment/hello-ai
    klab rollout undo deployment/hello-ai
    klab rollout status deployment/hello-ai
    klab scale deployment hello-ai --replicas=1

The demo tag is the same immutable image, used to demonstrate revision mechanics.
A real update needs a new image built from changed code.

## Phase 6 — CRI + CNI inspection

**CRI (Container Runtime Interface)** connects kubelet to runtime/image services
over gRPC. Inspect the runtime actually in use rather than assuming containerd:

    kubectl --context rancher-desktop get nodes -o custom-columns='NODE:.metadata.name,RUNTIME:.status.nodeInfo.containerRuntimeVersion,PODCIDR:.spec.podCIDR'
    klab get pods -l app=hello-ai -o wide
    klab get pods -l app=hello-ai -o jsonpath='{.items[0].status.containerStatuses[0].containerID}'

If your Rancher Desktop machine permits this read-only node inspection, open:

    rdctl shell

Inside Linux shell (not PowerShell):

    command -v crictl
    sudo crictl info
    sudo crictl pods
    sudo crictl ps
    exit

On some K3s setups use sudo k3s crictl info/pods/ps instead. If neither connects,
inspect the configured endpoint using runtime-specific documentation; do not
restart kubelet, edit sockets or change runtime. Match API Pod name or the
container ID with the CRI listing. docker ps is a useful Moby view but not
itself CRI.

**CNI (Container Network Interface)** assigns network connectivity for runtime
pod sandboxes. K3s generally uses Flannel by default; confirm your configuration
rather than inferring it from pod names. CoreDNS resolves service names,
while service routing is separate from CNI itself.

    kubectl --context rancher-desktop get pods -n kube-system -o wide
    klab get svc hello-ai -o wide
    klab get pods -l app=hello-ai -o wide
    kubectl --context rancher-desktop -n hello-ai-lab exec deployment/hello-ai -- python -c "import socket; print(socket.gethostbyname('hello-ai.hello-ai-lab.svc.cluster.local'))"
    kubectl --context rancher-desktop -n hello-ai-lab exec deployment/hello-ai -- python -c "import urllib.request; print(urllib.request.urlopen('http://hello-ai/health/live', timeout=5).read().decode())"

Expected: Service's ClusterIP (cluster domain normally cluster.local), successful
HTTP. For direct pod-to-pod test, scale to 2, use one Pod as client and the other
IP as destination:

    klab scale deployment hello-ai --replicas=2
    klab rollout status deployment/hello-ai
    $pods = (klab get pods -l app=hello-ai -o json | ConvertFrom-Json).items
    $from = $pods[0].metadata.name
    $to = $pods[1].status.podIP
    kubectl --context rancher-desktop -n hello-ai-lab exec $from -- python -c "import urllib.request; print(urllib.request.urlopen('http://${to}:8000/health/live', timeout=5).read().decode())"
    klab scale deployment hello-ai --replicas=1

Optional read-only inside rdctl shell:
    ip addr
    ip route
    sudo ls /etc/cni/net.d
    sudo ls /var/lib/rancher/k3s/agent/etc/cni/net.d

Paths and commands vary; missing directory is not proof of broken CNI. Flannel
may be integrated in K3s rather than appearing as a standalone DaemonSet.
Single-node lab proves pod routing, not cross-node overlay or NetworkPolicy.
To test a real network plugin fault, use a disposable cluster later; don't
modify the company machine's networking for this lab.

## Phase 7 — PVC, PV, storage class and real CSI

    kubectl --context rancher-desktop get storageclass
    kubectl --context rancher-desktop get storageclass local-path -o yaml
    kubectl --context rancher-desktop get csidrivers,csinodes

If local-path is missing, stop here and confirm an appropriate local class;
do not silently create or change the default class.

    klab apply --dry-run=server -f k8s/40-storage-lab.yaml
    klab apply -f k8s/40-storage-lab.yaml
    klab wait --for=condition=Ready pod/storage-lab --timeout=120s
    klab get pvc storage-lab
    $pv = klab get pvc storage-lab -o jsonpath='{.spec.volumeName}'
    kubectl --context rancher-desktop get pv $pv -o yaml
    kubectl --context rancher-desktop -n hello-ai-lab exec storage-lab -- sh -c "echo Day5-persisted > /data/proof.txt"
    klab delete pod storage-lab --wait=true
    klab apply -f k8s/40-storage-lab.yaml
    klab wait --for=condition=Ready pod/storage-lab --timeout=120s
    kubectl --context rancher-desktop -n hello-ai-lab exec storage-lab -- cat /data/proof.txt

Expected: Bound PVC, Day5-persisted after replacing the Pod. Kubernetes PV/PVC
exercise is complete. Rancher's local-path provisioner (usually
rancher.io/local-path) is not a CSI driver; do not claim it is. Inspect
spec.csi.driver in the PV and the corresponding CSIDriver object. A CSI volume
typically exposes spec.csi.driver and volumeHandle.

### Real CSI optional practical module

**Only with employer approval and on a disposable personal Rancher Desktop
cluster:** a driver installation is cluster-wide, often privileged with host
mounts and RBAC. Do not install drivers or CRDs on a shared cluster.
First inspect existing classes and CSIDrivers; if an appropriate working CSI
class exists, use it in a COPY of k8s/41-csi-lab.yaml by replacing only
storageClassName. Avoid cloud-backed classes to prevent charges.

If none exists and permission is granted, use the official sample driver:
https://github.com/kubernetes-csi/csi-driver-host-path
and its deployment guide:
https://github.com/kubernetes-csi/csi-driver-host-path/blob/master/docs/deploy-1.17-and-later.md

Choose a tagged release compatible with the actual Kubernetes minor version and
review its snapshot-controller prerequisites, privileged manifests, image and
host path requirements. The project provides version-specific Bash deploy.sh
and destroy.sh scripts; use an approved WSL Bash environment where kubectl
already reaches ONLY your Rancher Desktop cluster. Confirm kubectl current
context there before running any upstream script. Do not assume Rancher
Desktop's internal VM has git/Bash or that its kubeconfig is shared with WSL.

Follow the release guide: install matching snapshot CRDs/controller only if
needed, run its deploy script, then apply its examples/csi-storageclass.yaml
and wait until the driver registers. Do not run a script downloaded directly
from the Internet without review. If compatibility or approval fails, skip
driver installation and report "real CSI not tested". Baseline storage phase
remains valid.

After the actual hostpath driver is installed and csi-hostpath-sc uses
hostpath.csi.k8s.io:

    kubectl --context rancher-desktop get storageclass csi-hostpath-sc
    kubectl --context rancher-desktop get csidrivers,csinodes
    klab apply --dry-run=server -f k8s/41-csi-lab.yaml
    klab apply -f k8s/41-csi-lab.yaml
    klab wait --for=condition=Ready pod/csi-lab --timeout=180s
    klab get pvc csi-lab
    $pv = klab get pvc csi-lab -o jsonpath='{.spec.volumeName}'
    kubectl --context rancher-desktop get pv $pv -o jsonpath='{.spec.csi.driver}'
    kubectl --context rancher-desktop get pv $pv -o jsonpath='{.spec.csi.volumeHandle}'
    kubectl --context rancher-desktop -n hello-ai-lab exec csi-lab -- sh -c "echo CSI-persisted > /data/proof.txt"
    klab delete pod csi-lab --wait=true
    klab apply -f k8s/41-csi-lab.yaml
    klab wait --for=condition=Ready pod/csi-lab --timeout=180s
    kubectl --context rancher-desktop -n hello-ai-lab exec csi-lab -- cat /data/proof.txt

Expected: hostpath.csi.k8s.io, opaque volumeHandle, CSI-persisted. Describe PVC
and driver Pods; check the CSI provisioner and plugin logs (actual pod and
container names from kubectl). Dynamic provisioning typically calls CreateVolume,
then node-side mount calls such as NodePublishVolume. Attachment and staging
depend on driver capability. You have tested provision/mount/reuse only, not
driver implementation or cloud EBS. No need for privileged access in our
writer Pod. The official demo driver itself is non-production.
Delete only the disposable CSI lab Pod/PVC before using the release's reviewed
destroy.sh procedure, and do not remove snapshot CRDs shared by other workloads.

## Phase 8 — Kubernetes databases + optional complete AI stack

### 8.1 — Deploy databases and resolve RAG readiness 503

You may complete this section early if Phase 3 returns
`{"status":"not_ready","postgres":false,"mongo":false}`.
First inspect the current workloads; if Phase 8.1 already succeeds, do not
reapply or restart anything unnecessarily.

    klab get deployment
    klab get pods -o wide
    klab get services
    klab get pvc
    kubectl --context rancher-desktop get storageclass local-path

Apply databases using new empty Kubernetes volumes. Compose data is separate
and preserved. The initialized database schema is copied from Day 3:

    klab apply --dry-run=server -f k8s/20-databases.yaml
    klab apply -f k8s/20-databases.yaml
    klab rollout status deployment/postgres --timeout=240s
    klab rollout status deployment/mongo --timeout=240s
    klab get pods,pvc,svc
    klab get endpointslices -l kubernetes.io/service-name=postgres
    klab get endpointslices -l kubernetes.io/service-name=mongo

Expected: postgres and mongo Pods each 1/1 Ready and both PVCs Bound.
Check the same Kubernetes URL from Phase 3 (restart the tunnel if needed):

    curl.exe -i http://127.0.0.1:8000/api/v1/rag/readiness

Expected HTTP 200 with:

    {"status":"ready","postgres":true,"mongo":true}

    Invoke-RestMethod http://127.0.0.1:8000/api/v1/rag/documents

The document listing may be empty until the Day 3 seed script runs.
Databases are accessible through internal Services only; no separate
database port forwarding is needed. DB deployments are single-replica with
Recreate strategy, intentionally not HA. Production typically needs database
operators or managed data services, backup, auth, TLS, and network isolation.

### 8.2 — If database readiness is still false

1. Check `klab get pods,pvc,svc`. If a Pod is Pending, describe that Pod
   and its PVC. Confirm the local-path StorageClass exists. If the image
   cannot pull, check image name, registry connectivity and Rancher engine.
2. Check logs and events:

       klab logs deployment/postgres --tail=50
       klab logs deployment/mongo --tail=50
       klab logs deployment/hello-ai --tail=50
       klab get events --sort-by=.lastTimestamp

3. If the database Pods are Ready, check the Kubernetes network from the API:

       kubectl --context rancher-desktop -n hello-ai-lab exec deployment/hello-ai -- python -c "import socket; print([(h,socket.gethostbyname(h)) for h in ['postgres','mongo']])"
       kubectl --context rancher-desktop -n hello-ai-lab exec deployment/hello-ai -- python -c "import socket; s=socket.create_connection(('postgres',5432),5); s.close(); print('PostgreSQL TCP OK')"
       kubectl --context rancher-desktop -n hello-ai-lab exec deployment/hello-ai -- python -c "import socket; s=socket.create_connection(('mongo',27017),5); s.close(); print('MongoDB TCP OK')"

   DNS and TCP success establish basic network reachability, not authentication
   or database schema correctness. Check application and DB logs for those.
   Never print or share Secret values or connection strings. The API Deployment
   references the lab Secret, while actual Services must be named postgres and
   mongo in the same namespace. PostgreSQL initializes its schema only on a new
   data directory; do not delete a PVC to repair an existing schema.

4. Re-test `/api/v1/rag/readiness`. Do not proceed to ingestion until both
   booleans are true. If still false, share the Pod/Service/PVC status and
   sanitized error logs for troubleshooting.

### 8.3 — Optional local LLM

Monitor disk and memory; only continue when capacity permits.

    klab apply --dry-run=server -f k8s/30-ollama.yaml
    klab apply -f k8s/30-ollama.yaml
    klab rollout status deployment/ollama --timeout=600s
    kubectl --context rancher-desktop -n hello-ai-lab exec deployment/ollama -- ollama pull llama3.2:1b
    kubectl --context rancher-desktop -n hello-ai-lab exec deployment/ollama -- ollama pull nomic-embed-text:v1.5
    kubectl --context rancher-desktop -n hello-ai-lab exec deployment/ollama -- ollama list

Ollama may take time or run out of RAM; stop the deployment if so. Its API remains
ClusterIP only, not published on the LAN. Image uses a mutable upstream tag;
record deployed digest with kubectl get pods -o json and pin a tested digest for
real deployment. Models are cached in the PVC: do not download again if present.
For the Day 4 agent, optionally pull qwen3:1.7b as well. This adds storage.

    python scripts/seed_day3.py
    python scripts/smoke_day3.py

The existing scripts target port 8000, so ensure port-forward is active and points
to the K8s API (not old Compose or local uvicorn). Seed and smoke use local Ollama
with PostgreSQL/pgvector and MongoDB. Manually validate generation accuracy.
No cloud calls. If the optional inference phase is skipped, clearly record that
live K8s inference was not tested; Day 3/4 functionality remains available on host.

Optional Day 4 tool-calling route: after qwen3:1.7b pull, use Swagger:
POST /api/v1/lab/agent (use the existing Day 4 request example).
Local small models can fail tool calls; record result honestly.

## Phase 9 — Troubleshooting and pause

    klab get pods -o wide
    klab get events --sort-by=.lastTimestamp
    klab get pvc
    klab describe pod <actual-pod-name>
    klab logs deployment/hello-ai --tail=50
    klab logs <actual-pod-name> --previous
    kubectl --context rancher-desktop top pods -n hello-ai-lab

If top is unavailable, the metrics API is not installed/ready. Do not install
new infrastructure just for top. ImagePullBackOff / ErrImageNeverPull: validate
Rancher Moby context and docker image inspect hello-ai:day5. Pending: describe pod
and PVC, check node capacity, StorageClass. CrashLoopBackOff: inspect previous
logs and termination reason/probes. OOMKilled: reduce replicas, unload Ollama,
inspect limits. 503 from RAG: check DB readiness, service DNS, model list.
Service exists but no traffic: compare selectors and EndpointSlice readiness.
The API liveness can still be green when RAG is unavailable.
For exec syntax errors, use the explicit native kubectl command with -- (Phase 1/4).
For a connection refused error from your Windows browser, check or restart the
port-forward terminal (Phase 3.1). For database-specific HTTP 503, follow Phase
8.1/8.2 rather than restarting the API or deleting its data.

To pause the lab while preserving DB/model PVCs, Ctrl+C port-forward and run:

    klab scale deployment --all --replicas=0
    klab delete pod storage-lab --ignore-not-found
    klab delete pod csi-lab --ignore-not-found

This touches deployments in hello-ai-lab only. It doesn't remove persistent
volumes or reclaim virtual disk space. To resume scale hello-ai, postgres,
mongo and (if installed) ollama individually to 1. Leave Day 3 Compose stopped
while Kubernetes runs to save RAM. To return to Day 3 native API, stop K8s
deployments, start compose.day3.yaml alone and start uvicorn locally.

Only if deliberately discarding all Day 5 Kubernetes data should you delete
the namespace. Namespace deletion can delete PVCs and underlying data; no
automatic deletion or prune is recommended. No AWS activity on Day 5.

## Day 5 interview checkpoints

- Docker image is a packaged filesystem and execution config; a container is
  a running instance; a Pod groups containers and shares a network namespace.
- Deployment -> ReplicaSet -> Pod; Service selects ready endpoints by label.
- Readiness removes traffic, liveness restarts a failed container, startup
  gates the others during slow initialization.
- Scale the stateless API independently, not the local databases or LLM.
  CPU-based autoscaling needs metrics and CPU requests; AI throughput also
  depends on inference hardware, concurrency, model residency, and queues.
- CRI = runtime gRPC; CNI = networking; CSI = storage gRPC. The default
  local-path PV is not proof of CSI. Be able to identify actual driver.
- Single-node Rancher Desktop demonstrates core APIs, not production multi-node
  HA, EKS, EBS CSI, cross-node CNI or GPU performance.

Record test results: 57 unit tests, Docker build/health, Pods/Service,
2-replica test, readiness and liveness faults, CRI runtime, CNI service
and direct Pod routing, PVC persistence, actual CSI result (or skipped),
K8s databases and optional Ollama smoke. Include actual commands/results in
your interview notes, not just a statement that the project deployed.
