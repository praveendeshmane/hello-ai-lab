## A18 retry only
From the repository root run python "$ops\Retry_A18.py" with $ops pointing to the extracted v2 directory. Paste once at the remote $ prompt. Follow sudo journalctl -u hello-a18-retry -n 40 -f and use the export instructions below. No need to run Run.py for this retry.

# Hello AI • Phase A14–A19
Windows 11, Python 3.12, hello-ai profile, ap-south-1, current Phase A instance and original A13 stack only. Use synthetic data. No Terraform apply in the normal run. EC2, storage, network and GitHub usage can consume credits or incur costs. Stop when finished.

## Start at D:\AI\hello_ai on phase-a/self-hosted-llm
Extract the ZIP into a fresh folder. Keep this folder together. Close any previous local SSM forwarding by pressing Ctrl+C in its terminal. Pause writes during the lab. Run the following from your project root after extracting to Downloads\Hello_AI_A14_A19.

    $ops = "$HOME\Downloads\Hello_AI_A14_A19"
    python "$ops\test_guard.py"
    python "$ops\Run.py"

Run.py defaults to the original pinned A13 image. For a later CI release supply both the approved tag and digest. Never rerun the old A8 installer over this security overlay. Wait for the Linux $ prompt. Paste the clipboard ONCE without copying other text first, then Enter. After systemd-run starts:

    sudo journalctl -u hello-a14-run -n 60 -f

Ctrl+C leaves the log viewer. If the install fails, check the last messages, then use:

    sudo k3s kubectl -n hello-ai-a get pods
    sudo k3s kubectl -n hello-ai-a describe deployment hello-ai
    sudo journalctl -u hello-ai-tunnel -n 15 --no-pager

Do not share credentials. A failed initial rollout can leave the previous API active. Keep the endpoint private. Fix the failing step before retrying. A rollback to an unguarded revision removes authentication. For a previous secured CI release, use Run.py with that prior tag and digest. If a rollout is stuck, check rollout history first. Use kubectl rollout undo only to a known secured revision.

## A14
The Kubernetes patch loads guard.py through a versioned ConfigMap. Keys are generated once in the phase-keys Secret. Nothing writes them to Git. Anonymous GET is allowed for live, ready and RAG readiness only. The reader key permits listing documents, search and ask. Admin permits all routes including docs and history. Both keys are shared service identities. The 30 requests per minute budget is per role per process and resets on restart. This is not user-level isolation. No public ingress or new TLS certificate. Keep SSM. Kubernetes network policies target API ingress, API egress and data pod ingress. Host port forwarding and node probes are expected to work. Verify enforcement on your cluster before relying on it. The observer Role has read access to workload metadata, not Secrets. The app ServiceAccount has no role binding and token mounting stays off. Admins of the node or cluster remain trusted.

The original A13 runner has no API key and should now receive 401. To use a key from a trusted Linux shell without printing it:

    reader=$(sudo k3s kubectl -n hello-ai-a get secret phase-keys -o jsonpath='{.data.reader}' | base64 -d)
    printf 'X-API-Key: %s\n' "$reader" | curl -fsS -H @- http://127.0.0.1:18080/api/v1/rag/documents
    unset reader

## A15–A16
Local systemd checks every two minutes. No CloudWatch or external alerting. Inspect failures and six serial requests from the EC2 loopback. Compare only with similarly measured tests. These are smoke timings, not a capacity test. REVIEW requires inspection.

    sudo journalctl -u hello-a15 -n 40 --no-pager
    sudo systemctl list-timers hello-a15.timer
    sudo cat /var/lib/hello-a14/performance.jsonl

## A18 export immediately after the restore drill
The job uses pg_dump and MongoDB Extended JSON, restores isolated temporary databases, compares Postgres row fingerprints and MongoDB document contents and removes temporary DBs. It does not back up credentials, models, MongoDB users, special collection options or the cluster. Only use on this synthetic lab. The application stays online. Quiesce other writers to avoid inconsistent data. Temporary files and previous backup directories are root-only on the same disk. The loopback exporter is available for 20 minutes at a random-looking SHA256 path. Treat that hash as private while the exporter runs. To restart the export window on the node after a successful drill:

    sudo sha256sum /var/lib/hello-a14/verified.tgz
    sudo systemctl restart hello-a18-export || sudo systemd-run --collect --unit=hello-a18-export --property=RuntimeMaxSec=20min /usr/bin/python3 /var/lib/hello-a14/export.py

In a second Windows PowerShell at the repository root:

    $ops = "$HOME\Downloads\Hello_AI_A14_A19"
    $hash = Read-Host "Paste only the latest 64-character SHA256 before verified.tgz"
    python "$ops\Finish.py" export $hash

The unencrypted archive is saved outside Git under $HOME\HelloAI-backups. Protect it on an encrypted drive. Export again after any further deployment. For recovery, restore to a clean staging instance with pgvector and the existing hello_ai and ragapp roles. Review remote/backup.sh for the tested isolated restore commands. Validate the rows before any service cutover. There is no automatic live overwrite or disaster failover.

## A17 optional GitHub publication, then operator-approved delivery
Do this before teardown if exercising CI. The live A14–A18 script does not publish or change GitHub. The workflow is supplied as a template. In GitHub create environment phase-a, restrict deployment branches to phase-a/self-hosted-llm and configure reviewers if supported. Keep PHASE_A_PUBLISH unset initially. Check any other workflows that run on push. In PowerShell:

    $dest = "deploy/phase-a/ops"
    if (Test-Path $dest) { throw "Review existing ops folder first" }
    if (Test-Path .github/workflows/phase-a.yml) { throw "Workflow exists" }
    New-Item -ItemType Directory -Force $dest,.github/workflows | Out-Null
    Copy-Item "$ops\remote" $dest -Recurse
    Copy-Item "$ops\*.py","$ops\README.md" $dest
    Copy-Item "$ops\phase-a.yml" .github/workflows/
    git add deploy/phase-a/ops .github/workflows/phase-a.yml
    git diff --cached --stat
    git diff --cached --check

Review the staged files before committing. Push only when ready.

    git commit -m "Phase A14-A19 hardening, checks, delivery, restore drill and guarded teardown"
    git push origin phase-a/self-hosted-llm

After the test job succeeds, copy only the exact repo:...:environment:phase-a subject printed by the identity job. The existing GitHub OIDC provider must already exist in AWS. The role helper stops if missing or subject format differs. Do not weaken the trust condition. From the project root:

    $subject = Read-Host "Exact phase-a environment subject"
    python "$ops\CI_role.py" $subject

Review the policy. CREATE CI ROLE creates a separate IAM publisher role outside Terraform. Set GitHub repository Actions variables PHASE_A_ROLE to the printed ARN and PHASE_A_PUBLISH to true. Push an approved change on the Phase A branch to run tests and publish. Manual dispatch requires the workflow on the default branch. Use the exact Run.py command in the job summary after checking out that build commit. This is gated CD via interactive SSM because Run Command failed in this account. The job cannot deploy directly. Export a fresh backup after that run. If CI setup fails, do not delete shared OIDC providers.

## A19 deliberately separate
Disable PHASE_A_PUBLISH, wait for publishes to finish, and close tunnel sessions. If you created the dedicated publisher role, remove it with the following command. Leave shared Day 6 resources alone.

    python "$ops\CI_role.py" remove

From the original checkout with the original Terraform state, review a preview first.

    python "$ops\Finish.py" plan

Only when finished, with the latest verified backup on Windows, run:

    python "$ops\Finish.py" destroy $hash

Review the new plan and all ECR digests. Typing DESTROY PHASE A permanently deletes every listed Phase A image first, then applies the saved destruction plan. This removes the EC2 node, its local volumes and all Phase A data. ECR deletion cannot be rolled back if Terraform fails. The helper requires exactly the original 17 managed addresses. On a mismatch or partial cleanup, inspect state and plan manually. Never delete Terraform state to resolve a failure.

    terraform "-chdir=infra/phase-a/environments/dev" state list
    aws ec2 describe-instances --instance-ids i-0161fd77c1b7f6ac8 --region ap-south-1 --profile hello-ai --query "Reservations[].Instances[].State.Name"
    aws ecr describe-repositories --repository-names hello-ai-dev-phase-a-api --region ap-south-1 --profile hello-ai
    aws freetier get-account-plan-state --region us-east-1 --profile hello-ai

Expect empty managed state, terminating/terminated instance and RepositoryNotFoundException. Check billing later. This does not clean other stacks, accounts or regions.
