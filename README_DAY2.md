# Hello AI – Day 2: Model integration and prompt engineering

Personal interview-practice project, not affiliated with Recursive AI.
This update preserves the Day 1 endpoints. It adds `app/ai.py`, `app/llm.py`,
`tests/test_ai.py`, and replaces `app/main.py` and `requirements.txt`.
If you customized main.py or requirements.txt, merge the changes instead
of overwriting your work.

## 1. Install and test Ollama (Windows)

Install from https://ollama.com/download/windows, then reopen PowerShell.

```powershell
ollama --version
ollama pull llama3.2:1b
ollama list
ollama run llama3.2:1b
```

Ask a simple question, then exit the model prompt with `/bye`.

```powershell
Invoke-RestMethod -Uri "http://localhost:11434/api/tags"
```

## 2. Add the update to the Day 1 directory

Ensure your Day 1 work is committed or backed up. Extract this ZIP into the
existing project root (where requirements.txt already exists). Preserve
your .venv, .git, app/__init__.py, tests/test_api.py and README.md.

In the VS Code PowerShell terminal:

```powershell
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install -r requirements.txt
& $py -m pip check
$env:LANGSMITH_TRACING = "false"
$env:LANGCHAIN_TRACING_V2 = "false"
$env:ENABLE_OPENAI = "false"
& $py -m unittest discover -s tests -v
```

Expected: 16 tests pass (5 Day 1 and 11 Day 2). Tests verify real prompt
rendering/composition using fake model responses, validate provider adapter
configuration, and make no paid inference calls.

## 3. Start the backend

```powershell
$env:OLLAMA_MODEL = "llama3.2:1b"
$env:OLLAMA_BASE_URL = "http://127.0.0.1:11434"
& $py -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Open http://127.0.0.1:8000/docs or execute from a second terminal:

```powershell
$body = @{
    question = "Explain Docker in two sentences."
    provider = "ollama"
    mode = "zero_shot"
} | ConvertTo-Json

Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/v1/ai/chat" -Method Post -ContentType "application/json" -Body $body
```

For few-shot classification change the body to:
```powershell
$body = @{
    question = "A vendor may miss the deadline."
    provider = "ollama"
    mode = "few_shot"
} | ConvertTo-Json
Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/v1/ai/chat" -Method Post -ContentType "application/json" -Body $body
```

For a two-call prompt chain:
```powershell
$body = @{
    question = "Fictional incident: a service is unavailable. The team has started investigating. The cause and recovery time are unknown."
    provider = "ollama"
    mode = "chain"
} | ConvertTo-Json
Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/v1/ai/chat" -Method Post -ContentType "application/json" -Body $body
```

The answer is generated and may vary. The small model may misclassify or
invent details; validate results rather than treating its output as fact.
The chain returns the first summary in intermediate and the second output
in answer. model_calls is 2 for a successful chain, 1 for other modes.
Latency measures wall-clock time for the whole operation. Token fields
can be null if usage is not reported by the model adapter.

## 4. Optional OpenAI smoke test (may cost money)

Skip if you do not want to enable API billing. A ChatGPT subscription does
not automatically cover regular API usage. Review your API project's
available credits and current pricing first:
https://developers.openai.com/api/docs/quickstart
https://developers.openai.com/api/docs/models/gpt-6-luna

Only if you approve sending a fictional prompt to OpenAI, create a project
API key. Never share it or commit it. Stop Uvicorn with Ctrl+C. In the
terminal that will launch Uvicorn again:

```powershell
$key = Read-Host "Enter OpenAI API key" -AsSecureString
$env:OPENAI_API_KEY = [System.Net.NetworkCredential]::new("", $key).Password
Remove-Variable key
$env:OPENAI_MODEL = "gpt-6-luna"
$env:ENABLE_OPENAI = "true"
& $py -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

From a second terminal make ONE short zero-shot request with provider openai:

```powershell
$body = @{
    question = "Say hello in one short sentence."
    provider = "openai"
    mode = "zero_shot"
} | ConvertTo-Json
Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/v1/ai/chat" -Method Post -ContentType "application/json" -Body $body
```

The configured model must be available to your project. No live OpenAI
call was made during starter testing. Do not use company or personal data.
When done, stop Uvicorn and disable the cloud provider:

```powershell
$env:ENABLE_OPENAI = "false"
Remove-Item Env:OPENAI_API_KEY -ErrorAction SilentlyContinue
```

## 5. Troubleshooting

- 422: unsupported provider/mode or blank question.
- 403: OpenAI is disabled or no key is configured.
- 503: selected model or adapter unavailable. Check Ollama tray application,
  `ollama list`, endpoint and model tag. For OpenAI, verify your project
  access, credit balance, and model availability without sharing credentials.
- A 1B model can be slow on CPU; first inference includes model loading.
  A two-step chain makes two sequential requests and may take longer.
- /health is a Day 1 liveness endpoint; it does not probe the LLM or make
  a model call. Distinguish liveness from provider readiness.

This is an unauthenticated local educational API. Keep it bound to
127.0.0.1. Authentication, concurrency/rate limits, secret management,
readiness, deployment and observability are later modules.

## 6. Commit the completed local lab

```powershell
git status
git add app/main.py app/ai.py app/llm.py tests/test_ai.py requirements.txt README_DAY2.md
git diff --cached --stat
git commit -m "Day 2: Integrate LLM providers and prompt pipelines"
```

Optional OpenAI integration can remain offline-tested if you prefer a strictly
free lab. Report whether Ollama zero-shot, few-shot, and chain worked.
