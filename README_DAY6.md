# Hello AI — Day 6: AWS, Terraform, GitHub Actions and CI/CD

Windows 11 + VS Code + PowerShell 5.1 | AWS only | Temporary, approved lab

This incremental update preserves the Day 5 application, container image
definition and Kubernetes manifests. Extract into D:\AI\hello_ai, retaining
all existing Day 1–5 files. It adds infrastructure and automation, not new
business logic. Application version remains 0.5.0.

**Day 6 goal:** run a tested release of the existing API on one EC2 instance
using a private ECR repository, Terraform and a manually approved CD flow.
The AWS instance will run the HTTP API only. PostgreSQL, MongoDB, Ollama,
RAG and agents were exercised locally on Day 3–5; their cloud migration is
not part of this small/low-cost instance. No EKS, RDS, NAT gateway, load
balancer, public API ingress or OpenAI calls. The GitHub workflow publishes
an immutable image and does not deploy infrastructure automatically.

## Phase 0 — Cost and authorization gate (read first)

Proceed with local files, validation and GitHub CI first. **Do not create
AWS resources, push an ECR image, or run terraform apply until you have
confirmed your account plan, current regional pricing and budget.** This guide
does not create any AWS or GitHub resource on your behalf.

Ask/confirm with your trainer:
- AWS region (example is Tokyo, ap-northeast-1; change only after checking pricing).
- AWS account Free/Paid plan, available credits and expiration; eligible services.
- Maximum spend and session duration (planned maximum 120 minutes).
- You have permission to create the dedicated IAM role, ECR repository and VPC
  in a personal learning account, not a production or school/company account.
- GitHub private repository and remaining Actions allowance. Private Actions
  usage is included only within plan allowances; check billing and set a
  stop-usage budget where available before enabling workflows.

Official pricing:
- AWS account plans: https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/free-tier-plans.html
- AWS calculator: https://calculator.aws/
- EC2: https://aws.amazon.com/ec2/pricing/on-demand/
- EBS: https://aws.amazon.com/ebs/pricing/
- ECR: https://aws.amazon.com/ecr/pricing/
- Public IPv4: https://aws.amazon.com/vpc/pricing/
- GitHub Actions billing: https://docs.github.com/en/actions/concepts/billing-and-usage

Illustrative pre-credit two-hour planning example, NOT a current Tokyo quote:
if EC2 t3.small costs USD 0.03/hr, public IPv4 USD 0.005/hr, gp3 USD 0.12/GB-month,
and one 1 GB ECR image USD 0.10/GB-month, the simplified estimate is about
USD 0.076 (compute 0.06 + IPv4 0.01 + EBS 0.0053 + ECR 0.0003). Actual regional
rates, billing minimums, image size, taxes, data transfer, enhanced scanning,
retained resources, currency exchange and charges from other services may
change the amount. This is not a hard cap. Use the AWS calculator and
your Billing console before approval. Free cannot be guaranteed.

Set a small account billing alert chosen with your budget (actual spend +
forecast where eligible). AWS Budgets notifications are delayed and do NOT
automatically prevent charges. The lab uses standard T3 CPU credits; CPU
throttling is preferable to surplus-credit charges. The guest schedules a
best-effort shutdown/terminate in 120 minutes, but cloud-init failures can
prevent that. Always explicitly terraform destroy and verify all resources.

## Phase 1 — Local environment and tools (PowerShell)

Use the existing VS Code PowerShell terminal:

    Set-Location D:\AI\hello_ai
    .\.venv\Scripts\Activate.ps1
    python --version
    git --version
    docker version
    terraform version
    aws --version
    session-manager-plugin --version

You need Git, Terraform >= 1.8, AWS CLI v2, Session Manager plugin and your
existing Rancher Desktop Moby engine (not Docker Desktop). If missing, check
company installation policy first. Official downloads:
https://developer.hashicorp.com/terraform/install
https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html
https://docs.aws.amazon.com/systems-manager/latest/userguide/session-manager-working-with-install-plugin.html
https://git-scm.com/download/win

Winget alternatives if permitted (verify the package IDs on your PC first):

    winget search --id Hashicorp.Terraform -e
    winget search --id Amazon.AWSCLI -e

Restart the terminal after installing. Existing Kubernetes workloads can be
left as-is, or scaled down in hello-ai-lab only if you need RAM; do not remove
their PVCs, models or images. Port-forward locally on 8081 for the AWS lab so
port 8000 can continue serving Rancher Desktop.

    python -m pip install -r requirements.txt
    python -m unittest discover -s tests -v

Expected 64 tests (57 existing + 7 Day 6 static checks). No AWS request.
All prior tests should still pass. The package doesn't change the API version.

## Phase 2 — Git and GitHub (no AWS deployment)

Create a new **private** GitHub repository under your own account, e.g.
hello-ai-lab, without a generated README or license. Only use synthetic
learning code/data and only a repository you are authorized to publish to.
Do not push corporate code, logs, credentials, OpenAI keys, real data,
Terraform state or existing unrelated files. Existing repository? Check the
remote before modifying anything; do not overwrite it or force push.

    git status
    git remote -v

If this folder is not already a Git repo, initialize it:

    git init -b main

If older Git does not accept -b, initialize and set the branch to main only
for the new, empty repo. The publisher trusts main, not other branches.

Review the new .gitignore. It excludes .env, venv, Terraform .tfvars, plans
and state, private key files and benchmark results. Ignore rules do NOT
untrack files already committed; inspect tracked files and remove secrets
from history/rotate them if accidentally committed. Do not post them in chat.

Stage only the known lab paths, not a blanket git add of your computer:

    git add -- .gitignore .dockerignore Dockerfile requirements.txt requirements-load.txt app tests scripts sample_docs db k8s compose.day3.yaml compose.day5.yaml README.md README_DAY2.md README_DAY3.md README_DAY4.md README_DAY5.md README_DAY6.md benchmarks/cases.json locustfile.py infra/day6 .github/workflows
    git diff --cached --name-only
    git diff --cached --stat
    git status

Inspect the staged diff; confirm no credentials, account settings or private
data. If a named path is missing, correct the list before continuing.
Configure your Git author identity if required, then:

    git commit -m "Day 6: AWS Terraform and CI CD"
    git remote add origin https://github.com/YOUR_OWNER/YOUR_PRIVATE_REPO.git
    git push -u origin main

Replace the URL with the real repository. If origin already exists, do not
add another or change it blindly; check it and use approved remote. Authenticate
through Git Credential Manager/browser (no token in command history).

## Phase 3 — Continuous integration (CI)

GitHub -> repository -> Actions -> Hello AI CI.
The supplied .github/workflows/ci.yml runs on push/main, pull requests targeting
main and manual dispatch. Check Actions billing before push.

Pipeline steps:
1. Checkout with read-only repository permission.
2. Set up Python 3.12.
3. Run all unit/config tests without paid inference.
4. Build Linux/amd64 image.
5. Start the container on runner loopback, verify root/health/runtime, clean up.

No AWS credentials are needed. Image is not uploaded. The runner uses GitHub
Actions' normal included usage where available. On failure examine the job
log; fix code and push a new commit rather than bypassing tests.

Optional: in GitHub repository Settings -> Rules/Rulesets (availability varies),
protect main and require successful CI. Only trusted users should be able to
modify workflows or main. Actions use reviewed major version tags in this lab;
pin full audited commit SHAs for production and keep dependencies updated.

## Phase 4 — Terraform validation (no AWS resource creation)

Terraform describes desired infrastructure (HCL), tracks managed resources
in state, and builds a preview plan before apply. This lab uses two roots:
- infra/day6/registry — ECR and restricted GitHub OIDC publisher IAM role.
- infra/day6/compute — temporary VPC, subnet, IGW, route, SG, instance role
  and EC2 running a published ECR digest.

From project root:

    terraform fmt -recursive infra/day6
    terraform -chdir=infra/day6/registry init -backend=false
    terraform -chdir=infra/day6/registry validate
    terraform -chdir=infra/day6/compute init -backend=false
    terraform -chdir=infra/day6/compute validate

Provider downloads need Internet access; these commands do not deploy AWS
resources. Keep the lock files in Git, not .terraform directories.
If init/validate fails, stop and show the error. The local state backend is
intentional for this single-operator lab. State is sensitive; keep it local,
not in GitHub, and don't delete it before cleanup. Do not run applies in
parallel.

## Phase 5 — AWS identity and OIDC preparation (approval checkpoint)

STOP if Phase 0 cost and permission questions are not answered.
Check configured profiles and identity (no secret keys pasted):

    aws configure list-profiles
    $env:AWS_PROFILE = "YOUR_EXISTING_PROFILE"
    aws sts get-caller-identity
    $region = "ap-northeast-1"

Replace profile/region with approved values. If using default credentials,
use the correct existing default profile. Prefer an IAM Identity Center
profile and short-lived login; do not create an access key for root.
If using SSO, aws sso login --profile YOUR_EXISTING_PROFILE. You need
authorization for the scoped learning stack and SSM session. Account ID
is not a password but do not disclose it unnecessarily. Terraform checks
the account ID explicitly so it cannot deploy to the wrong account.

The OIDC provider is account-wide, so do NOT create a duplicate or let a
temporary stack delete a provider used by other apps. Check:

    aws iam list-open-id-connect-providers

If token.actions.githubusercontent.com exists, reuse it after checking
it has sts.amazonaws.com client ID. Otherwise (approved lab account only),
create it in IAM -> Identity providers -> Add provider -> OpenID Connect:
- Provider URL: https://token.actions.githubusercontent.com
- Audience: sts.amazonaws.com

The trusted IAM role is scoped to EXACT owner/repo and main branch, with
GetAuthorizationToken plus ECR upload actions for one repository only.
Do not use wildcard repo/branch trust or long-lived AWS access keys as
GitHub secrets. Reference:
https://docs.github.com/en/actions/how-tos/secure-your-work/security-harden-deployments/oidc-in-aws

## Phase 6 — ECR registry with Terraform

In VS Code, copy the registry variable template and edit it manually:

    Copy-Item infra/day6/registry/example.tfvars.example infra/day6/registry/terraform.tfvars

Fill aws_region, aws_account_id, github_repository (OWNER/REPO, exact case),
repository_name (default hello-ai-day6; choose dedicated suffix if collision).
Do not use any existing production repository. Use the same name/region in all
subsequent steps.

    terraform -chdir=infra/day6/registry init
    terraform -chdir=infra/day6/registry plan -out=registry.tfplan
    terraform -chdir=infra/day6/registry show -no-color registry.tfplan

Read the plan: 1 ECR repo + 1 role + 1 inline role policy, shared OIDC read only.
No EC2, RDS, EKS, external endpoints or database resources. Inspect free-tier
eligibility and current pricing. If anything unexpected is created, stop.
**Only after explicit budget approval**, apply that exact reviewed plan:

    terraform -chdir=infra/day6/registry apply registry.tfplan
    terraform -chdir=infra/day6/registry output

Note repository_name and github_role_arn. ECR uses immutable tags and encryption
with AES256. It does not auto-delete images; cleanup explicitly below.
Check account-level scanning settings; don't enable paid enhanced scanning
for this lab. ECR storage may incur charges after images are pushed.

## Phase 7 — Continuous delivery (manual published image)

In GitHub repository Settings -> Secrets and variables -> Actions -> Variables,
create these repository variables (ordinary identifiers, not credentials):
- AWS_ACCOUNT_ID = your verified 12-digit account id
- AWS_REGION = approved region
- AWS_ROLE_ARN = exact Terraform github_role_arn output
- ECR_REPOSITORY_NAME = exact Terraform repository_name output

GitHub -> Actions -> Hello AI CD - publish image to ECR -> Run workflow
-> main branch -> Run workflow. It is intentionally workflow_dispatch only.
Confirm allowance and ECR budget first. It runs tests, builds and smoke-tests
container, assumes the ECR publisher role with OIDC, pushes a unique
git-commit/run/attempt tag, and records its immutable image digest in
the workflow Summary. It cannot create or deploy EC2.

Record the SHA256 digest, not the tag alone:

    $repo = terraform -chdir=infra/day6/registry output -raw repository_name
    aws ecr describe-images --repository-name $repo --region $region --query 'imageDetails[].{Digest:imageDigest,Size:imageSizeInBytes,Tags:imageTags}' --output table

Compare the digest to the job summary. If AccessDenied, inspect the exact OIDC
subject/audience, role permissions, AWS account, region, and the selected
main branch; do not broaden role permissions or paste access keys.

## Phase 8 — Terraform EC2 deployment (separate approval checkpoint)

Before applying, make a short cost estimate for actual region, image size,
t3.small 2 vCPU/2 GiB RAM, 16 GiB gp3, one public IPv4, and maximum 120 min.
The API alone runs on this size. It will not run a full GenAI stack.
Start the lab only when you can stay and clean up immediately. If account
credits/eligibility are unclear, stop after Phase 7 or Phase 4.

    Copy-Item infra/day6/compute/example.tfvars.example infra/day6/compute/terraform.tfvars

Fill real account, region, repository_name, published SHA256 image_digest and
lab_minutes (30–120). The state is separate from ECR. The code reads the AL2023
x86_64 AMI from an AWS public SSM parameter. EC2 uses IMDSv2, encrypted gp3 with
delete-on-termination, standard CPU credits, and a scoped ECR pull policy.
Public subnet + internet gateway permits outbound SSM/registry/package access;
there are NO inbound rules and no SSH key. The public IPv4 can still cost money.
The API port is bound to 127.0.0.1 on EC2.

    terraform -chdir=infra/day6/compute init
    terraform -chdir=infra/day6/compute plan -out=compute.tfplan
    terraform -chdir=infra/day6/compute show -no-color compute.tfplan

Inspect every resource. Expect one VPC, subnet, internet gateway, route table
and association, SG, IAM role, SSM policy attachment, ECR inline policy,
instance profile and one EC2. No NAT, ALB, EKS, RDS or ingress. Verify the
image digest. No apply if you have unexpected costs/resources.

After approval only:

    terraform -chdir=infra/day6/compute apply compute.tfplan
    $instanceId = terraform -chdir=infra/day6/compute output -raw instance_id
    aws ec2 describe-instances --instance-ids $instanceId --region $region --query 'Reservations[].Instances[].{ID:InstanceId,State:State.Name,Type:InstanceType,PublicIP:PublicIpAddress}' --output table
    aws ssm describe-instance-information --region $region --filters "Key=InstanceIds,Values=$instanceId" --query 'InstanceInformationList[].{ID:InstanceId,Ping:PingStatus}' --output table

Wait a few minutes for EC2 and SSM registration; do not add inbound SSH
or expose the port to troubleshoot. The bootstrap installs Docker, pulls the
exact digest from ECR using the instance role, logs out of ECR and starts
the API. No provider secrets go into user_data. The guest schedules a
shutdown/termination as a secondary safety guard; not a cost guarantee.

## Phase 9 — Live API URL via AWS Systems Manager (SSM)

In Windows PowerShell with the same AWS_PROFILE and region:

    aws ssm start-session --target $instanceId --region $region --document-name AWS-StartPortForwardingSession --parameters 'portNumber=8000,localPortNumber=8081'

Keep that terminal running. This requires the Session Manager plugin and
operator IAM access to the instance and SSM document.
Open browser: http://127.0.0.1:8081/docs
Other terminal:

    Invoke-RestMethod http://127.0.0.1:8081/
    Invoke-RestMethod http://127.0.0.1:8081/health/live
    Invoke-RestMethod http://127.0.0.1:8081/health/ready
    Invoke-RestMethod http://127.0.0.1:8081/api/v1/runtime

Expect Hello World, alive, ready and version 0.5.0. Use port 8081 deliberately:
localhost 8000 may be the existing Rancher K8s port-forward. The ECR-published
image is deployed to AWS; the browser uses an authenticated private tunnel.
It is not a public API URL. RAG readiness can return false for both databases,
as they are intentionally not deployed. No cloud AI inference claimed.

Troubleshooting: Ctrl+C tunnel, then use SSM shell (if your policy permits):

    aws ssm start-session --target $instanceId --region $region

Then in Linux (not PowerShell):

    sudo cloud-init status --long
    sudo tail -100 /var/log/cloud-init-output.log
    sudo systemctl status docker --no-pager
    sudo docker ps -a
    sudo docker logs hello-ai --tail 50
    curl -fsS http://127.0.0.1:8000/health/live
    exit

If registration fails, check instance status, instance profile, SSM Agent,
outbound connectivity and account permission. Do not grant broad admin access
or open SSH. If failed after a few minutes, terminate the stack instead of
leaving paid resources running.

## Phase 10 — Mandatory cleanup (immediately after the test)

Even if deployment fails or the timer terminates the instance, clean up with
Terraform. Don't stop the instance and assume storage is free. Keep the state.
From project root and correct profile/region:

    terraform -chdir=infra/day6/compute plan -destroy -out=compute-destroy.tfplan
    terraform -chdir=infra/day6/compute show -no-color compute-destroy.tfplan
    terraform -chdir=infra/day6/compute apply compute-destroy.tfplan

Only if you created the compute stack. The plan must delete only this lab.
Do not delete account-wide infrastructure. Verify:

    aws ec2 describe-instances --region $region --filters "Name=tag:Project,Values=hello-ai-day6" "Name=instance-state-name,Values=pending,running,stopping,stopped" --query 'Reservations[].Instances[].InstanceId' --output table
    aws ec2 describe-volumes --region $region --filters "Name=tag:Project,Values=hello-ai-day6" --output table
    terraform -chdir=infra/day6/compute state list

Review the EC2 console (instances, volumes, network interfaces, VPC) and
Billing console for residual lab resources; root volumes may not carry the
same tag, so verify attached volume IDs rather than relying on tags alone.
If destroy fails, fix the specific failure before leaving the lab.

Delete just the lab ECR release(s) and registry (after all consumers are
gone). Registry has force_delete=false deliberately. In the ECR console,
verify the dedicated repository, delete its images by digest, then:

    terraform -chdir=infra/day6/registry plan -destroy -out=registry-destroy.tfplan
    terraform -chdir=infra/day6/registry show -no-color registry-destroy.tfplan
    terraform -chdir=infra/day6/registry apply registry-destroy.tfplan
    terraform -chdir=infra/day6/registry state list

Do not delete any other repository. If you created the shared OIDC provider,
leave it if any other trusted roles use it. Only remove it with approval if
you are sure it was created solely for this lab and no roles depend on it.
Remove the obsolete GitHub repo AWS variables or leave workflow disabled
until Day 7. Verify billing after usage is processed; delayed billing may
show charges later. Keep the code and state separately; do not commit state.
Day 7 can recreate the same stack with new approval and a new release.

## Day 6 interview checkpoints

- IAM user vs role vs temporary credentials; OIDC avoids access keys in CI.
- ECR is a registry, Docker image is the artifact, EC2 is compute.
- VPC/subnet/routes/security groups; no inbound rule; SSM for private access.
- Terraform init, fmt, validate, plan, apply, state, drift, destroy; separate
  registry and compute lifecycle; never commit state.
- CI detects regressions; CD publishes a deployable release. This workflow
  uses manual delivery/approval, not automatic production deployment.
- Deploy immutable image digest; keep former release digest for rollback
  while active, not mutable latest. Day 7 explores rollback/monitoring.
- Cost: public IPv4, compute, storage and transfer can be billable. Budget
  alerts are not spending caps. Remove resources, verify Billing.
- AWS small API deployment is distinct from local Kubernetes full RAG stack.

Record actual results: local tests, GitHub CI, Terraform validate, AWS plan
review, ECR publish, EC2/SSM API live test and cleanup. Mark cloud steps
"skipped/budget not approved" if you only do local validation; don't claim a
live AWS deployment until it succeeds.
