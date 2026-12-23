# Hello AI — Day 7: Observability, CloudWatch, rollback and interview

Final day | Windows / VS Code / PowerShell 5.1 | Rancher Desktop Moby | AWS optional

Extract this incremental update into D:\AI\hello_ai, retaining Days 1–6.
It changes the application version to 0.7.0, adds HTTP request telemetry,
a bounded benchmark, optional local Prometheus, optional AWS CloudWatch Logs,
and regression tests. It corrects the Day 6 unsupported OIDC v4 input
(allowed-account-ids) while retaining the actual STS account guard.
If you already edited publish-ecr.yml or other files, review the merge and keep
your tested repo-specific configuration; never copy secrets into the repository.

**Cloud scope:** your Day 6 deployment was tested and cleaned up. No AWS
resources are created automatically by this update. Local monitoring and
rollback are the required Day 7 exercises. CloudWatch is an optional new
short AWS API-only session, after verifying the actual region, account
credits, and your remaining ¥100 lab budget. Do not leave infrastructure
running overnight, and do not create EKS, NAT gateways or RDS.

## Phase 1 — Regression testing

    Set-Location D:\AI\hello_ai
    .\.venv\Scripts\Activate.ps1
    python -m pip install -r requirements.txt
    python -m unittest discover -s tests -v

Expected: 74 tests (64 previous + 10 new). The Day 5 runtime test now uses
the current application version. Tests verify counters, histogram, request IDs,
privacy, 404 and 500 handling, benchmark bounds, local Prometheus configuration,
and opt-in CloudWatch IAM/configuration. No paid inference or cloud call.

**Validation scope:** actual live local HTTP smoke test performed with Python
Uvicorn in the package build environment: 30/30 successful runtime requests,
p95 24.1 ms, zero transport errors, correlated log and metrics scrape verified.
This is one synthetic measurement of the non-LLM HTTP endpoint, not a promise
about your machine or inference performance. Docker build, Kubernetes
rollout/Prometheus and Terraform provider validation/live CloudWatch must be
performed by you in your environment.

## Phase 2 — Deploy the new version to local Kubernetes

Before building, verify Rancher Desktop is Moby and the node is Ready. Check disk
space; preserve old hello-ai:day5 images and all DB/model PVCs.

    Get-PSDrive C,D
    docker version
    docker image ls hello-ai
    kubectl --context rancher-desktop get nodes -o wide
    kubectl --context rancher-desktop -n hello-ai-lab get deployment,pods,svc

Use the full kubectl command, not a session-dependent klab function.
If Day 5 Deployment is missing, restore its manifest in the existing
hello-ai-lab namespace per README_DAY5.md. Do NOT create a second DB stack or
delete claims. If scaled to zero, resume only the API for this exercise.

    kubectl --context rancher-desktop -n hello-ai-lab scale deployment hello-ai --replicas=1
    kubectl --context rancher-desktop -n hello-ai-lab rollout status deployment/hello-ai --timeout=180s
    $oldImage = kubectl --context rancher-desktop -n hello-ai-lab get deployment hello-ai -o jsonpath='{.spec.template.spec.containers[0].image}'
    $oldImage
    docker image inspect $oldImage
    kubectl --context rancher-desktop -n hello-ai-lab rollout history deployment/hello-ai

Record the working revision and image tag. If it is missing locally, do not
start a rollback test until you have a known-good local image. Do not overwrite
the old image tag with the new code.

    docker build -t hello-ai:day7 .
    docker image inspect hello-ai:day7
    kubectl --context rancher-desktop -n hello-ai-lab set image deployment/hello-ai api=hello-ai:day7
    kubectl --context rancher-desktop -n hello-ai-lab rollout status deployment/hello-ai --timeout=180s
    kubectl --context rancher-desktop -n hello-ai-lab get pods -o wide

Start / restart port-forward in a separate terminal:

    kubectl --context rancher-desktop -n hello-ai-lab port-forward svc/hello-ai 8000:80 --address 127.0.0.1

Expected version 0.7.0 in the test terminal:

    Invoke-RestMethod http://127.0.0.1:8000/api/v1/runtime
    Invoke-RestMethod http://127.0.0.1:8000/health/live

http://127.0.0.1:8000/docs displays the API. If port 8000 is occupied, use another
local port (e.g. 8080) and adapt every manual URL. For temporary standalone
testing without Kubernetes use a different port, e.g.
docker run --rm -p 127.0.0.1:18000:8000 hello-ai:day7
and point the benchmark at port 18000. Do not start duplicate DBs or models.

## Phase 3 — Logs, request correlation and health

The app now generates a random X-Request-ID on each non-probe HTTP request.
It records JSON completion logs to stdout, including time, route template,
HTTP method, status, duration, request ID and instance. It does NOT record
request/response body, raw path, query string, client IP, auth headers or
credentials in those logs. Third-party exception/diagnostic logs and tracing
may contain additional details; this is not a guarantee against all PII
leakage. Keep synthetic data only. Docker disables Uvicorn raw access logging.

    $response = Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8000/api/v1/runtime
    $response.Headers["X-Request-ID"]
    $response.Content
    kubectl --context rancher-desktop -n hello-ai-lab logs deployment/hello-ai --tail=30

Find the same ID in the JSON log:

    $rid = $response.Headers["X-Request-ID"]
    kubectl --context rancher-desktop -n hello-ai-lab logs deployment/hello-ai --tail=100 | Select-String $rid

When multiple replicas are running, query label-matched logs instead of a
single selected deployment pod:

    kubectl --context rancher-desktop -n hello-ai-lab logs -l app=hello-ai --tail=30 --prefix=true

Exercise 404 and validation error without triggering a real model:

    curl.exe -i http://127.0.0.1:8000/not-a-real-route
    Invoke-RestMethod http://127.0.0.1:8000/health/ready

The unknown route logs as __unmatched__, preventing unbounded metric labels.
Readiness/liveness/startup and metrics scrape traffic are excluded from the
HTTP request telemetry to avoid probe noise. The RAG dependency readiness
endpoint is NOT excluded; it can return 503 when dependencies are absent.
A 404 or 422 is a client error (4xx), not a server error (5xx).

Request ID correlates request logs, but is not a distributed tracing span.
Production distributed tracing requires instrumentation/propagation and
controlled export (e.g. OpenTelemetry). Day 7 does not create a tracing backend.

## Phase 4 — Metrics and benchmark

    curl.exe -s http://127.0.0.1:8000/metrics

Expected metric prefixes:
- hello_ai_http_requests_total{route,method,status_class}
- hello_ai_http_request_duration_seconds_bucket{route,method,le}
- hello_ai_http_request_duration_seconds_count and _sum

Counters accumulate since process start, histogram buckets measure distribution,
and each replica has its own counters. Labels use route templates and finite
method/status classes; request IDs are never metric labels. No public metrics
port. Production should restrict metrics access with network policy/auth.

    python scripts/observe_day7.py --base-url http://127.0.0.1:8000 --requests 30 --concurrency 2

This generates bounded synthetic GET /api/v1/runtime requests (max 100,
concurrency up to 4, loopback only). It returns success rate, transport errors,
5xx count, throughput, and nearest-rank p50/p95/p99 client latency. It does not
exercise RAG, model accuracy or token throughput. Example SLO for this small
test is 99% successful requests and p95 under 500 ms. A 30-request sample is
not sufficient evidence for a monthly SLO. For AI routes, use your Day 4
benchmarks separately to measure retrieval quality, time-to-first-token
where streaming is implemented, model latency and token/cost use.

## Phase 5 — Optional Prometheus monitoring (local, no cloud)

Skip if memory or storage is tight. The optional Prometheus image is an extra
download. The manifest creates a lightweight Pod, ConfigMap, ClusterIP UI
Service and a headless Service for per-Pod DNS target discovery. No RBAC
permissions or host mounts. TSDB uses emptyDir (temporary) with small retention;
WAL/compaction may exceed the retention-size target temporarily.

    kubectl --context rancher-desktop -n hello-ai-lab apply --dry-run=server -f k8s/50-prometheus.yaml
    kubectl --context rancher-desktop -n hello-ai-lab apply -f k8s/50-prometheus.yaml
    kubectl --context rancher-desktop -n hello-ai-lab rollout status deployment/hello-ai-prometheus --timeout=180s
    kubectl --context rancher-desktop -n hello-ai-lab get pods,svc

In another terminal:

    kubectl --context rancher-desktop -n hello-ai-lab port-forward svc/hello-ai-prometheus 9090:9090 --address 127.0.0.1

Open http://127.0.0.1:9090/targets. Expect one or more hello-ai targets UP.
This uses a headless Service and DNS A records, so it scrapes each ready
IPv4 Pod separately rather than alternating through a load-balanced Service.
If targets are missing, verify headless Service EndpointSlices and actual
cluster DNS suffix. If the image cannot pull, check network, storage and
availability of the pinned prom/prometheus:v3.13.7 release; do not switch
runtime engines or reset Rancher Desktop. You can always use direct /metrics.

Run the small benchmark twice with at least 15 seconds between runs to give
Prometheus enough scrape samples. Open http://127.0.0.1:9090/query and enter:

    up{job="hello-ai"}

Request rate per second:

    sum(rate(hello_ai_http_requests_total{job="hello-ai"}[2m]))

Rate by HTTP status category:

    sum by (status_class) (rate(hello_ai_http_requests_total{job="hello-ai"}[2m]))

Estimated server-side p95 in seconds:

    histogram_quantile(0.95, sum by (le) (rate(hello_ai_http_request_duration_seconds_bucket{job="hello-ai"}[2m])))

Approximate 5xx ratio:

    (sum(rate(hello_ai_http_requests_total{job="hello-ai",status_class="5xx"}[2m])) or vector(0)) / sum(rate(hello_ai_http_requests_total{job="hello-ai"}[2m]))

If no 5xx series, numerator defaults to zero; denominator zero gives NaN,
meaning no sample traffic, not a zero error rate or proof of health.
Rate/histogram values require multiple scrape samples and genuine requests.

Open http://127.0.0.1:9090/alerts. Two lab alert rules:
- HelloAIEndpointUnavailable: no healthy API metrics target for 1 minute.
- HelloAIHighServerErrorRate: server error ratio >5% for 1 minute.
They are local evaluation rules only: no Alertmanager, paging, email or cloud
alarms. Do not deliberately disrupt databases simply to generate alerts.
A planned API-only stop would trigger endpoint-unavailable; no need to stop
the lab to prove it if you prefer not to.

## Phase 6 — Deployment rollback drill (local, reversible)

Ensure version 0.7.0 is healthy and image hello-ai:day7 exists locally.
Do not do this exercise on production. Record the current image and history.

    kubectl --context rancher-desktop -n hello-ai-lab rollout history deployment/hello-ai
    kubectl --context rancher-desktop -n hello-ai-lab get deployment hello-ai -o jsonpath='{.spec.template.spec.containers[0].image}'
    docker image inspect hello-ai:day7

Simulate a failed rollout by using a unique nonexistent local image tag
(the Deployment's imagePullPolicy is Never). Ensure it is absent:

    docker image inspect hello-ai:day7-intentionally-missing

Expected: no such image. If it exists, choose a new nonexistent tag.
Now intentionally change the API deployment only:

    kubectl --context rancher-desktop -n hello-ai-lab set image deployment/hello-ai api=hello-ai:day7-intentionally-missing
    kubectl --context rancher-desktop -n hello-ai-lab rollout status deployment/hello-ai --timeout=30s
    kubectl --context rancher-desktop -n hello-ai-lab get pods
    kubectl --context rancher-desktop -n hello-ai-lab get events --sort-by=.lastTimestamp

Expected: rollout timeout/ErrImageNeverPull or another failure for the new
Pod. With default rolling update on a single replica, the old ready Pod often
remains available; verify rather than assume no interruption.

Recover immediately:

    kubectl --context rancher-desktop -n hello-ai-lab rollout undo deployment/hello-ai
    kubectl --context rancher-desktop -n hello-ai-lab rollout status deployment/hello-ai --timeout=180s
    kubectl --context rancher-desktop -n hello-ai-lab get pods
    kubectl --context rancher-desktop -n hello-ai-lab get deployment hello-ai -o jsonpath='{.spec.template.spec.containers[0].image}'

Expected image hello-ai:day7, version 0.7.0. Reopen port-forward when necessary.

    Invoke-RestMethod http://127.0.0.1:8000/api/v1/runtime
    python scripts/observe_day7.py --requests 20 --concurrency 2

If undo fails or selects another revision, explicitly set known-good
hello-ai:day7 and wait for rollout. This is a Pod-template rollback.
It does not undo database schema migrations, PVC contents, external IAM,
or ConfigMap/Secret changes made outside the Deployment. In production,
verify backward-compatible migrations and restore procedures.

Optional: if the original working Day 5 image/revision is still available,
roll back to that revision using --to-revision with the actual recorded
revision, confirm version 0.5.0, then explicitly set hello-ai:day7 again and
verify version 0.7.0. Never type an assumed revision number.
Cloud image digests support an analogous release rollback, but Day 6 EC2
uses instance replacement on user_data changes: it is not a zero-downtime
rolling deployment. Keep cloud rollback conceptual today to avoid extra cost.

## Phase 7 — AWS CloudWatch (optional new, short session)

You already completed and cleaned up Day 6. Do not redeploy until you have
confirmed remaining budget and credits. Your selected preference was Tokyo,
Free plan/credits, maximum ¥100. Day 6 logs previously showed Mumbai;
confirm the actual selected region and use that same region everywhere.
If the budget is spent or eligibility unclear, use existing CloudWatch
console historical metrics if still available and skip the live new session.
Do not create resources solely to view old metrics.

**Illustrative one-hour cost estimate, NOT a verified regional quote:**
EC2 $0.03/hr + IPv4 $0.005/hr + 16 GB gp3 at $0.12/GB-month /730 h +
1 GB ECR image at $0.10/GB-month /730 h + 20 MB logs at $0.80/GB
= about $0.054 before credits (approximately ¥9 at a purely illustrative
¥160/USD). Actual price, FX, minimum billing, taxes, scanning, image storage,
retained logs, data transfer and queries may differ. The amount is not a cap.
Verify exact Tokyo (or chosen region) pricing, AWS credit balance, current
spend and remaining budget, and GitHub Actions allowance before applying or
publishing. CloudWatch Logs ingestion/storage and API/queries can be billed.
No detailed monitoring, custom metrics, paid alarm or persistent dashboards.
Billing alerts may lag. Primary cost protection is immediate cleanup.

Official references:
- https://calculator.aws/
- https://aws.amazon.com/cloudwatch/pricing/
- https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/viewing_metrics_with_cloudwatch.html
- https://docs.docker.com/engine/logging/drivers/awslogs/

If you explicitly choose to run the live exercise, merge the Day 7 changes
into your authorized private GitHub repo. Review git status and the staged
file list; do not commit Terraform state, tfvars, keys or real data.
Run the updated CI pipeline (74 tests + metrics smoke). Refer to Day 6
README for registry/OIDC setup, reviewed plan, manual approval, publication,
digest, compute plan, and SSM port forward. The Day 7 package removes
unsupported allowed-account-ids from configure-aws-credentials@v4; the
explicit STS account check remains. If you fixed OIDC in another way in
your repo, preserve the working least-privilege method.

After registry stack and image publication, use the updated compute root
infra/day6/compute, your real account/region/release digest and these options
in terraform.tfvars (do not commit):

    lab_minutes = 60
    enable_cloudwatch_logs = true

This adds a CloudWatch log group (/hello-ai/day7/hello-ai-day6 by default)
and a log-stream write-only IAM policy for the EC2 role; one-day retention.
Docker's awslogs driver forwards stdout/stderr into the precreated group.
The nonblocking log buffer can drop messages under pressure. If enabled,
the group is owned by the compute stack and deleted at destroy. Default
false keeps ordinary local Docker logs with small rotation. Do not reuse
a log group that belongs to someone else.

    terraform "-chdir=infra/day6/compute" init
    terraform "-chdir=infra/day6/compute" validate
    terraform "-chdir=infra/day6/compute" plan "-out=compute.tfplan"
    terraform "-chdir=infra/day6/compute" show -no-color compute.tfplan

Review the plan. Only after cost and permission approval, apply the
reviewed plan. It should have the same Day 6 resources with only the opt-in
log group and scoped log policy added. No public ingress, no EKS or NAT.

    terraform "-chdir=infra/day6/compute" apply compute.tfplan

Use the Day 6 readiness/SSM setup; ensure $region uses the approved region
(e.g. ap-northeast-1) and correct profile.

    $instanceId = terraform "-chdir=infra/day6/compute" output -raw instance_id
    $logGroup = terraform "-chdir=infra/day6/compute" output -raw cloudwatch_log_group
    aws ssm start-session --target $instanceId --region $region --document-name AWS-StartPortForwardingSession --parameters 'portNumber=8000,localPortNumber=8081'

Keep that terminal open. Separate terminal (same profile and region variables):

    curl.exe -i http://127.0.0.1:8081/api/v1/runtime
    python scripts/observe_day7.py --base-url http://127.0.0.1:8081 --requests 20 --concurrency 2

Expected version 0.7.0. Save one X-Request-ID. Wait briefly for logs to arrive.
Inspect CloudWatch Logs -> Log groups in the actual region; or use a single
bounded CLI retrieval (no continuous tail; verify API usage cost):

    aws logs tail $logGroup --since 5m --region $region --format short

You should see JSON request completion logs. Check the matching request ID.
If logs don't arrive, check the log group, exact region, EC2 IAM role policy,
Docker awslogs driver, cloud-init logs, network and Docker daemon logs via SSM.
Do not add unscoped logs:* permissions or open port 22.

In AWS console EC2 -> Instances -> selected instance -> Monitoring,
inspect CPUUtilization, NetworkIn/Out and status checks. Basic EC2 metrics
are usually five-minute data; short sessions may produce few data points.
Do not enable detailed monitoring. No model or DB workloads on cloud instance.
Optional Logs Insights query on the single log group, only after checking
query data-scanned cost; select a recent 5-minute time range:

    fields @timestamp, request_id, route, status_code, duration_ms
    | filter event = "http_request"
    | sort @timestamp desc
    | limit 20

No need to create CloudWatch alarms to complete the lab: local Prometheus alert
rules demonstrate alert logic. Explain how a production alarm would use
dimensions, threshold, evaluation periods, missing data, SNS/incident handling.

Cleanup immediately, even on failure, using Day 6 reviewed destroy steps.
Compute destroy deletes CloudWatch log group, EC2, root volume and network/IAM
stack; delete the lab ECR images before destroying registry stack. Confirm no
lab resources left and inspect the Billing console after usage is processed.
Do not delete an existing shared OIDC provider. Preserve only sanitized
observations/screenshots if needed for an interview, not private account data.

## Phase 8 — Pause local lab

Ctrl+C both port-forward terminals and remove only optional Prometheus resources:

    kubectl --context rancher-desktop -n hello-ai-lab delete -f k8s/50-prometheus.yaml --ignore-not-found

This deletes the temporary TSDB and metrics Service, not application or DBs.
Optionally scale the known lab deployments to 0 to free RAM, preserving PVCs:

    kubectl --context rancher-desktop -n hello-ai-lab scale deployment hello-ai --replicas=0

Scale postgres, mongo, ollama individually if installed and you want to pause;
don't delete the namespace or PVCs. Restart by scaling to 1 when needed.

## Phase 9 — Final technical interview practice

Prepare one architecture diagram, one demo and honest test evidence. Use
INTERVIEW_DAY7.md for technical Q&A and a mock interview. Explain what you
built yourself and what you learned from provided examples. Do not claim
real CSI driver experience unless verified on a native CSI-backed PV; the
Rancher local-path exercise alone does not qualify.

Final checklist:
- 74 offline tests, live version 0.7.0
- JSON logs/request ID correlation; metrics scrape
- Bounded load/latency sample and interpretation
- Optional Prometheus targets and alert rules
- Failed rollout reproduced and recovered
- CloudWatch verified live OR skipped because budget/permission
- AWS resources cleaned up if provisioned
- Interview answers ready; evidence recorded accurately
