# Phase A Extended | Operator guide

Use synthetic data. This is a single-node learning deployment. A node failure affects every service. Stop after the local test if you cannot accept AWS charges. The example uses Mumbai, two CPUs, 8 GiB RAM and 40 GiB disk. Check costs before provisioning. A running EC2 instance continues after you close the shell.

## 1. Start from the right place

For a new checkout install Python 3.12, AWS CLI, Terraform, the Session Manager plugin and Rancher Desktop. After installing the project, use [local setup](local.md), [AWS setup](aws.md) and [base architecture](Phase_A_Architecture.md). Run PowerShell from the repository root. Commands marked Linux go only into the remote session.

```mermaid
flowchart TD
  PC["Windows PowerShell"] -->|HTTPS 443| SSM["Session Manager"]
  PC -->|Push 443| ECR["Private ECR"]
  subgraph VPC["Mumbai VPC · example 10.20.0.0/16"]
    subgraph Pub["Public subnet · 10.20.1.0/24"]
      Node["EC2 · SSM agent and K3s"] -->|Outbound 443| IGW["Internet gateway"]
      Node --> F["Loopback port forwards"]
      F --> API["FastAPI 8000"]
      F --> TLS["Optional nginx 8443"]
      TLS --> API
      API --> PG["PostgreSQL 5432"]
      API --> MG["MongoDB 27017"]
      API --> L["Ollama 11434"]
      F --> G["Grafana 3000"]
      G --> P["Prometheus 9090"]
      P -->|Bearer token| API
    end
    Spare["Reserved private subnet · 10.20.2.0/24"]
  end
  IGW --> SSM
  IGW --> ECR
```

Use Terraform outputs for real IDs. The public subnet route provides outbound access. Keep inbound rules empty. The node contacts SSM and registries over TCP 443. K3s uses internal DNS on UDP/TCP 53. Service names resolve inside hello-ai-a. PostgreSQL keeps documents and chunks, MongoDB keeps history and Ollama stores model files. The three local-path claims request 2, 2 and 8 GiB respectively. A claim survives pod replacement but cannot rescue a deleted root disk.

## 2. Deploy once

Complete the AWS setup through the Online check. Use a fresh node. In **each Windows terminal** set these values, independently confirming the 12-digit account from the AWS console. Use the profile hello-ai. If credentials have expired, renew your normal sign-in.

```powershell
$env:AWS_PROFILE = "hello-ai"
$env:AWS_REGION = "ap-south-1"
$env:AWS_DEFAULT_REGION = "ap-south-1"
$env:HELLO_ACCOUNT = Read-Host "Expected AWS account ID"
$py = ".\.venv\Scripts\python.exe"
aws sts get-caller-identity
$tf = "-chdir=infra/phase-a/environments/dev"
terraform $tf output phase_a_node_id
```

**Windows 1**. Check the account, instance and ECR name before typing DEPLOY.

```powershell
& $py deploy/phase-a/scripts/deploy.py deploy
```

The runner builds Linux amd64 using the project's Dockerfile, publishes a unique tag, reads the ECR digest and copies a checksummed installer to your Windows clipboard. Wait for the Linux dollar prompt. Paste once and press Enter. Do not copy a different command first. Wait for the checksum to say OK. If paste fails, check whether the unit started before trying again. Never paste installer contents into chat.

**Linux**. Follow the installation until the checks finish. Ctrl+C stops the log viewer. It leaves the deployment running.

```bash
sudo journalctl -u hello-extended -n 60 -f
sudo k3s kubectl get nodes
sudo k3s kubectl -n hello-ai-a get pods,svc,pvc
sudo cat /var/lib/hello-extended/results.json
```

Expect six workloads including Grafana and Prometheus, three Bound claims and eleven PASS records. REVIEW means inspect model behavior. ERROR means a request or validation failed. A successful systemd exit does not guarantee eleven passes. Reconnect using the Windows command below.

```powershell
& $py deploy/phase-a/scripts/deploy.py shell
```

The runner reads deploy/phase-a/fastapi/deployment.yaml. It moves its plain environment entries into ext-settings and mounts guard.py. The api-db Secret supplies POSTGRES_DSN and MONGO_URI. ECR uses ecr-pull. PowerShell settings never automatically propagate into pods.

| Setting | Windows example | K3s |
|---|---|---|
| OLLAMA_BASE_URL | http://127.0.0.1:11434 | http://ollama:11434 |
| OLLAMA_MODEL and OLLAMA_AGENT_MODEL | qwen3:1.7b | qwen3:1.7b |
| OLLAMA_NUM_THREAD | 8 | 2 |
| OLLAMA_NUM_CTX | 4096 | 4096 |
| RAG_SHARED_GENERATION | 1 | 1 |
| ENABLE_OPENAI and tracing | false | false |
| PostgreSQL / MongoDB | 5433 / 27018 | 5432 / 27017 |

Ollama allows one parallel request, two loaded models and ten minutes of keep-alive. The API checks liveness every 20 seconds and database readiness every 15 seconds. A live API can still have a failed model. Check all layers.

```bash
sudo k3s kubectl -n hello-ai-a get cm ext-settings -o yaml
sudo k3s kubectl -n hello-ai-a exec deploy/ollama -- ollama list
curl -fsS http://127.0.0.1:18080/health/live
curl -fsS http://127.0.0.1:18080/api/v1/rag/readiness
```

## 3. Use Swagger and verify a real answer

**Windows 2**. Set the variables from step 2 and leave this running. Use a separate terminal for each desired port.

```powershell
& $py deploy/phase-a/scripts/deploy.py forward 18080
```

| Windows and EC2 loopback | Destination | How to check |
|---|---|---|
| 18080 | FastAPI 8000 | http://127.0.0.1:18080/docs |
| 18443 | Optional nginx 8443 | https://localhost:18443/docs |
| 19090 | Prometheus 9090 | http://127.0.0.1:19090/targets |
| 13000 | Grafana 3000 | http://127.0.0.1:13000 |
| 18181 Windows only | Backup listener 18081 | Opened by export automatically |

**Linux**. Retrieve one password at a time in a private terminal. These commands reveal credentials on screen. Avoid recorded sessions and screenshots. The docs Basic username is docs. Click Authorize in Swagger and paste the reader key without a prefix. Try GET /api/v1/rag/documents and POST /api/v1/rag/ask. The admin key also permits ingestion, history, labs and chat. The guard limits each role to 30 protected requests per minute per process.

```bash
sudo k3s kubectl -n hello-ai-a get secret ext-docs -o jsonpath='{.data.password}' | base64 -d; echo
sudo k3s kubectl -n hello-ai-a get secret phase-keys -o jsonpath='{.data.reader}' | base64 -d; echo
```

**Windows 3**. Use this standalone request while the tunnel stays open.

```powershell
$base = "http://127.0.0.1:18080"
$secure = Read-Host "Reader key" -AsSecureString
$headers = @{"X-API-Key"=[Net.NetworkCredential]::new("",$secure).Password}
$body = @{question="What is the heartbeat alert threshold?";top_k=3;min_score=0.35} | ConvertTo-Json
$r = Invoke-RestMethod "$base/api/v1/rag/ask" -Method Post -Headers $headers -ContentType application/json -Body $body
$r | Format-List answer,model,model_calls,history_saved,retrieval_latency_ms,generation_latency_ms
$r.sources | Format-Table title,chunk_index,score
Remove-Variable headers,secure
```

Look for 12 consecutive minutes and a citation pointing to the policy in this response. Source positions can change. Review history_saved and model_calls. The automated suite also compares native retrieval with LlamaIndex, standard with evidence-only prompts, three chat modes, two tools, a cross-policy question and an unknown salary. To repeat, wait a minute and run the following on Linux. It reuses existing titles and writes new history. Results overwrite the last report.

```bash
sudo bash -c 'cd /var/lib/hello-extended && python3 verify.py'
```

## 4. Monitoring and load

Open ports 19090 and 13000 using step 3. In Prometheus expect an UP target. Query `up{job="hello-ai"}` and `sum(rate(hello_ai_http_requests_total[2m]))`. Grafana uses username admin and the following password. Open Dashboards → Hello AI. Check target count, sample volume and scrape time. The 15-second scrape uses a dedicated bearer token. Metrics are ephemeral with one-hour and 256 MB retention targets. Neither dashboard is public.

```bash
sudo k3s kubectl -n hello-ai-a get secret ext-grafana -o jsonpath='{.data.password}' | base64 -d; echo
```

**Windows** with 18080 open. This short Locust test runs two users against database readiness only. It measures the tunnel and databases. Use results.json for model latency. Stop if failures appear.

```powershell
py -3.12 -m venv "$HOME\hello-load"
$load = "$HOME\hello-load\Scripts\python.exe"
& $load -m pip install "locust>=2.31,<3"
& $load -m locust -f scripts/load_testing/locustfile.py --host http://127.0.0.1:18080 --headless -u 2 -r 1 -t 60s --csv "$HOME\hello-load\ready"
```

**Optional CloudWatch monitoring**

Leave enable_phase_a_monitoring at its default false to skip all three resources. To opt in, add `enable_phase_a_monitoring = true` once in infra/phase-a/environments/dev/terraform.tfvars before planning. Re-run terraform init after adding the module. Review the account, costs and plan before applying. A fresh base deployment has 17 managed resources, or 20 with monitoring. Stop on unexpected replacements. Never commit state, plans or private tfvars.

After deployment, forward port 18080 as described above. In a separate Windows terminal with step 2 variables run the following.

```powershell
terraform $tf output -json phase_a_monitoring
& $py deploy/phase-a/monitoring/cloudwatch/watch.py start
```

The probe sends five readiness labels 15 seconds apart. Check the probe stream in the output log group in Mumbai. Retention is one day. The CPU alarm evaluates two five-minute averages above 80 percent. It has no notification action. Logs are sampled from the Windows tunnel. They do not capture application output continuously. Terraform removes all three resources during normal teardown. Export any logs you need first.

## 5. Optional features

**Linux**. Each command below runs from the remote working directory. Run one feature at a time. A rollout may briefly interrupt the tunnel.

```bash
sudo -i
cd /var/lib/hello-extended
```

**Private TLS**. This adds a reverse proxy in the API pod. The certificate is self-signed for localhost for seven days. Keep security group ingress empty. Copy only the public certificate text including both PEM lines into a Windows file named hello.crt in your home directory. Compare the fingerprint with the one printed on EC2. Never copy localhost.key.

```bash
bash features.sh tls
cat localhost.crt
```

**Windows**. Forward 18443 in another window. Validate using the public certificate. A browser may warn until the certificate is trusted. Use the original private HTTP tunnel for Swagger if you cannot establish trust.

```powershell
curl.exe --cacert "$HOME\hello.crt" https://localhost:18443/health/live
```

**OpenAI**. Optional and billable. The following Linux commands allow outbound TCP 443 to public IPv4 addresses for the whole API pod. This is broader than a provider hostname allowlist. Enter a restricted project key only in a private, unrecorded terminal. Use a supported model in your account. The test sends one synthetic chat prompt. RAG remains on Ollama. Disable access immediately after testing, including after errors. Rotate a key if exposed.

```bash
bash features.sh openai gpt-5.1
python3 verify.py paid
bash features.sh off
```

For local OpenAI, set OPENAI_MODEL, ENABLE_OPENAI and OPENAI_API_KEY before starting scripts/local.py. Use a new PowerShell session and close it after testing. In local Swagger choose POST /api/v1/ai/chat with the body below.

```powershell
$env:OPENAI_MODEL = "gpt-5.1"
$env:ENABLE_OPENAI = "true"
$env:OPENAI_API_KEY = [Net.NetworkCredential]::new("",(Read-Host "OpenAI key" -AsSecureString)).Password
& .\.venv\Scripts\python.exe scripts/local.py
```

```json
{"provider":"openai","mode":"zero_shot","question":"Say hello in English."}
```

**Scaling and recovery**. Linux only. Check available memory and CPU first. If metrics are unavailable wait for metrics-server. The HPA targets 70% of requested CPU and changes only the API from one to two replicas. A port-forward selects one pod. This test cannot demonstrate balanced traffic or high availability. The single model server remains a bottleneck. Rollout restart tests pod replacement. Check the documents again afterwards.

```bash
free -h
k3s kubectl top nodes
bash features.sh scale
k3s kubectl -n hello-ai-a get hpa,pods
bash features.sh single
bash features.sh restart
curl -fsS http://127.0.0.1:18080/api/v1/rag/readiness
exit
```

## 6. Back up and destroy

Stop tests and writes. Keep Terraform monitoring under the same state through teardown. On Linux run the database recovery drill. Wait for document comparisons, restore success and a SHA-256 followed by verified.tgz. The loopback download lasts 20 minutes. This covers synthetic PostgreSQL and MongoDB records. Models, secrets, dashboards and Terraform state are outside the archive.

```bash
sudo bash -c 'cd /var/lib/hello-extended && bash retry.sh'
```

**Windows**. Repeat step 2 variables if necessary. Export, verify locally and inspect the destruction preview. Protect your backup as sensitive data.

```powershell
$hash = (Read-Host "64-character SHA256 only").Trim().ToLowerInvariant()
& $py deploy/phase-a/scripts/deploy.py export $hash
if ($LASTEXITCODE) { throw "Export failed" }
$backup = "$HOME\HelloAI-backups\$hash.tgz"
if ((Get-FileHash $backup -Algorithm SHA256).Hash -ne $hash) { throw "Checksum failed" }
tar -tf $backup
& $py deploy/phase-a/scripts/deploy.py plan
```

Expect postgres.dump, mongo.jsonl and verified.txt. Check the target and all 17 base resources plus three if monitoring is enabled and images. The runner adapts the repository Finish.py target checks to the current account and Terraform instance in memory. It rejects a different resource set. If the plan differs, inspect Terraform state and stop. Close the tunnels. The next operation deletes every image in the dedicated repository, the VM, its local data and the other managed lab resources after typed confirmation.

```powershell
& $py deploy/phase-a/scripts/deploy.py destroy $hash
if ($LASTEXITCODE) { throw "Review cleanup errors" }
terraform $tf state list
aws ec2 describe-instances --filters "Name=tag:Name,Values=hello-ai-dev-phase-a-node" --query "Reservations[].Instances[].State.Name"
aws ecr describe-repositories --repository-names hello-ai-dev-phase-a-api
```

Expect no managed entries, a terminating or absent instance and RepositoryNotFoundException. An authorization error proves nothing. Check leftover disks, snapshots, CloudWatch resources, separate CI roles and billing in the AWS console. Leave shared OIDC providers alone. For an incomplete deployment with no usable database, inspect terraform plan -destroy manually before any deletion. Never bypass backup checks for data you need.

## 7. If something stops

| Symptom | What to do |
|---|---|
| No remote log lines | Check sudo systemctl status hello-extended and sudo journalctl -u hello-extended -n 80. A clipboard copy alone starts nothing. |
| Connection refused | Verify the local port and sudo systemctl status hello-ai-tunnel. The API uses 18080. |
| ImagePullBackOff | Inspect pod events, registry digest and pull credentials. The lab refreshes ECR credentials at setup only. |
| HTTP 401 / 403 / 429 | Check docs Basic credentials, API role and rate window respectively. |
| Missing metrics | Check /targets, CoreDNS and the ext-hello-ai policy. Check actual app/main.py exposes /metrics. |
| Slow inference or OOM | Inspect kubectl describe pod and free -h. Disable scaling. Keep a single generation in flight. |
| Bad response schema | Inspect the deployed /openapi.json through Swagger and compare deploy/phase-a/tests/verify.py. Treat failures as unresolved. |
| Rollback | Inspect sudo k3s kubectl -n hello-ai-a rollout history deployment/hello-ai before selecting a known revision. ConfigMaps and Secrets are separate. A rollout alone cannot revert them. |
