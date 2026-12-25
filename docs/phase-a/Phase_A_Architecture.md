# How one question reaches Qwen3

**PHASE A    /    SELF-HOSTED AI**

Praveen Deshmane   •   Hello AI Lab   •   AWS Mumbai   •   24–25 December 2026

A user asks a question in Windows. The request travels through a private session to one AWS computer. That computer runs the API, both databases and the two AI models. The laptop can close its connection without stopping the application.

![01   Blue shows session setup, orange image pulls and green API calls. All claims use node storage.](figs/phase-a-01.png)

### What the drawing means

The blue connection is bidirectional once established. The node initiates its side of the session. Its FastAPI pod handles the forwarded request. None of the database ports needs to be reachable from the internet.

| Find a detail | Pages |
| --- | --- |
| VPC, subnet routes, security group and the SSM tunnel | 2–4 |
| Port directory, service discovery and pod security | 5–7 |
| RAG request, storage, capacity and image delivery | 8–11 |
| Backup, operations, evidence and reproducibility | 12–14 |

## Where the server actually ran

**01    /    AWS NETWORK**

A virtual private cloud (VPC) is an address space in AWS. A subnet is one section of that space in one Availability Zone. A route table determines where packets go. A security group determines which connections the node permits.

![02   CIDRs are the A5 design defaults. The two zones and the node address were observed during deployment.](figs/phase-a-02.png)

### Why the subnet is public but the API stays private

Automatic public IP assignment was disabled on both subnets. The compute module explicitly requested a public IPv4 address for this one instance. Its public route table had a default route through the internet gateway. The instance security group had no inbound rule.

The 10.20.1.126 address fits the planned public subnet. The effective prefix lengths were not printed in the supplied AWS output. The private subnet had its own route table and no NAT gateway. PostgreSQL and MongoDB ran on the public-subnet node as pods.

### How Terraform chose the zones

The networking module intersected enabled zones with zones offering the requested instance type, sorted the result and took the first two. Another account can select different zones. A second subnet alone provides no failover.

## What can cross the VPC boundary?

**02    /    PACKET ROUTING**

Follow a container image pull. The node resolves a registry name and opens a connection to TCP 443. The route and security group both have to permit the request. The arrows below show the outbound direction.

![03   ECR and SSM are AWS services outside the lab subnets. No VPC interface endpoints were provisioned.](figs/phase-a-03.png)

| Traffic | Path and decision |
| --- | --- |
| Local VPC address | The VPC-local prefix is more specific than the public default route. Local traffic still depends on security rules. |
| Outbound HTTPS | The explicit IPv4 egress rule allowed TCP 443 to 0.0.0.0/0. This permits many destinations. It is not a domain allowlist. |
| Replies | The stateful security group permits return traffic for allowed sessions. No additional inbound rule is needed for those replies. |
| Unsolicited inbound | The node group included no ingress rules. A browser cannot open a new connection to the public IP on 22, 80, 443, 8000 or 18080. |
| VPC DNS and metadata | AWS-provided DNS and instance metadata have special handling. Do not infer that the node can only exchange TCP 443 traffic. |
| Network ACL | The reviewed Terraform did not create a custom subnet ACL. Effective ACL entries were not captured. Do not assume a tested rule set. |

### Which names must the node resolve?

```
ssm.ap-south-1.amazonaws.com           ssmmessages.ap-south-1.amazonaws.com
api.ecr.ap-south-1.amazonaws.com       <account>.dkr.ecr.ap-south-1.amazonaws.com
```

### What would fail if the public route disappeared?

With no NAT or private endpoints, the node would lose its documented path to the public management and registry endpoints. Existing pods might still communicate locally. The laptop could lose SSM access even if FastAPI remained healthy.

## Two tunnels, one API request

**03    /    PRIVATE CLIENT ACCESS**

The same address, 127.0.0.1, means “this computer.” Windows and EC2 each have a different loopback interface. A port on one machine does not automatically lead to the other.

![04   Arrows show the request path. The EC2 agent connects outward to AWS to establish the session.](figs/phase-a-04.png)

### Windows PowerShell  •  for a running, authorized node

```
$node = terraform "-chdir=infra/phase-a/environments/dev" output -raw phase_a_node_id
aws ssm start-session --target $node --profile hello-ai `
  --region ap-south-1 --document-name AWS-StartPortForwardingSession `
  --parameters "portNumber=18080,localPortNumber=18080"
```

Leave that window open. In a second window set $base = "http://127.0.0.1:18080" and run Invoke-RestMethod "$base/health/live". The expected status is alive. The interactive shell used for administration is a separate session.

### What the EC2 service runs

```
k3s kubectl -n hello-ai-a port-forward --address 127.0.0.1 \
  service/hello-ai 18080:8000
```

kubectl selects a pod behind the Service and forwards to that pod through Kubernetes. It does not send an ordinary request through the ClusterIP. systemd restarts the forwarder after five seconds if it exits. A rollout can briefly interrupt access.

## Port and protocol reference

**04    /    CONNECTION DIRECTORY**

Read each row from the caller toward the destination. These are destination ports. Client source ports are normally temporary. A port listed here is not an instruction to open it in an AWS security group.

| Caller → destination | Port | Protocol and scope |
| --- | --- | --- |
| Windows → local plugin | 18080 | TCP, HTTP on Windows loopback for the API. |
| Plugin and agent → AWS | 443 | HTTPS and secure session channels. Both sides initiate outbound communication. |
| Agent → EC2 listener | 18080 | TCP on EC2 loopback, served by hello-ai-tunnel. |
| kubectl → API pod | 8000 | HTTP to Uvicorn through port forwarding. Service 8000 maps to target 8000. |
| API → CoreDNS | 53 | UDP and TCP allowed to selected kube-system DNS pods. |
| API → postgres | 5432 | PostgreSQL protocol. Document and vector queries. |
| API → mongo | 27017 | MongoDB wire protocol. Conversation history. |
| API → ollama | 11434 | HTTP for embeddings and generation. Pod listens on 0.0.0.0 within its network namespace. |
| Node → external endpoints | 443 | HTTPS to AWS, image registries and software or model download endpoints. |
| Finish.py → local plugin | 18181 | HTTP on Windows loopback for backup export only. |
| Agent → backup server | 18081 | HTTP on EC2 loopback. Temporary exporter, separate from the application. |

### K3s control traffic  •  reference defaults

| Port | Normal use | Phase A interpretation |
| --- | --- | --- |
| 6443/TCP | Kubernetes API | Local K3s administration. No internet-facing management rule. |
| 10250/TCP | Kubelet API | Node management. Metrics Server was disabled. |
| 8472/UDP | Flannel VXLAN | Relevant between nodes using VXLAN. No second node in this lab. |

> These control ports are K3s reference values. No listener inventory was recorded. SSH 22, a web listener on 80/443 and public NodePorts were not required.

## How service names find the pods

**05    /    KUBERNETES NETWORK**

Kubernetes gives each Service a stable name for its lifetime. The endpoint behind that name can change when a pod restarts. FastAPI uses short names because all four application services share the hello-ai-a namespace.

![05   Service IPs are historical. Use the Service names in application settings after a rebuild.](figs/phase-a-06.png)

| Service name | Recorded ClusterIP | Selector and destination |
| --- | --- | --- |
| hello-ai | 10.43.75.244 | app=hello-ai  →  8000 |
| postgres | 10.43.224.32 | app=postgres  →  5432 |
| mongo | 10.43.229.69 | app=mongo  →  27017 |
| ollama | 10.43.42.83 | app=ollama  →  11434 |

### Three different address spaces

The node address 10.20.1.126 belongs to the AWS subnet. A CoreDNS event showed pod IP 10.42.0.4. The recorded Service IPs were in 10.43.x.x. These match the K3s defaults of 10.42.0.0/16 for pods and 10.43.0.0/16 for Services. The effective masks were not separately captured.

With the default cluster domain, postgres expands to postgres.hello-ai-a.svc.cluster.local. The DNS reply supplies the virtual Service IP. Kubernetes networking directs the TCP connection to a ready backend. This traffic stays on the node in Phase A.

```
sudo k3s kubectl -n hello-ai-a get svc,endpointslices
sudo k3s kubectl -n hello-ai-a get pods -o wide
sudo k3s kubectl -n kube-system get pods -l k8s-app=kube-dns
```

## Who can connect and what they can do

**06    /    TRUST BOUNDARIES**

Three different decisions occur before a question reaches its data. AWS controls the session. The application checks the key and route. Kubernetes limits which pods can connect to one another.

| Layer | Allowed behavior | Boundary or limitation |
| --- | --- | --- |
| AWS identity | Authorized operator starts an SSM session. EC2 assumes its instance role. | SSM shell access can include sudo. Treat node administrators as trusted. |
| Public health routes | GET /health/live, /health/ready and /api/v1/rag/readiness. | No API key needed on these paths. The client still needs a network path. |
| Reader key | GET documents, POST search and POST ask under /api/v1/rag. | No document writes, history, docs or runtime access. |
| Admin key | All API routes, including document ingestion and history. | Shared role key. No individual tenant or document isolation. |
| Kubernetes RBAC | phase-observer can get/list pods, PVCs, services and deployments. | No Secret permission in that Role. phase-api has no added RoleBinding. |

### Read the NetworkPolicies literally

phase-api selects app=hello-ai. Its ingress list is empty. Normal pod ingress is denied under the reviewed policies. Node-originated probes and Kubernetes port forwarding use different paths. A successful tunnel test does not establish ordinary pod reachability.

API egress allows DNS to kube-system pods labeled k8s-app=kube-dns and TCP 5432, 27017 and 11434 to pods labeled postgres, mongo or ollama. phase-data allows the same port set inbound from app=hello-ai in the namespace. It does not restrict data-pod egress.

> The three data ports are grouped for all three labels. They are not individually paired with each database. Negative network tests were not recorded. Inspect all additive policies before relying on isolation.

### Authentication and runtime hardening

The guard compares X-API-Key against phase-keys. Missing or invalid credentials return 401, forbidden reader actions return 403 and the 31st authorized request in a rolling minute returns 429 for that role and process. A restart clears counters. The API uses UID 10001, a read-only root, writable /tmp, dropped capabilities and no mounted service account token.

## How retrieval becomes an answer

**07    /    REQUEST TRACE**

The lab asked two questions in one request. What triggers a missing heartbeat alert? When is the initial S1 support update due? Each fact came from a different policy.

![08   Logical order for the recorded question. Retrieval can involve multiple embedding requests.](figs/phase-a-08.png)

### Document ingestion and search

POST /api/v1/rag/documents accepts title and content. The title is limited to 200 characters and content to 20,000. The application splits text, embeds the chunks and writes the text and vectors. POST /api/v1/rag/search returns sources without generating an answer.

```
POST /api/v1/rag/ask     Content-Type: application/json
X-API-Key: <reader key supplied securely>
{
  "question": "What is the heartbeat threshold and the S1 update deadline?",
  "top_k": 2,
  "min_score": 0.35
}
```

Search accepts top_k from 1 to 5 and min_score from 0 to 1. Results can merge across subquestions. This explains why top_k=2 can still yield three distinct source references. Citation numbers are positions in the returned sources array.

The live response gave 12 consecutive minutes and 15 minutes. It used one generation call, 463 input tokens and 43 output tokens. The response reported history_saved=true. The final manual source list was not captured for independent citation review.

## Where documents and models live

**08    /    DATA AND PERSISTENCE**

![09   The three claims use node-local storage. Their sizes do not represent three separate EBS volumes.](figs/phase-a-09.png)

### PostgreSQL 16 with pgvector

The hello_ai database has a documents table with a unique title, text, SHA-256 content hash and update time. Each document_chunks row has a document ID, chunk index, text and vector(768). The document ID references documents.id. The document and chunk index form a unique pair.

The schema uses ON DELETE CASCADE, so deleting a document also removes its chunks. The lab used exact cosine search over a small dataset. A PostgreSQL initialization ConfigMap creates the vector extension and grants the application role permissions.

### MongoDB 8.0 and Ollama

MongoDB stores history in hello_ai and uses a 0.25 GiB WiredTiger cache setting. The mongo-init ConfigMap creates the ragapp account. Ollama reuses model files across pod replacement when the claim remains attached to the same node.

### The credentials are separate from the files

postgres-db and mongo-db supply initialization credentials. api-db injects POSTGRES_DSN and MONGO_URI into FastAPI. Both use the ragapp identity. MongoDB authenticates against hello_ai. The bootstrap refuses to generate fresh database passwords over existing database claims.

> Node termination deletes the root disk. Pod restart, volume persistence and off-node backup solve different problems. Copy the verified archive away from EC2 before destruction.

## What runs on two virtual CPUs?

**09    /    PROCESS AND CAPACITY**

The m7i-flex.large node had two virtual CPUs and 8 GiB of configured RAM. Ubuntu reported about 7.6 GiB. K3s ran the control plane and application pods together, using containerd. The node reported Ubuntu 24.04.5 LTS and K3s v1.37.4+k3s1.

| Pod | CPU request / limit | RAM request / limit | Replica strategy |
| --- | --- | --- | --- |
| hello-ai | 100m / 1 | 256 MiB / 1 GiB | 1 • rolling update |
| postgres | 100m / 1 | 128 MiB / 512 MiB | 1 • Recreate |
| mongo | 100m / 1 | 256 MiB / 768 MiB | 1 • Recreate |
| ollama | 250m / 2 | 1 GiB / 4 GiB | 1 • Recreate |
| Total | 550m / 5 | 1,664 / 6,400 MiB | Application pods only |

A CPU request of 100m means one tenth of a core for scheduling. The combined CPU limit is five cores, but the machine still has only two. Concurrent inference, database work and a rollout can compete for CPU. Requests exclude system components.

### Why the first request can take longer

Ollama listened on 11434, allowed one parallel request and up to two loaded models, with a 10-minute keep-alive. FastAPI requested two inference threads and a 4,096-token context. Qwen3 1.7B generated text and nomic-embed-text:v1.5 provided embeddings.

| Check | Observed result |
| --- | --- |
| A13 revised evaluation | 9/9 passed. Median 4.785 s through the laptop tunnel. |
| A16 before CI rollout | 6/6 passed. Median 4.856 s on the node. |
| A16 after CI rollout | 6/6 passed. Median 4.007 s, maximum 11.354 s. |
| Repeated retrieval | Final three retrieval times were 9.65, 11.45 and 11.97 ms. |
| Manual compound query | Retrieval 630 ms. Generation 12,307 ms. One model call. |

The model list was empty immediately before the last six-request run. Loading may explain the first long request. The measurements do not isolate loading time or prove sustained throughput. The Ollama processor display alone does not establish physical GPU hardware.

> A single ready replica means there was no standby if the EC2 node failed. The two-zone subnet layout did not make the workloads highly available.

## How a Git push became a rollout

**10    /    DELIVERY AND IAM**

![10   Publication was automated. An operator initiated deployment through the private management channel.](figs/phase-a-11.png)

The workflow ran unit tests and the guard test. With publishing disabled the identity job printed the environment subject. With publishing enabled the publish job exchanged an OIDC token for temporary AWS credentials and pushed the API image.

| Actor | Authority and artifact |
| --- | --- |
| GitHub publisher | Dedicated role hello-ai-dev-phase-a-ci. The trust checked the repository environment subject and STS audience. Repository upload permissions were scoped to the Phase A API repository. |
| EC2 instance | The instance profile included AmazonSSMManagedInstanceCore and ECR pull permissions. The node created the ecr-pull Secret for Kubernetes. |
| Operator | Run.py checked the account, node and ECR digest. The installer patched the Deployment, waited for rollout, restarted the tunnel and ran probes. |

### Identity of the last deployed image

```
Repository   hello-ai-dev-phase-a-api
Commit       238bbc79b05d6d5b94f0a8f12e47493d27b60b22
Digest       sha256:e4372cf9922b525c1a49b336a9f711a2a4093067b820caae6aa7828b2e2d52c6
```

The Deployment specified that digest. Rollout history showed three revisions. The security guard was injected separately through a ConfigMap. The API image digest alone cannot identify the complete deployed configuration.

## How the backup left the node

**11    /    BACKUP AND RESTORE**

![11   The arrows follow the backup bytes. Finish.py initiates the download from the Windows side.](figs/phase-a-12.png)

### What the restore check established

The first attempt passed JavaScript to mongosh as a second argument. The shell treated it as a URI. The corrected version sent one evaluation argument. It restored data into temporary databases and compared PostgreSQL row fingerprints and MongoDB document content.

| Archive member | Contents and scope |
| --- | --- |
| postgres.dump | Custom-format dump of hello_ai. The drill verified four documents and seven document chunks. |
| mongo.jsonl | Collection documents and index definitions in Extended JSON. The drill compared document contents. |
| verified.txt | Identifier for the temporary restore run. It is not the SHA-256 checksum. |

An earlier Windows archive passed checksum validation. The post-rollout archive passed its node-side restore drill. A Windows checksum for that second archive and a backup of the later manual question were not shown. The operator subsequently reported cleanup complete.

> The archive excluded model files, credentials, cluster configuration and database users. Two separate database exports do not provide one atomic snapshot. Pause writes when consistency matters.

## How to locate a connection failure

**12    /    OPERATIONS**

Start with the first boundary that fails. The examples describe the running lab. After cleanup, connection failure is expected. No command here creates a replacement instance.

| Symptom | First place to check | What it means |
| --- | --- | --- |
| Invalid URI | PowerShell variable $base | A new shell does not inherit the URL variable. Set it again before making a request. |
| Connection refused | Windows listener, then EC2 listener | Confirm the plugin is active and the remote endpoint uses 18080. Port 18000 was wrong. |
| 401 or 403 | Guard and route | The request reached the API. Check whether the key is present and the role permits the operation. |
| 429 | Role request window | Wait for older requests to leave the 60-second window. |
| 503 on ask | RAG readiness and API logs | Verify databases and model access separately. A successful liveness check alone is insufficient. |
| CoreDNS missing | kube-system Deployments | The first bootstrap raced add-on creation. The reorganized script waits before rollout checks. |
| SSM AccessDenied | Invocation and IAM evidence | Run Command failed while an interactive session succeeded. The underlying denial was not established. |

### Linux on the node  •  read-only checks

```
sudo systemctl status hello-ai-tunnel --no-pager
sudo ss -lnt | grep -E ':(18080|18081|6443) '
curl -fsS http://127.0.0.1:18080/api/v1/rag/readiness
sudo k3s kubectl -n hello-ai-a get pods,svc,pvc
sudo k3s kubectl -n hello-ai-a get networkpolicy
sudo k3s kubectl -n hello-ai-a exec deploy/ollama -- ollama ps
sudo journalctl -u hello-a15 -n 30 --no-pager
```

### Probe and timer intervals

Startup checked /health/live every 5 seconds with a threshold of 60 failures. Liveness ran every 20 seconds. Readiness called /api/v1/rag/readiness every 15 seconds with a 12-second timeout. PostgreSQL readiness ran every 5 seconds. MongoDB and Ollama readiness ran every 10 seconds.

The hello-a15 timer started after one minute and repeated every two minutes. Its journal recorded memory, disk, pod and PVC status, database readiness and Ollama activity. It did not implement external alerts.

## Where to verify each connection

**13    /    IMPLEMENTATION INDEX**

This guide describes the December lab. The operator reported A19 cleanup complete and A20 restructuring verified. These paths use the reorganized layout. Run-time values came from the earlier deployment. Recreating the stack can change addresses, IDs and image versions.

| Location under infra/phase-a/ | What to inspect |
| --- | --- |
| environments/dev/networking.tf | Zone selection and inputs to the networking module. |
| modules/networking/main.tf | VPC DNS, both subnets, internet gateway, route tables and subnet associations. |
| modules/security/main.tf | Security group plus outbound HTTPS rule. |
| modules/compute/main.tf | Public IP assignment, encrypted root disk and IMDSv2 required with response hop limit one. |
| modules/iam/main.tf and modules/ecr/main.tf | SSM profile, ECR repository and pull permissions. ECR moved into a module during A20. |

| Location under deploy/phase-a/ | What to inspect |
| --- | --- |
| scripts/node.sh and tunnel.sh | Bootstrap, namespace, model pulls, DB secret wiring and loopback port forwarding. |
| fastapi/, postgres/, mongodb/, ollama/ | Service selectors, container ports, probes, mounts and resource budgets. |
| security/ and monitoring/ | Guard routes, deployment patch, Kubernetes access rules, local checks and timer payload. |
| ops/, backup/ and tests/ | Launchers, archive download, isolated restore checks and smoke probes. |

### Evidence and further reading

Primary evidence: A5 networking notes, A6–A7 Terraform modules, A20 migration test tree, K3s service and pod listings, A13 summaries, final rollout log and manual API response. The example image provided the diagram style only.

[AWS • Internet gateway routing](https://docs.aws.amazon.com/vpc/latest/userguide/VPC_Internet_Gateway.html)

[AWS • Session Manager port forwarding](https://docs.aws.amazon.com/systems-manager/latest/userguide/session-manager-working-with-sessions-start.html)

[K3s • Network requirements and defaults](https://docs.k3s.io/installation/requirements)

[Kubernetes • NetworkPolicy behavior](https://kubernetes.io/docs/concepts/services-networking/network-policies/)
