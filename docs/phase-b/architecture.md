# Phase B architecture and failure behavior

The local server listens on loopback port 8010. Direct mode uses your named AWS profile. Lambda mode uses that profile to invoke a private AWS function through the regional Lambda API. The function uses its own IAM role. The selected region covers Bedrock, Lambda, DynamoDB and CloudWatch. A profile change requires restarting the local server. No silent failover across providers or regions.

```mermaid
sequenceDiagram
    participant UI as Swagger
    participant API as FastAPI
    participant L as Lambda
    participant D as DynamoDB
    participant B as Bedrock
    UI->>API: POST ask on 8010
    API->>L: Signed Invoke over HTTPS 443
    L->>D: Read versioned index
    L->>B: Titan InvokeModel
    B-->>L: 512 values and token count
    L->>L: Rank evidence with cosine similarity
    L->>B: Converse with numbered excerpts
    B-->>L: Text and usage
    L->>L: Check citation bounds and estimate cost
    L->>D: Store metadata and expiry
    L-->>API: Sources, answer and history ID
    API-->>UI: JSON result
```

The seed operation embeds three synthetic Aurora documents once per index. Search only needs the embedding model. Chat skips the index. Ask calls both models. The local offline mode hashes words and returns fixtures, with no billed inference. A passing fixture cannot predict live model quality. Scores rank excerpts and citation checks catch missing or out-of-range source numbers. Human review is still needed for factual support.

## Failure handling

Each Bedrock runtime operation allows three total attempts for ThrottlingException, ServiceUnavailableException and InternalServerException. Full jitter waits up to 0.5 seconds and then up to 1 second. SDK retries are disabled. A timeout, invalid request, missing entitlement or account verification failure stops immediately. Retry costs may exceed returned usage. model_calls represents logical generation calls.

The CLI and API report a safe error code, region, AWS request ID when supplied, HTTP status and a troubleshooting hint for AWS exceptions. Raw messages, keys and prompts are excluded from these diagnostics. The function logs selected fields in CloudWatch. Infrastructure errors that occur before the handler may appear only in Lambda logs.

If AWS indicates pending account verification, use [AWS Customer Service](https://support.aws.amazon.com/#/contacts/aws-account-verification) with the request ID and UTC timestamp. A positive quota is insufficient evidence of invocation access. Leave the plan unchanged and defer provisioning until the live probe succeeds.

## CI boundaries

The Phase B checks workflow runs on branch pushes and matching pull requests with read-only repository permissions. It tests three configurations, runs an offline evaluation and validates Terraform. No cloud credentials or live calls are required. After pushing, open Actions → Phase B checks, select the new commit and check all three jobs. A local test pass does not establish GitHub runner success.
