# Hello AI • Phase A command runbook
**Windows 11 · PowerShell · Rancher Desktop · AWS Mumbai · single-node K3s**

The December 25 run ended with destruction reported complete. You can read this guide without running anything. Starting a fresh deployment uses AWS resources again. Never paste this entire file into a terminal. Run one block at a time and stop after any error.

| Where | What to run |
|---|---|
| Windows 1 | Repository, Terraform, Docker build, deployment and interactive Session Manager shell |
| Windows 2–5 | One foreground forwarding session per port. Leave each open during its test. |
| Windows control | API requests, CloudWatch, Locust, backup and cleanup. Use the settings in section 6. |
| Linux | At the remote dollar prompt. Use sudo -i only where instructed. The root prompt ends in #. |

**Observed results.** 94 regression tests, five layout tests and the guard check passed before the monitoring change. Terraform created 20 resources. Six workloads ran. Eleven application checks passed. CloudWatch recorded five ready messages. The final HTTP readiness trial handled 180 requests with zero failures. Pod replacement and HPA 1 → 2 → 1 succeeded. Five sequential authenticated calls completed, averaging 7.50 s, median 5.59 s, maximum 12.23 s. The downloaded backup matched the SHA-256. The AWS OpenAI call was skipped. The Git release and post-destroy resource inventory were not confirmed in the transcript.

**Guide order** • 1–3 local setup • 4–5 AWS provisioning • 6–7 application and tunnels • 8–10 monitoring, load and TLS • 11–12 recovery and inference • 13 optional OpenAI • 14–15 backup and destruction • 16 Git.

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

Use your existing repository. The integrated work may still be uncommitted. Keep local changes. For a fresh clone only, first confirm the branch was pushed with the integrated files.

```powershell
# Fresh clone only, skip on the existing laptop
git clone --branch phase-a/extended https://github.com/praveendeshmane/hello-ai-lab.git D:\AI\hello_ai
```

```powershell
Set-Location D:\AI\hello_ai
git status --short
git branch -vv
git log --oneline -5
git tag
if ((git branch --show-current) -ne 'phase-a/extended') { throw "Check your branch and save local changes first" }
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
| OpenAI and tracing flags | Keep optional external model calls and tracing disabled for this walkthrough. |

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

## 13. Optional OpenAI call • skipped in the completed AWS run

Skip to section 14 to reproduce the session. This is the originally planned test only. It requires a running cluster and a fresh provider credential. Check your account's model availability and spending limit before use. Do not send a key in chat. If you already destroyed AWS, leave this step for a future approved deployment.

**OpenAI**. Optional and billable. The following Linux commands allow outbound TCP 443 to public IPv4 addresses for the whole API pod. This is broader than a provider hostname allowlist. Enter a restricted project key only in a private, unrecorded terminal. Use a supported model in your account. The test sends one synthetic chat prompt. RAG remains on Ollama. Disable access immediately after testing, including after errors. Rotate a key if exposed.

```bash
bash features.sh openai gpt-5.1
python3 verify.py paid
bash features.sh off
```


If the test fails, still run `bash features.sh off`. Check that ext-openai and ext-external are absent. This test covers the chat endpoint only.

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

## 16. Git review and handoff • completion unconfirmed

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
git add -- .env.example .github/workflows/phase-a.yml README.md app/config.py requirements-local.txt scripts/local.py scripts/load_testing/ deploy/phase-a/ docs/phase-a/ infra/phase-a/environments/dev/monitoring.tf infra/phase-a/modules/monitoring/main.tf
if (Test-Path .gitattributes) { git add -- .gitattributes }
git diff --cached --stat
git diff --cached --check
git diff --cached --name-only | Select-String '(^|/)\.env$|\.tfstate|\.tfvars$|\.tfplan$|\.pem$|\.key$|\.tgz$'
git diff --cached
```

Only if the tests and staged review pass, and you intend to publish the remaining changes, use the following commands. Skip the commit if the changes are already committed.

```powershell
git commit -m "Phase A: integrate monitoring, private TLS, autoscaling and deployment checks"
git push origin phase-a/extended
```

Check the branch test job before opening a pull request into main. Publishing to ECR and merging a release are separate decisions.
