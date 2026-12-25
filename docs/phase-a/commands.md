# Hello AI • Phase A command runbook
**Windows 11 · PowerShell · Rancher Desktop · AWS Mumbai · single-node K3s**

**Updated 26 December 2026 · AWS OpenAI validation complete.** The latest Terraform run destroyed all 20 managed resources and printed an empty remaining state. No redeployment is needed to review these results. For the recorded provider comparison see section 13. For a read-only cleanup audit see section 15.

The OpenAI test used the existing integration at v1.3.0 (6e0e9ce). The proposed v1.4.0 documentation update records the live validation and cleanup. You can read this guide without running anything. Starting a fresh deployment uses AWS resources again. Never paste this entire file into a terminal. Run one block at a time and stop after any error.

| Where | What to run |
|---|---|
| Windows 1 | Repository, Terraform, Docker build, deployment and interactive Session Manager shell |
| Windows 2–5 | One foreground forwarding session per port. Leave each open during its test. |
| Windows control | API requests, CloudWatch, Locust, backup and cleanup. Use the settings in section 6. |
| Linux | At the remote dollar prompt. Use sudo -i only where instructed. The root prompt ends in #. |

**Earlier self-hosted run.** 94 regression tests, five layout tests and the guard check passed before the monitoring change. Terraform created 20 resources. Six workloads ran. Eleven application checks passed. CloudWatch recorded five ready messages. The final HTTP readiness trial handled 180 requests with zero failures. Pod replacement and HPA 1 → 2 → 1 succeeded. Five sequential authenticated calls completed, averaging 7.50 s, median 5.59 s, maximum 12.23 s. The downloaded backup matched the SHA-256. The follow-up run validated OpenAI separately. The earlier backup checksum applies only to the earlier archive.

**Guide order** • 1–3 local setup • 4–5 AWS provisioning • 6–7 application and tunnels • 8–10 monitoring, load and TLS • 11–12 recovery and inference • 13 AWS OpenAI and provider comparison • 14–15 backup and destruction • 16 Git.

## 1. Install the tools

Install Git, Python and Rancher Desktop for either path. Add Ollama for local use. Install the last three cloud tools before step 4.

Use the Windows x64 installers below. Reopen PowerShell after installation.

| Install | What to do |
|---|---|
| [Git](https://git-scm.com/download/win) | Accept the defaults so you can download the code. |
| [Python 3.12](https://www.python.org/downloads/windows/) | Choose a 3.12 release with a Windows installer. Include the Python launcher and pip. |
| [Rancher Desktop](https://rancherdesktop.io/) | Enable WSL 2 if prompted. Select **dockerd (moby)** and wait for startup. Local Kubernetes can stay off. |
| [Ollama for Windows](https://ollama.com/download/windows) | Local only. Install and launch it. The cloud server runs a separate copy. |
| [AWS CLI v2](https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html) | AWS only. Install the Windows MSI. |
| [Session Manager plugin](https://docs.aws.amazon.com/systems-manager/latest/userguide/install-plugin-windows.html) | AWS only. Install alongside the AWS CLI. This opens the private connection. |
| [Terraform](https://developer.hashicorp.com/terraform/install) | AWS only. Install the Windows binary and put its folder on PATH. Match the version constraint in versions.tf. |
| [VS Code](https://code.visualstudio.com/) | Optional editor for configuration files. |

```powershell
git --version
py -3.12 --version
docker version
docker compose version
```

Docker should show both **Client** and **Server**. If the server is missing, start Rancher Desktop and wait for the engine. If WSL is missing, use [Microsoft's WSL installation guide](https://learn.microsoft.com/windows/wsl/install), reboot and reopen Rancher Desktop.


## 2. Select the integrated checkout and test it

Use your existing repository. The integrated work may still be uncommitted. Keep local changes. The original self-hosted branch was phase-a/extended. For a fresh clone only, first confirm the branch was pushed with the integrated files.

```powershell
# Fresh clone only, skip on the existing laptop
git clone --branch phase-a/openai-integration https://github.com/praveendeshmane/hello-ai-lab.git D:\AI\hello_ai
```

```powershell
Set-Location D:\AI\hello_ai
git status --short
git branch -vv
git log --oneline -5
git tag
if ((git branch --show-current) -ne 'phase-a/openai-integration') { throw "Check your branch and save local changes first" }
$required = @('app/config.py','requirements-local.txt','deploy/phase-a/ops/cloud.py',
 'deploy/phase-a/scripts/deploy.py','infra/phase-a/environments/dev/monitoring.tf',
 'infra/phase-a/modules/monitoring/main.tf','deploy/phase-a/tests/test_integration_layout.py')
foreach ($file in $required) { if (!(Test-Path $file)) { throw "Missing $file. Check the integrated branch." } }
if (!(Test-Path .venv\Scripts\python.exe)) { py -3.12 -m venv .venv }
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt -r requirements-local.txt
python -m pip check
python -m unittest discover -s tests -v
python deploy/phase-a/tests/test_guard.py
python deploy/phase-a/tests/test_integration_layout.py
git diff --check
git check-ignore .env
```

Historical migration only. These were the one-time installation commands using the downloaded files on the earlier base commit d2dafb0. Skip them on the current integrated branch. Do not run these on a checkout that already passed the file check. The installer created the branch, the migration removed the standalone extended folder and the monitoring update added Terraform resources.

```powershell
# Historical only, starting on main at d2dafb0 with the project venv active
Expand-Archive "$HOME\Downloads\Hello_AI_Extended.zip" "$HOME\Downloads\Hello_AI_Extended"
python "$HOME\Downloads\Hello_AI_Extended\install.py"
python -m pip install -r requirements.txt -r extended/requirements-local.txt
python "$HOME\Downloads\migrate_phase_a.py" --check
python "$HOME\Downloads\migrate_phase_a.py"
Test-Path extended
python "$HOME\Downloads\setup_phase_a_monitoring.py"
```

## 3. Run locally

### Start the databases and download the two models

**Window 1.** Keep Ollama and Rancher Desktop running. The Compose file starts PostgreSQL and MongoDB, so you do not need separate database installers.

```powershell
ollama --version
ollama pull qwen3:1.7b
ollama pull nomic-embed-text:v1.5
ollama list
docker compose -f compose.day3.yaml up -d
docker compose -f compose.day3.yaml ps
```

Wait until both database containers report **healthy**. If either is starting, rerun the last command. If Ollama cannot connect, open Ollama from the Start menu. A separate `ollama serve` is unnecessary if the Windows app is already listening.

### Set the application variables

**Window 1, before starting FastAPI.** Paste this entire block. These database values match the local-only Compose example. Never copy these example passwords to AWS.

```powershell
$env:RAG_SHARED_GENERATION = "1"
$env:OLLAMA_MODEL = "qwen3:1.7b"
$env:OLLAMA_AGENT_MODEL = "qwen3:1.7b"
$env:OLLAMA_NUM_THREAD = "8"
$env:OLLAMA_NUM_CTX = "4096"
$env:OLLAMA_BASE_URL = "http://127.0.0.1:11434"
$env:POSTGRES_DSN = "postgresql://hello_ai:hello_ai_local_only@127.0.0.1:5433/hello_ai"
$env:MONGO_URI = "mongodb://hello_ai:hello_ai_local_only@127.0.0.1:27018/?authSource=admin"
$env:ENABLE_OPENAI = "false"
$env:LANGSMITH_TRACING = "false"
$env:LANGCHAIN_TRACING_V2 = "false"
```

| Setting | Why it matters |
|---|---|
| RAG_SHARED_GENERATION | Allows related subquestions to share one generation request. |
| OLLAMA_MODEL and OLLAMA_AGENT_MODEL | Choose the model used for answers and agent calls. Nomic handles embeddings separately. |
| OLLAMA_NUM_THREAD | Eight is a local example. Reduce it if the laptop becomes unresponsive. The AWS manifest uses two for the two-vCPU instance. |
| OLLAMA_NUM_CTX | Sets the context window to 4,096 tokens. A larger window may use more memory. |
| OLLAMA_BASE_URL | Tells the Python app where Ollama is running. |
| POSTGRES_DSN and MONGO_URI | Supply database addresses and login details. Windows uses published ports 5433 and 27018. |
| OpenAI and tracing flags | Keep external calls disabled until explicitly testing chat. Leave tracing off. |

These settings apply to this window and programs started from it. Changing them in a different window cannot update an already-running server. To reuse them, save just the block in a private file outside Git, for example `$HOME\hello-ai-local.ps1`. Load your own file with `. "$HOME\hello-ai-local.ps1"` in a new shell if local policy permits. You can always paste the block again instead. The local launcher reads .env first and preserves existing process values.

### Verify the settings and start the API

```powershell
Get-Item Env:RAG_SHARED_GENERATION,Env:OLLAMA_MODEL,Env:OLLAMA_NUM_THREAD,Env:OLLAMA_NUM_CTX
Invoke-RestMethod "$env:OLLAMA_BASE_URL/api/tags" | Select-Object -ExpandProperty models | Select-Object name
$py = ".\.venv\Scripts\python.exe"
& $py scripts/local.py
```

Leave Window 1 running. To change a setting later, stop Uvicorn with Ctrl+C, change it in this window, then repeat the last command.

### Upload a document and ask a question

**Window 2.** Open <http://127.0.0.1:8000/docs> to explore the local API or run these commands. The local development server is bound to your computer only.

```powershell
Set-Location "D:\AI\hello_ai"
$base = "http://127.0.0.1:8000"
Invoke-RestMethod "$base/health/live"
Invoke-RestMethod "$base/api/v1/rag/readiness"
```

Expect `alive`, `postgres=True` and `mongo=True`. Create the following example once.

```powershell
$doc = @{
    title = "Example support policy"
    content = "For an S1 incident, the support team sends the first update within 15 minutes."
} | ConvertTo-Json
Invoke-RestMethod "$base/api/v1/rag/documents" -Method Post -ContentType "application/json" -Body $doc
Invoke-RestMethod "$base/api/v1/rag/documents" | ConvertTo-Json
```

You should see the title, a document ID and at least one chunk. A chunk is a small piece of the document.

```powershell
$query = @{
    question = "When must the support team send the first S1 update?"
    top_k = 2
    min_score = 0.35
} | ConvertTo-Json
$hits = Invoke-RestMethod "$base/api/v1/rag/search" -Method Post -ContentType "application/json" -Body $query
$hits.sources | Format-List title,content,score
$result = Invoke-RestMethod "$base/api/v1/rag/ask" -Method Post -ContentType "application/json" -Body $query -TimeoutSec 180
$result | Format-List answer,model,status,model_calls,retrieval_latency_ms,generation_latency_ms,history_saved
$i = 0
$result.sources | ForEach-Object { $i++; "[$i] $($_.title) - $($_.content)" }
$history = Invoke-RestMethod "$base/api/v1/rag/history"
$history | Where-Object { $_.history_id -eq $result.history_id } | Select-Object history_id
```

**Success:** the answer says **within 15 minutes**, the citation points to the uploaded policy and the matching history ID is present. Search shows what was found. Ask uses that evidence to generate an answer. Try a question with no answer in the policy, such as “What is the CEO's salary?” The model should say it does not know.

### Stop the local copy

Press Ctrl+C in Window 1. Run the following there. The database volumes remain available for another session.

```powershell
docker compose -f compose.day3.yaml down
```

You can finish here. To deploy, keep Rancher Desktop running for the image build. AWS will have separate databases. Your local sample document is not copied automatically.


### Optional local configuration file

```powershell
if (!(Test-Path .env)) { Copy-Item .env.example .env }
notepad .env
python -c "from app.config import local; import os; local(); print(os.getenv('OLLAMA_MODEL'),os.getenv('OLLAMA_NUM_THREAD'))"
```

Use the values in section 3. Do not paste the PowerShell prefix into .env. Use NAME=value lines. Existing shell values take precedence. Keep the file private.

## 4. Sign in to AWS

**Window 1.** If you are new to AWS, [create an account](https://aws.amazon.com/free/) or request a sandbox from your administrator. Use [AWS Pricing Calculator](https://calculator.aws/) to estimate a Linux m7i-flex.large in Mumbai, a 40 GiB gp3 disk, a public IPv4 address, ECR storage and data transfer for your planned duration. Check [available credits](https://console.aws.amazon.com/billing/home#/freetier). Eligibility and credits vary. The deployment has no automatic shutdown.

```powershell
aws --version
session-manager-plugin --version
terraform version
```

Use an authorized lab identity with permission to manage the lab VPC, EC2, instance roles, ECR, Systems Manager and the Terraform data sources. The AWS Free plan may restrict services. Check regional availability and quota before creating anything. Do not put AWS keys in the repository.

If your organization uses [IAM Identity Center](https://docs.aws.amazon.com/cli/latest/userguide/cli-configure-sso.html), use the start URL and SSO region supplied by your administrator. The SSO region can differ from Mumbai.

```powershell
aws configure sso --profile hello-ai
aws sso login --profile hello-ai
```

If you do not have an SSO start URL, use your account’s approved [AWS CLI sign-in method](https://docs.aws.amazon.com/cli/latest/userguide/cli-chap-authentication.html) to configure a named profile. Do not create root access keys.

If you already have a working AWS CLI profile named `hello-ai`, skip that setup. Keep this exact profile name because the launchers use it.

```powershell
$env:AWS_PROFILE = "hello-ai"
$env:AWS_REGION = "ap-south-1"
$env:AWS_DEFAULT_REGION = "ap-south-1"
$env:AWS_PAGER = ""
Get-Item Env:AWS_PROFILE,Env:AWS_REGION
$account = aws sts get-caller-identity --query Account --output text
if ($account -notmatch '^[0-9]{12}$') { throw "Check AWS login" }
aws sts get-caller-identity
$dev = "infra/phase-a/environments/dev"
$tf = "-chdir=$dev"
```

AWS_PROFILE selects your saved sign-in. AWS_REGION and AWS_DEFAULT_REGION set Mumbai for the CLI and supporting tools. Compare the account and ARN with the account you intend to use. Repeat these settings in every new AWS window. If the SSO session expires, sign in again.

```powershell
aws ec2 describe-instance-type-offerings --location-type availability-zone --filters "Name=instance-type,Values=m7i-flex.large" --query "InstanceTypeOfferings[].Location" --output table
aws ec2 describe-vpcs --query "Vpcs[].CidrBlock" --output table
aws service-quotas get-service-quota --service-code ec2 --quota-code L-1216C47A --query "Quota.Value"
```

The network module needs two enabled zones offering the instance type. Check that you have two unused standard On-Demand vCPUs. The quota command reports the limit, not remaining capacity. Avoid overlap with connected networks.

## 5. Create the AWS infrastructure

Terraform reads configuration files and creates the network, server, registry and permissions. Keep the default `hello-ai-dev-phase-a` names, Mumbai region, x86 Ubuntu image, m7i-flex.large instance and 40 GiB disk for this walkthrough.

```powershell
if (!(Test-Path "$dev/terraform.tfvars")) {
    Copy-Item "$dev/terraform.tfvars.example" "$dev/terraform.tfvars"
}
notepad "$dev/terraform.tfvars"
```

Use the names already present in the example. For the 20-resource run add exactly one line, `enable_phase_a_monitoring = true`, then save. Leave it false for the 17-resource variant. Compare these values with the file and the defaults in variables.tf.

| Input | Value for this guide |
|---|---|
| Account and profile, if requested | The account shown by STS and the profile `hello-ai` |
| Region | `ap-south-1` |
| Project and environment | `hello-ai` and `dev` |
| Instance and root disk | `m7i-flex.large` and 40 GiB |
| VPC, public subnet, private subnet | `10.20.0.0/16`, `10.20.1.0/24`, `10.20.2.0/24` if available |

The server uses the public subnet to download software. The security group has no inbound rule. Both databases run inside K3s on the same server. The private subnet is reserved. Check the account and profile if present. Read `variables.tf` for required fields. Avoid overlapping VPC address ranges. Never commit `terraform.tfvars`, state, saved plans, credentials or backups.

```powershell
terraform $tf init
terraform $tf validate
terraform "$tf" fmt -check
terraform "$tf" state list
aws freetier get-account-plan-state --profile hello-ai --region us-east-1 --no-cli-pager
terraform "$tf" plan "-out=phase-a.tfplan"
if ($LASTEXITCODE) { throw "Plan failed" }
$plan = terraform "$tf" show -json "phase-a.tfplan" | ConvertFrom-Json
$resources = @($plan.resource_changes | Where-Object mode -eq 'managed')
$resources | Select-Object address,@{n='Action';e={$_.change.actions -join ','}} | Format-Table -AutoSize
if ($resources.Count -ne 20 -or @($resources | Where-Object {($_.change.actions -join ',') -ne 'create'}).Count) { throw "Review unexpected plan before proceeding" }
```

**Review before spending.** This layout defines 20 managed resources including ECR and three monitoring resources when enabled. A fresh plan should only create the intended lab resources. Stop if it proposes replacing or deleting existing infrastructure. The next command applies the saved plan immediately.

```powershell
terraform "$tf" apply "phase-a.tfplan"
if ($LASTEXITCODE -ne 0) { throw "Terraform apply failed" }
Remove-Item "$dev/phase-a.tfplan"
$node = terraform $tf output -raw phase_a_node_id
$registry = terraform $tf output -raw phase_a_registry
$repo = "hello-ai-dev-phase-a-api"
if ($node -notmatch '^i-[0-9a-f]+$' -or $registry -ne "$account.dkr.ecr.ap-south-1.amazonaws.com/$repo") {
    throw "Wrong node or repository. Check Terraform outputs."
}
aws ssm describe-instance-information --filters "Key=InstanceIds,Values=$node" --query "InstanceInformationList[].PingStatus" --output text
```
Wait for Online. Continue with the extended runner.

### Verify the new target in Windows 1

```powershell
aws ec2 describe-instances --instance-ids $node --query "Reservations[].Instances[].{ID:InstanceId,State:State.Name,Type:InstanceType,IP:PrivateIpAddress,AZ:Placement.AvailabilityZone}" --output table
$monitor = terraform "$tf" output -json phase_a_monitoring | ConvertFrom-Json
$monitor | Format-List
aws cloudwatch describe-alarms --alarm-names $monitor.alarm --query "MetricAlarms[].{Name:AlarmName,State:StateValue,Threshold:Threshold}" --output table
docker version
docker context show
```

## 6. Deploy the stack and open the remote shell

Complete the AWS setup through the Online check. Use a fresh node. In **each Windows terminal** set these values, independently confirming the 12-digit account from the AWS console. Use the profile hello-ai. If credentials have expired, renew your normal sign-in.

```powershell
Set-Location D:\AI\hello_ai
$env:AWS_PROFILE = "hello-ai"
$env:AWS_REGION = "ap-south-1"
$env:AWS_DEFAULT_REGION = "ap-south-1"
$env:HELLO_ACCOUNT = Read-Host "Expected AWS account ID"
$py = ".\.venv\Scripts\python.exe"
aws sts get-caller-identity
$tf = "-chdir=infra/phase-a/environments/dev"
$node = terraform "$tf" output -raw phase_a_node_id
if ((aws sts get-caller-identity --query Account --output text) -ne $env:HELLO_ACCOUNT) { throw "Wrong account" }
$node
```

**Windows 1**. Check the account, instance and ECR name before typing DEPLOY.

```powershell
& $py deploy/phase-a/scripts/deploy.py deploy
```

The runner builds Linux amd64 using the project's Dockerfile, publishes a unique tag, reads the ECR digest and copies a checksummed installer to your Windows clipboard. Wait for the Linux dollar prompt. Paste once and press Enter. Do not copy a different command first. Wait for the checksum to say OK. If paste fails, check whether the unit started before trying again. Never paste installer contents into chat.

**Linux**. Follow the installation until the checks finish. Ctrl+C stops the log viewer. It leaves the deployment running.

```bash
sudo journalctl -u hello-extended -n 60 -f
```

After completion press Ctrl+C. Then run the following in Linux.

```bash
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


```bash
sudo k3s kubectl get pods -A
sudo k3s kubectl get deployments,svc,pvc -n hello-ai-a
sudo k3s kubectl top nodes
sudo k3s kubectl top pods -n hello-ai-a
sudo k3s kubectl -n hello-ai-a exec deployment/ollama -- ollama ps
free -h
df -h /
```

## 7. Forward private ports and test the API

**Windows 2**. Set the variables from section 6 and leave this running. Use a separate terminal for each desired port.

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


## 8. Prometheus, Grafana and CloudWatch

In two separate Windows terminals use section 6 settings and run one command per terminal.

```powershell
& $py deploy/phase-a/scripts/deploy.py forward 19090
& $py deploy/phase-a/scripts/deploy.py forward 13000
```

Linux checks. The targets list should contain hello-ai, health up and an empty error. Grafana should report database ok. The Grafana username is admin. The final command reveals its password in the terminal, so run it privately.

```bash
curl -fsS http://127.0.0.1:19090/-/ready
curl -fsS http://127.0.0.1:19090/api/v1/targets | python3 -c 'import json,sys; print([(x["labels"].get("job"),x["health"],x["lastError"]) for x in json.load(sys.stdin)["data"]["activeTargets"]])'
curl -fsS http://127.0.0.1:13000/api/health | python3 -m json.tool
sudo k3s kubectl -n hello-ai-a get secret ext-grafana -o jsonpath='{.data.password}' | base64 -d; echo
```

Open http://127.0.0.1:13000 and select Dashboards → Hello AI. In http://127.0.0.1:19090 enter each query individually. If idle, generate requests first.

```promql
up{job="hello-ai"}
sum(rate(hello_ai_http_requests_total[2m]))
histogram_quantile(0.95, sum by (le) (rate(hello_ai_http_request_duration_seconds_bucket[5m])))
```

Windows control with 18080 forwarded. Enter WATCH at the prompt. The probe sends five readiness labels at 15-second intervals. This is a short sample. The CPU alarm is separate.

```powershell
$base = "http://127.0.0.1:18080"
Invoke-RestMethod "$base/health/live"
Invoke-RestMethod "$base/api/v1/rag/readiness"
& $py deploy/phase-a/monitoring/cloudwatch/watch.py start
$monitor = terraform "$tf" output -json phase_a_monitoring | ConvertFrom-Json
aws logs get-log-events --log-group-name $monitor.group --log-stream-name $monitor.stream --limit 10 --query "events[].{Timestamp:timestamp,Message:message}" --output table --no-cli-pager
```

## 9. Locust readiness test

Windows control. Use a separate venv. Keep the 18080 tunnel open.

```powershell
py -3.12 -m venv "$HOME\hello-load"
$load = "$HOME\hello-load\Scripts\python.exe"
& $load -m pip install "locust>=2.31,<3"
code scripts/load_testing/locustfile.py
```

Check the file contains the following final test. The initial run using connection reuse had 5 disconnects in 19 requests. The first retest with Connection close passed 9/9. The larger run passed 180/180. This supports a connection reuse issue without proving its cause.

```python
from locust import HttpUser, task, between

class Lab(HttpUser):
    wait_time = between(5, 8)

    @task
    def ready(self):
        self.client.get("/api/v1/rag/readiness", headers={"Connection": "close"}, timeout=15)
```

```powershell
& $load -m locust -f scripts/load_testing/locustfile.py --host http://127.0.0.1:18080 --web-host 127.0.0.1
```

At http://127.0.0.1:8089 use 2 users, ramp 1/s, 60 s. Reset. Then 10 users, ramp 2/s, 120 s. Stop after each interval. Average 206 ms, P95 220 ms, P99 240 ms in the final run. This was HTTP readiness through SSM. It excludes LLM inference. Ctrl+C stops Locust. For a repeatable alternative to the second UI run use the following.

```powershell
& $load -m locust -f scripts/load_testing/locustfile.py --host http://127.0.0.1:18080 --headless -u 10 -r 2 -t 120s --csv "$HOME\hello-load\ready"
```

Linux diagnostics if requests fail.

```bash
sudo journalctl -u hello-ai-tunnel --since "15 minutes ago" --no-pager | tail -40
sudo k3s kubectl logs deploy/hello-ai -c api -n hello-ai-a --since=15m | tail -50
for i in $(seq 1 20); do
  curl -sS --max-time 15 -o /dev/null -w "Request $i | HTTP %{http_code} | %{time_total}s\n" http://127.0.0.1:18080/api/v1/rag/readiness
  sleep 1
done
```

## 10. HTTPS and Swagger

**Linux**. Each command below runs from the remote working directory. Run one feature at a time. A rollout may briefly interrupt the tunnel.

```bash
sudo -i
cd /var/lib/hello-extended
```

**Private TLS**. This adds a reverse proxy in the API pod. The certificate is self-signed for localhost for seven days. Keep security group ingress empty. Copy only the public certificate text including both PEM lines into a Windows file named hello.crt in your home directory. Compare the fingerprint with the one printed on EC2. Never copy localhost.key.

```bash
bash features.sh tls
k3s kubectl get pods -n hello-ai-a
curl --cacert localhost.crt https://127.0.0.1:18443/health/live
cat localhost.crt
```

**Windows**. After section 6 settings in a new terminal run `& $py deploy/phase-a/scripts/deploy.py forward 18443`. Open https://localhost:18443/docs and log in as in section 7. Validate using the public certificate. A browser may warn until the certificate is trusted. Use the original private HTTP tunnel for Swagger if you cannot establish trust.

```powershell
curl.exe --cacert "$HOME\hello.crt" https://localhost:18443/health/live
```


## 11. Kubernetes recovery and automatic scaling

Linux root in /var/lib/hello-extended. Check memory first. Apply the HPA once. Expect 1–2 replicas with a CPU target of 70% of requests.

```bash
k3s kubectl top nodes
k3s kubectl top pods -n hello-ai-a
cat hpa.yaml
bash features.sh scale
k3s kubectl get hpa -n hello-ai-a
k3s kubectl describe hpa hello-ai -n hello-ai-a
```

**Intentional interruption in this disposable lab only.** This deletes one FastAPI pod. Check that it belongs to hello-ai before running the delete. Skip this test if anyone else is using the service.

```bash
k3s kubectl get pods -n hello-ai-a -l app=hello-ai
POD=$(k3s kubectl get pods -n hello-ai-a -l app=hello-ai -o jsonpath='{.items[0].metadata.name}')
echo "$POD"
```

```bash
k3s kubectl delete pod "$POD" -n hello-ai-a
k3s kubectl get pods -n hello-ai-a -w
```

Ctrl+C when a new name shows 2/2 Running. A port forward can disconnect during replacement. Retry health checks after a few seconds. If necessary run `systemctl restart hello-ai-tunnel ext-hello-ai`.

```bash
k3s kubectl rollout status deployment/hello-ai -n hello-ai-a --timeout=180s
curl -fsS http://127.0.0.1:18080/health/live
curl -fsS http://127.0.0.1:18080/api/v1/rag/readiness
curl -fsS --cacert localhost.crt https://127.0.0.1:18443/health/live
k3s kubectl get pvc -n hello-ai-a
```

### Rotate credentials if exposed

This was recommended during the run. Completion was not confirmed. On a running deployment replace exposed credentials before further use. Do not repeat the old values. A fresh lab generates new credentials. If the original cluster is gone, do not rebuild it for rotation. Replace any reused credentials elsewhere.

```bash
python3 - <<'PY'
import base64,json,secrets,subprocess
for name,field in [('ext-docs','password'),('phase-keys','reader')]:
    data=base64.b64encode(secrets.token_hex(32).encode()).decode()
    subprocess.run(['k3s','kubectl','-n','hello-ai-a','patch','secret',name,'--type=merge','--patch-file=/dev/stdin'],
                   input=json.dumps({'data':{field:data}}),text=True,check=True)
PY
bash features.sh restart
systemctl restart ext-hello-ai
```

## 12. Authenticated inference and scale-out

Linux root, same directory. Reads the current reader key inside the node. The five synthetic questions create new history entries. Review the answers for 12 minutes, 2 minutes, 15 minutes, unknown salary and both policy values respectively. HTTP success alone does not verify accuracy.

```bash
cd /var/lib/hello-extended
python3 - <<'PY'
import time,statistics
from verify import call
questions=[
 "What is the heartbeat alert threshold?",
 "How often are vehicle heartbeats checked?",
 "What is the S1 initial support update deadline?",
 "What is the CEO's annual salary?",
 "What is the heartbeat alert threshold and when must the initial S1 support update be sent?"
]
times=[]
for q in questions:
    try:
        start=time.monotonic()
        r=call('/api/v1/rag/ask',dict(question=q,top_k=3,min_score=0.35),role='reader')
        times.append(time.monotonic()-start)
        print(q,round(times[-1],2))
        for field in ['answer','model','model_calls','retrieval_latency_ms','generation_latency_ms','history_saved']:
            print(field,r.get(field))
        print([s['title'] for s in r['sources']])
    except Exception as exc:
        print('FAILED',type(exc).__name__)
print('Success',len(times),'Failed',len(questions)-len(times))
if times:
    print('Mean, median, max seconds:',*[round(f(times),2) for f in (statistics.mean,statistics.median,max)])
PY
```

**Synthetic CPU test.** Run once on an idle lab. This uses CPU for 90 seconds inside the API container. It may slow requests. It tests the autoscaler, not model throughput.

```bash
k3s kubectl exec -n hello-ai-a deployment/hello-ai -c api -- python -c '
import time
end=time.monotonic()+90
while time.monotonic()<end:
    sum(i*i for i in range(10000))
print("CPU test completed")
' &
watch -n 5 'k3s kubectl get hpa -n hello-ai-a; k3s kubectl get pods -n hello-ai-a -l app=hello-ai; k3s kubectl top pods -n hello-ai-a'
```

Press Ctrl+C to exit watch. Allow the CPU task to finish. Leave HPA enabled and wait for automatic scale-down. The observed run went from 1 to 2 and back to 1. At 990m CPU, utilization was 900% of the combined 110m request. A stabilization interval kept two replicas briefly after the load stopped.

```bash
k3s kubectl get hpa -n hello-ai-a -w
```

Press Ctrl+C at one replica. Check for both SuccessfulRescale events.

```bash
k3s kubectl describe hpa hello-ai -n hello-ai-a
k3s kubectl get pods -n hello-ai-a
```

## 13. OpenAI and Ollama on AWS

### What passed

FastAPI returned `PASS OpenAI gpt-5.1` through the authenticated verification script. The comparison sent three synthetic zero-shot questions to each provider through `POST /api/v1/ai/chat`. All six calls completed. RAG and embeddings continued using Ollama. The test exercised explicit provider selection. Automatic failover was outside its scope.

| AWS result | Ollama · qwen3:1.7b | OpenAI · gpt-5.1 |
|---|---:|---:|
| Completed | 3/3 | 3/3 |
| Mean elapsed time | 6.620 s | 2.604 s |
| Median elapsed time | 5.973 s | 2.320 s |
| Total input tokens | 149 | 113 |
| Total output tokens | 136 | 264 |
| Combined tokens | 285 | 377 |

The mean difference was 4.016 seconds per question, or 60.66% lower latency for OpenAI in this sample. Ollama ran first. Three prompts per provider cannot establish steady-state capacity, answer quality or reliable tail latency. Tokenizers and answer lengths differ.

**Estimated API cost for these three OpenAI calls** was $0.00278125 using the [GPT-5.1 reference rates](https://developers.openai.com/api/docs/models/gpt-5.1) used for this run. The calculation is `(113 × $1.25 + 264 × $10) / 1,000,000` assuming uncached input. Excludes smoke tests, local calls and AWS costs. Verify current rates before a rerun.

### Local baseline before AWS provisioning

The earlier local CSV contained one RAG explanation per model. Qwen took 7.515 s with 50 input and 51 output tokens. GPT-5.1 took 3.652 s with 37 input and 115 output tokens. These single requests are separate from the three-question AWS averages.

For a future run, start the local services in section 3. Stop the old FastAPI process. In Windows 1 enter a private key at the masked prompt. Restarting the application is necessary to pick up the changed environment. Stop with Ctrl+C when finished. The cleanup block removes the temporary key from that process.

```powershell
$env:ENABLE_OPENAI = "true"
$env:OPENAI_MODEL = "gpt-5.1"
$secureKey = Read-Host "OpenAI project key" -AsSecureString
try {
    $env:OPENAI_API_KEY = ([Net.NetworkCredential]::new("",$secureKey).Password).Trim()
    python scripts/local.py
} finally {
    Remove-Item Env:OPENAI_API_KEY -ErrorAction SilentlyContinue
    Remove-Variable secureKey -ErrorAction SilentlyContinue
    $env:ENABLE_OPENAI = "false"
}
```

In Windows 2 run from the project root. This makes one billable OpenAI request. UTF-8 preserves punctuation in the CSV.

```powershell
$rows = foreach ($provider in 'ollama','openai') {
    $body = @{provider=$provider;mode='zero_shot';question='Explain Retrieval Augmented Generation in exactly three sentences.'} | ConvertTo-Json
    $timer = [Diagnostics.Stopwatch]::StartNew()
    $r = Invoke-RestMethod 'http://127.0.0.1:8000/api/v1/ai/chat' -Method Post -ContentType 'application/json' -Body $body -TimeoutSec 180 -ErrorAction Stop
    $timer.Stop()
    if ($r.provider -ne $provider -or !$r.answer) { throw "Unexpected provider or empty response" }
    [PSCustomObject]@{Provider=$r.provider;Model=$r.model;ModelCalls=$r.model_calls;InputTokens=$r.input_tokens;OutputTokens=$r.output_tokens;LatencyMs=$r.latency_ms;TotalSeconds=$timer.Elapsed.TotalSeconds;Answer=$r.answer}
}
New-Item -ItemType Directory -Force benchmarks/results | Out-Null
$rows | Export-Csv "benchmarks/results/providers_$(Get-Date -Format yyyyMMdd_HHmmss).csv" -NoTypeInformation -Encoding UTF8
$rows | Format-List
```

### Activate the provider on a running AWS lab

Only for a future deployment after section 6. Linux root in the EC2 Session Manager terminal. Use a restricted project key in a private session. Never paste it at a normal shell prompt or into chat. The activation script adds the ext-openai Secret and permits outbound public HTTPS for the API pod through ext-external. This policy is broader than just the OpenAI hostname. Keep the test window short.

```bash
cd /var/lib/hello-extended
bash features.sh openai gpt-5.1
```

At the hidden key prompt paste the raw key once and press Enter. Nothing echoes. Wait for the rollout before continuing. Check names and presence only.

```bash
k3s kubectl -n hello-ai-a rollout status deploy/hello-ai --timeout=420s
k3s kubectl -n hello-ai-a get secret ext-openai -o name
k3s kubectl -n hello-ai-a get networkpolicy ext-external
k3s kubectl -n hello-ai-a exec deploy/hello-ai -c api -- python -c '
import os
k=os.getenv("OPENAI_API_KEY","")
print("Enabled",os.getenv("ENABLE_OPENAI"),"Model",os.getenv("OPENAI_MODEL"))
print("Key present",bool(k),"Contains whitespace",any(c.isspace() for c in k))
'
python3 verify.py paid
```

Expected output is `PASS OpenAI gpt-5.1`. The last command makes one billable request. If it fails, use the diagnostic table below and disable access before leaving the session.

| Symptom encountered | Diagnosis and next action |
|---|---|
| No journal entries, missing K3s and port 18080 refused | Verify the correct EC2 instance. Check that the installer was pasted at the remote prompt and produced a successful archive checksum before watching logs. |
| API returns 503 | Inspect the provider error class with the command below. A 503 alone does not identify the cause. |
| Unauthenticated /v1/models returns 401 | The pod reached the API. This check does not validate the application key. |
| Authenticated SDK returned 401 invalid_api_key | The key supplied to the pod was rejected. Disable access, verify the intended project credential, reactivate via the masked prompt and rerun verification. The subsequent smoke test passed. |

```bash
k3s kubectl logs deploy/hello-ai -n hello-ai-a -c api --since=10m | grep -E 'error_type|503'
k3s kubectl -n hello-ai-a exec deploy/hello-ai -c api -- python -c '
import urllib.request,urllib.error
try:
    print(urllib.request.urlopen("https://api.openai.com/v1/models",timeout=15).status)
except urllib.error.HTTPError as e:
    print("Unauthenticated HTTP status",e.code)
'
```

### Reproduce the six-request benchmark

Linux root in the same directory. This sends three additional billable OpenAI requests. The verifier reads the application key internally. Only synthetic questions should be used. This repeat saves a timestamped JSON file to avoid overwriting earlier results.

```bash
python3 - <<'PY'
import json,statistics,time
from verify import call
questions=[
 "Explain Retrieval Augmented Generation in exactly three sentences.",
 "Explain Kubernetes in exactly two sentences.",
 "What is the difference between embeddings and vector databases? Answer in three sentences."
]
rows=[]
for provider in ("ollama","openai"):
    for q in questions:
        t=time.monotonic()
        try:
            r=call("/api/v1/ai/chat",dict(provider=provider,mode="zero_shot",question=q))
            if r["provider"]!=provider or not r["answer"].strip():
                raise ValueError("Unexpected provider or answer")
            row={k:r.get(k) for k in ("provider","model","answer","model_calls","input_tokens","output_tokens","latency_ms")}
            row.update(question=q,total_seconds=round(time.monotonic()-t,3))
            rows.append(row)
        except Exception as exc:
            print(provider,"FAILED",type(exc).__name__)
path="aws_provider_comparison_"+str(int(time.time()))+".json"
with open(path,"x",encoding="utf-8") as f:
    json.dump(rows,f,indent=2)
print(path)
for provider in ("ollama","openai"):
    group=[r for r in rows if r["provider"]==provider]
    times=[r["total_seconds"] for r in group]
    print(provider,len(group),"of 3 completed")
    if times:
        print("Mean and median seconds",statistics.mean(times),statistics.median(times))
        for key in ("input_tokens","output_tokens"):
            vals=[r[key] for r in group]
            print(key,sum(vals) if None not in vals else "unreported")
if len(rows)!=6:
    raise SystemExit("Incomplete comparison")
PY
```

The original run used `aws_provider_comparison.json`. Before destruction copy the JSON from a private terminal into a local UTF-8 file under benchmarks/results and compare the checksum. The database backup excludes this file. A local copy of the full AWS report was not confirmed. The summary above preserves the supplied figures.

```bash
ls -lt aws_provider_comparison*.json
report=$(ls -t aws_provider_comparison*.json | head -1)
sha256sum "$report"
cat "$report"
```

For a byte-exact manual transfer, run `base64 -w0 "$report"; echo` on Linux. Copy only the encoded output. On Windows, paste the following block into the terminal first. At the first prompt paste the encoded line. At the second prompt enter the hash. Keep the clipboard private.

```powershell
$encoded = Read-Host "Paste the single base64 line here"
$expected = (Read-Host "Benchmark SHA256").Trim()
$dest = Join-Path $HOME "aws_provider_comparison_$(Get-Date -Format yyyyMMdd_HHmmss).json"
[IO.File]::WriteAllBytes($dest,[Convert]::FromBase64String($encoded))
if ((Get-FileHash $dest).Hash -ne $expected) { throw "Benchmark checksum mismatch" }
Get-Content $dest -Raw | ConvertFrom-Json | Group-Object provider | Select-Object Name,Count
```

### Disable and test provider isolation

Recommended before teardown. The transcript confirms infrastructure destruction but does not establish that these separate checks ran. After a failed test also execute the off command. Remove or revoke the dedicated project key at the provider if it is no longer needed. Deleting a Kubernetes Secret does not revoke the provider credential.

```bash
bash features.sh off
k3s kubectl -n hello-ai-a get secret ext-openai --ignore-not-found -o name
k3s kubectl -n hello-ai-a get networkpolicy ext-external --ignore-not-found -o name
k3s kubectl -n hello-ai-a exec deploy/hello-ai -c api -- python -c '
import os
assert os.getenv("ENABLE_OPENAI")=="false" and not os.getenv("OPENAI_API_KEY")
print("Provider disabled and key absent")
'
```

Both name lookups should return nothing. Stop if any check fails. Then verify that an OpenAI request receives 403 and explicit Ollama selection still succeeds.

```bash
python3 - <<'PY'
from verify import call
body=dict(mode="zero_shot",question="Say hello.")
call("/api/v1/ai/chat",dict(body,provider="openai"),code=403)
r=call("/api/v1/ai/chat",dict(body,provider="ollama"))
assert r["provider"]=="ollama" and r["answer"]
print("PASS disabled provider rejected and Ollama available")
PY
```

## 14. Final backup and restore drill

Stop all test traffic. Linux root in /var/lib/hello-extended. This creates temporary restore databases. Continue only after both database checks and the restore drill pass. The temporary export listener lasts 20 minutes.

```bash
cd /var/lib/hello-extended
bash retry.sh
ls -lh /var/lib/hello-a14/verified.tgz
tar -tf /var/lib/hello-a14/verified.tgz
sha256sum /var/lib/hello-a14/verified.tgz
```

Windows control, with section 6 settings. Use the latest 64-character hash only. The script opens its own SSM tunnel. Store the archive securely outside the repository.

```powershell
$hash = (Read-Host "Latest verified.tgz SHA256").Trim().ToLowerInvariant()
if ($hash -notmatch '^[a-f0-9]{64}$') { throw "Invalid checksum format" }
& $py deploy/phase-a/scripts/deploy.py export $hash
if ($LASTEXITCODE) { throw "Export failed" }
$backup = "$HOME\HelloAI-backups\$hash.tgz"
Get-Item $backup | Select-Object Name,Length,LastWriteTime
if ((Get-FileHash $backup -Algorithm SHA256).Hash -ne $hash) { throw "Backup mismatch" }
$entries = @(tar -tf $backup)
$entries
foreach ($n in 'postgres.dump','mongo.jsonl','verified.txt') { if ($entries -notcontains $n) { throw "Missing $n" } }
tar -xOf $backup verified.txt
```

The archive covers database data. It does not preserve model files, Git changes, logs, secrets or Terraform state. Save any separate reports before destroying the server.

## 15. Preview, destroy and verify

**Windows control.** Save target IDs in this terminal before removal. Keep the Terraform state and provider lock file. The next block only previews deletion.

```powershell
$node = terraform "$tf" output -raw phase_a_node_id
$monitor = terraform "$tf" output -json phase_a_monitoring | ConvertFrom-Json
$network = terraform "$tf" output -json phase_a_network | ConvertFrom-Json
$volumes = @(aws ec2 describe-instances --instance-ids $node --query 'Reservations[].Instances[].BlockDeviceMappings[].Ebs.VolumeId' --output json | ConvertFrom-Json)
& $py deploy/phase-a/scripts/deploy.py plan
if ($LASTEXITCODE) { throw "Review cleanup errors" }
```

In this run the plan showed 0 add, 0 change, 20 destroy. Verify the specific node, account, region, VPC, ECR repository and image list. Stop if they differ from your intended lab. Close Locust and tunnel windows with Ctrl+C. Exit the Linux root shell and SSM shell with exit twice. Keep Windows control open.

**Irreversible.** Skip this if already destroyed. The next command deletes the listed ECR images and the infrastructure including the EC2 disk and monitoring logs. It generates a fresh plan. Review it again before typing DESTROY PHASE A. Never apply the temporary remove.tfplan by hand.

```powershell
& $py deploy/phase-a/scripts/deploy.py destroy $hash
if ($LASTEXITCODE) { throw "Cleanup incomplete. Check errors and state." }
```

### Post-destroy verification

Run these checks even if the deletion succeeded. If using a new PowerShell window, set the profile, region and tf variables again without reading the deleted Terraform outputs. The last three optional checks require IDs captured before deletion.

```powershell
$env:AWS_PROFILE = "hello-ai"
$env:AWS_REGION = "ap-south-1"
$tf = "-chdir=infra/phase-a/environments/dev"
aws sts get-caller-identity
terraform "$tf" state list
aws ec2 describe-instances --filters "Name=tag:Name,Values=hello-ai-dev-phase-a-node" --query "Reservations[].Instances[].{ID:InstanceId,State:State.Name}" --output table
aws ecr describe-repositories --repository-names hello-ai-dev-phase-a-api
aws cloudwatch describe-alarms --alarm-name-prefix "hello-ext-" --query "MetricAlarms[].AlarmName"
aws logs describe-log-groups --log-group-name-prefix "/hello-ai/extended/" --query "logGroups[].logGroupName"
aws freetier get-account-plan-state --region us-east-1 --no-cli-pager
if ($node) { aws ec2 describe-instances --instance-ids $node --query 'Reservations[].Instances[].State.Name' }
if ($network.vpc_id) { aws ec2 describe-vpcs --filters "Name=vpc-id,Values=$($network.vpc_id)" --query 'Vpcs[].VpcId' }
foreach ($v in $volumes) { if ($v) { aws ec2 describe-volumes --filters "Name=volume-id,Values=$v" --query 'Volumes[].VolumeId' } }
```

Expect empty managed state, instance terminated or absent, RepositoryNotFoundException, and no matching lab alarm, log group, VPC or volumes. Authorization errors do not establish deletion. Review billing again later. Shared OIDC and earlier CI roles may exist outside this state.

### Recorded final teardown and separate CI role

The final run returned the following output.

```text
Apply complete! Resources: 0 added, 0 changed, 20 destroyed.
Remaining Terraform state:
If configured, remove the separate CI role as documented.
```

Terraform reported an empty state. This scope excludes the optional GitHub publishing role created by CI_role.py. The post-teardown IAM check returned `NoSuchEntity` for `hello-ai-dev-phase-a-ci` in the queried account. No further deletion was required for this role. The result does not establish whether the role was ever created. Leave the shared GitHub OIDC provider in place.

For a future audit, verify the account and check the role in Windows PowerShell.

```powershell
aws sts get-caller-identity --profile hello-ai
aws iam get-role --profile hello-ai --role-name hello-ai-dev-phase-a-ci --query "Role.{Name:RoleName,Tags:Tags,LastUsed:RoleLastUsed}"
```

NoSuchEntity means this role is absent in the selected account. AccessDenied leaves the question open. If still needed for publishing, leave it in place. Only to retire this dedicated role, disable the GitHub PHASE_A_PUBLISH variable, verify the owner tag HelloAI-A17 and check the account and role name in the script. The command below requires a typed confirmation. Keep the shared GitHub OIDC provider.

```powershell
python deploy/phase-a/ops/CI_role.py remove
```

## 16. Git review and handoff • v1.4.0 proposed

Windows from D:\AI\hello_ai. Review all new files including the final Locust change and Terraform monitoring. Leave personal notes, backups, .env, tfvars, plans and state out of Git.

```powershell
git status --short
git branch -vv
git log --oneline --decorate -5
git diff --stat
git tag
python -m unittest discover -s tests
python deploy/phase-a/tests/test_guard.py
python deploy/phase-a/tests/test_integration_layout.py
python -m pip check
git add -- docs/phase-a/commands.md
git diff --cached --stat
git diff --cached --check
git diff --cached --name-only | Select-String '(^|/)\.env$|\.tfstate|\.tfvars$|\.tfplan$|\.pem$|\.key$|\.tgz$'
git diff --cached
```

Only if the tests and staged review pass, and you intend to publish the remaining changes, use the following commands. Skip the commit if the changes are already committed.

```powershell
git commit -m "Document Phase A OpenAI validation, provider comparison and teardown"
git push origin phase-a/openai-integration
```

Verify the workflow includes phase-a/openai-integration before relying on a branch check. The earlier test filter included phase-a/extended. Run local tests and review the pull request into main. Publishing to ECR and merging a release are separate decisions.
