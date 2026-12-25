# Local quick start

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

These settings apply to this window and programs started from it. Changing them in a different window cannot update an already-running server. To reuse them, save just the block in a private file outside Git, for example `$HOME\hello-ai-local.ps1`. Load your own file with `. "$HOME\hello-ai-local.ps1"` in a new shell if local policy permits. You can always paste the block again instead. The extended launcher reads .env first and preserves existing process values.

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
Set-Location "$HOME\hello_ai"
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

