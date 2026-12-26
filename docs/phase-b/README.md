# Managed inference with Amazon Bedrock in Mumbai or US East

Run steps 1–2 without cloud credentials. Step 3 checks your AWS account. Step 4 is the first paid inference. Stop there if you only want to try the models. Steps 5–9 deploy and remove the hosted lab.

## Choose your target before starting

[Architecture and failure handling](architecture.md). The default offline setup targets Mumbai with Qwen3. Only use US East for live requests if approved for your data. Changing AWS_REGION alone does not select the Phase B target. Keep a single deployment per checkout. Destroy and verify it in the original account and region before changing target. The IAM role name is shared across regions.

| PHASE_B_REGION | PHASE_B_MODEL | Embeddings |
|---|---|---|
| ap-south-1 | qwen.qwen3-32b-v1:0 | Titan V2 |
| us-east-1 | amazon.nova-micro-v1:0 | Titan V2 |
| us-east-1 | amazon.nova-lite-v1:0 | Titan V2 |

For offline Nova testing in the current PowerShell window, run the following after activating the environment. For Mumbai use the first table row instead. No AWS changes occur.

```powershell
$env:PHASE_B_REGION = 'us-east-1'
$env:PHASE_B_MODEL = 'amazon.nova-micro-v1:0'
$env:AWS_REGION = $env:PHASE_B_REGION
$env:AWS_DEFAULT_REGION = $env:PHASE_B_REGION
python scripts/phase_b.py config
```

## What runs where

| Mode | Browser and API | Retrieval and history | Inference |
|---|---|---|---|
| offline | Windows | Python memory | Deterministic fixtures |
| direct | Windows | Python memory | Bedrock |
| lambda | Windows | Lambda + DynamoDB | Bedrock |

```mermaid
flowchart TD
  B[Browser or PowerShell] -->|HTTP 127.0.0.1 port 8010| A[Local FastAPI]
  A -->|Direct HTTPS 443| R
  A -->|Signed Invoke HTTPS 443| L
  subgraph Target [Selected AWS region]
    L[Lambda engine.handler] -->|GetItem and PutItem| D[DynamoDB]
    L -->|HTTPS 443| R[Bedrock runtime]
    R -->|InvokeModel| T[Titan Text Embeddings V2]
    R -->|Converse| G[Nova or Qwen3]
    L --> C[CloudWatch logs and Errors alarm]
  end
```

This is a single-operator lab. The AWS entry point requires IAM authorization. There is no public function URL, inbound server port, customer VPC, NAT gateway, EC2, SSM tunnel or Kubernetes dependency. The browser needs your running local API. Keep it on loopback. Anyone with access to this local service could trigger calls while live mode is enabled. Use synthetic questions only. Existing Phase A routes remain separate.

## 1. Prepare Windows

Install Python 3.12 with the Python launcher, Git, AWS CLI v2 and Terraform 1.5 or newer. Run from the repository root. Use a separate environment to preserve Phase A dependency versions.

```powershell
Set-Location D:\AI\hello_ai
py -3.12 -m venv "$HOME\hello-b-venv"
& "$HOME\hello-b-venv\Scripts\Activate.ps1"
python -m pip install -r requirements-phase-b.txt
python -m pip check
aws --version
terraform version
& .\deploy\phase-b\Check.ps1
```

Check runs 20 unit/API tests, six offline cases and Terraform validation. Validation downloads the AWS provider and builds runtime.zip without applying resources. If PowerShell blocks activation, set `$env:Path = "$HOME\hello-b-venv\Scripts;$env:Path"` for this window. You can run the tests separately with the following commands.

```powershell
python -m unittest discover -s tests -p 'test_phase_b*.py' -v
python scripts/phase_b.py eval
python scripts/phase_b.py validate
```

## 2. Try Swagger

```powershell
python scripts/phase_b.py serve
```

Open [Swagger](http://127.0.0.1:8010/docs). Expand POST seed, choose **Try it out**, then **Execute**. Expect three documents. Run POST ask. Or use a second PowerShell window with the following commands.

```powershell
$base = 'http://127.0.0.1:8010'
$b = "$base/api/v1/bedrock"
Invoke-RestMethod "$base/health/live"
Invoke-RestMethod "$b/status"
Invoke-RestMethod "$b/seed" -Method Post
$body = @{question='What is the heartbeat alert threshold?'; top_k=2} | ConvertTo-Json
Invoke-RestMethod "$b/search" -Method Post -ContentType application/json -Body $body
$r = Invoke-RestMethod "$b/ask" -Method Post -ContentType application/json -Body $body -TimeoutSec 180
$r | Format-List
$r.sources | Format-Table title,document_id,score
Invoke-RestMethod "$b/history/$($r.history_id)"
```

Expect 12 consecutive minutes. Citation [1] refers to the first returned source. POST chat takes the same body and skips retrieval. GET /openapi.json describes the API. Offline status fixture means simulated text. Stop the server with Ctrl+C before changing mode. Memory resets when the process exits. Each CLI evaluation seeds its own index.

## 3. Check identity and access

Back in the activated terminal, use your configured profile. For IAM Identity Center refresh expired credentials with `aws sso login --profile hello-ai` if applicable. Do not paste keys into the source or terminal history.

```powershell
$env:AWS_PROFILE = 'hello-ai'
if (!$env:PHASE_B_REGION) { $env:PHASE_B_REGION = 'ap-south-1' }
$env:AWS_REGION = $env:PHASE_B_REGION
$env:AWS_DEFAULT_REGION = $env:PHASE_B_REGION
$env:HELLO_ACCOUNT = Read-Host 'Expected AWS account ID (12 digits)'
aws sts get-caller-identity
aws freetier get-account-plan-state --region us-east-1 --no-cli-pager
python scripts/phase_b.py check
```

The Free Tier account lookup uses the billing endpoint only. Workloads stay in Mumbai or US East. These process variables disappear when you close PowerShell. Repeat activation and identity setup in a new window. The CLI checks STS against your expected account. Use a clean profile session without AWS credential environment overrides.

You need Bedrock GetFoundationModel, optionally GetFoundationModelAvailability, and InvokeModel on both regional models. For deployment use a sandbox identity allowed to manage the six resources below, pass the execution role to Lambda and invoke the function. Reading logs requires logs:FilterLogEvents and export requires dynamodb:Scan. The function itself gets narrowly scoped permissions in main.tf. No OpenAI account, API key or OLLAMA variables are used.

## 4. Verify real access before deployment

Review [Bedrock prices](https://aws.amazon.com/bedrock/pricing/), [generation model and terms](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-amazon-nova-micro.html) and [embedding model](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-amazon-titan-text-embeddings-v2.html). Region support does not guarantee Free plan eligibility, model permissions, credits or quotas. A first invocation may activate model access. This package has no hard spending cap. If ¥100 is a strict limit and you cannot confirm charges, remain offline.

```powershell
python scripts/phase_b.py probe
```

Type PROBE only after reviewing costs. Expect 512 dimensions and generated text status. This makes one Titan and one generation call. It writes a 24-hour local marker under benchmarks/results. Stop on denial. Do not upgrade your plan automatically. Optional direct evaluation costs up to nine embedding calls and six generations per run.

```powershell
$env:PHASE_B_LIVE = 'YES'
python scripts/phase_b.py eval --mode direct
```

Type EVAL. Review CSV answers against the sources. For interactive testing use `python scripts/phase_b.py serve --mode direct` and repeat step 2. Every real generation requests up to 768 output tokens. Estimate model cost from input and output token counts at their respective rates plus embedding tokens, including seed and probe. Add storage, Lambda, logs, alarms and any guardrail charges separately.

### Optional cost estimates

Before starting the API, probing or deploying, enter your selected region and model prices from the AWS pricing page. Use USD per million tokens. Multiply a per-thousand price by 1000. Supply all three values or leave them all unset. Recheck rates whenever you switch models.

```powershell
$env:PHASE_B_INPUT_USD_M = Read-Host 'Generation input USD per million'
$env:PHASE_B_OUTPUT_USD_M = Read-Host 'Generation output USD per million'
$env:PHASE_B_EMBED_USD_M = Read-Host 'Titan input USD per million'
python scripts/phase_b.py config
```

Cost is the sum of each count times its rate divided by one million. The API reports estimated_usd for live chat and ask. A null estimate means unavailable. Evaluation totals include seed tokens. Terraform captures rates in the function environment at deployment. Neither the estimate nor the probe limits spending. The original probe marker is ignored. Always run a new probe with the selected settings after AWS verification. Transient retries may add calls.

## 5. Deploy once

```powershell
python scripts/phase_b.py plan
python scripts/phase_b.py deploy
```

Deploy generates a fresh plan. Check the account and six creates on a new installation. Expect one DynamoDB table, one Lambda function, its IAM role and inline policy, a CloudWatch log group and an Errors alarm. Type CREATE PHASE B only if the plan matches. No existing Phase A resource is required. Local state lives in infra/phase-b/environments/dev. Keep it until teardown. Do not commit state, runtime.zip, plans or account-specific output. The wrapper permits creates or deletes in their respective steps and refuses updates and replacements. On partial failure inspect Terraform state before retrying or destroying.

Optional guardrail setup before probe and plan uses an existing versioned same-region guardrail. Set both pairs in the same window. Omit this block for the default lab. The guardrail applies to generation only. It is separately managed and remains after destroy.

```powershell
$env:PHASE_B_GUARDRAIL_ARN = Read-Host 'Existing guardrail ARN'
$env:PHASE_B_GUARDRAIL_VERSION = Read-Host 'Published numeric version'
$env:TF_VAR_guardrail_arn = $env:PHASE_B_GUARDRAIL_ARN
$env:TF_VAR_guardrail_version = $env:PHASE_B_GUARDRAIL_VERSION
```

## 6. Verify Lambda

```powershell
$env:PHASE_B_LIVE = 'YES'
python scripts/phase_b.py status --mode lambda
python scripts/phase_b.py smoke
python scripts/phase_b.py serve --mode lambda
```

Type SMOKE for the hosted seed and threshold question. Verify mode lambda and a supported answer. Repeat step 2 from another terminal. Seed should now report reused. Stop the server after testing. If the direct test worked but Lambda fails, inspect the function role, runtime logs and model permissions. HTTP 409 means seed first. HTTP 422 means invalid input or settings. HTTP 503 indicates a dependency or provider failure. For throttling stop and check quotas. For a timeout inspect logs before retrying because a call may already have incurred charges.

## 7. Measure and monitor

```powershell
python scripts/phase_b.py eval --mode lambda
python scripts/phase_b.py compare --mode lambda
python scripts/phase_b.py logs
aws cloudwatch describe-alarms --alarm-names hello-ai-phase-b-dev-errors --query 'MetricAlarms[].StateValue'
Get-ChildItem benchmarks\results\phase_b*
```

EVAL checks thresholds, frequency, support, pilot, two policies and an unknown fact. REVIEW means inspect the wording, evidence and citations manually. Checks do not prove semantic correctness. COMPARE makes three paid chat calls and saves JSON with per-call timing and usage. Compare identical prompts across providers and separate cold starts. Earlier Phase A means were 6.620 s for Ollama and 2.604 s for external OpenAI over three calls each. Treat those as historical context only.

The Lambda alarm tracks uncaught execution errors and has no notification destination. Handled provider failures appear in logs. The CLI reads up to 30 log events. Inspect CloudWatch Lambda Invocations, Duration, Errors and Throttles as well. Logs retain one day. History stores operation metadata without question text or answers. DynamoDB TTL schedules history expiry after one day. Deletion can lag. Local reports can contain generated text.

## 8. Export and rebuild

```powershell
python scripts/phase_b.py export
```

Stop requests first. This reads the small table and verifies the local JSON round trip. Retain the printed SHA-256 separately. The file contains vectors and history metadata. Keep it outside Git. After a fresh deployment, smoke rebuilds the index from app/phase_b/aurora.json. This is a rebuild of the synthetic corpus. Old history remains archived and is not automatically imported. The three fixed documents share a single DynamoDB item. Lambda ranks them by cosine similarity in memory. Use a dedicated search index for a growing corpus. Phase A vectors are incompatible and stay untouched.

## 9. Destroy and verify

```powershell
python scripts/phase_b.py destroy
terraform "-chdir=infra/phase-b/environments/dev" state list
aws lambda get-function-configuration --function-name hello-ai-phase-b-dev --query FunctionName
aws dynamodb describe-table --table-name hello-ai-phase-b-dev --query Table.TableName
aws iam get-role --role-name hello-ai-phase-b-dev --query Role.RoleName
aws logs describe-log-groups --log-group-name-prefix /aws/lambda/hello-ai-phase-b-dev --query 'logGroups[].logGroupName'
aws cloudwatch describe-alarms --alarm-names hello-ai-phase-b-dev-errors --query 'MetricAlarms[].AlarmName'
Remove-Item Env:PHASE_B_LIVE -ErrorAction SilentlyContinue
```

Review the deletion plan and type DELETE PHASE B. Expect empty state, resource-not-found errors for Lambda and DynamoDB, NoSuchEntity for IAM and empty lists for logs and alarms. AccessDenied is inconclusive. Check billing later. This removes the lab resources only. It does not cancel model access, remove existing guardrails or delete local reports. No separate CI role is created.

## 10. Submit the branch

```powershell
git add -- app/phase_b/*.py app/phase_b/aurora.json scripts/phase_b.py tests/test_phase_b*.py requirements-phase-b.txt deploy/phase-b/Check.ps1 docs/phase-b/*.md .github/workflows/phase-b.yml infra/phase-b/environments/dev/main.tf infra/phase-b/environments/dev/.gitignore
git add -- infra/phase-b/environments/dev/.terraform.lock.hcl
git diff --cached --check
git diff --cached --stat
git commit -m "Update configurable Bedrock chat and RAG lab with Lambda, DynamoDB and offline checks"
git push -u origin phase-b/amazon-bedrock
```

Stage the lock file after validation creates it. Review staged paths before committing. Open a pull request into main. The included workflow tests and validates without AWS credentials or deployment. Record actual live results before tagging a release.
