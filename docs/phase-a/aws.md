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

Use the names already present in the example. Save it before closing. Compare these values with the file and the defaults in variables.tf.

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
terraform $tf plan -out=phase-a.tfplan
```

**Review before spending.** This layout defines 17 managed resources including ECR. A fresh plan should only create the intended lab resources. Stop if it proposes replacing or deleting existing infrastructure. The next command applies the saved plan immediately.

```powershell
terraform $tf apply phase-a.tfplan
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
Wait for Online. Continue with deploy/phase-a/scripts/deploy.py.
