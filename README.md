## Phase A on AWS

Start with [local setup](docs/phase-a/local.md), then [AWS provisioning](docs/phase-a/aws.md) and the [deployment and recovery guide](docs/phase-a/operations.md). See the [network diagrams](docs/phase-a/Phase_A_Architecture.md) for the base topology.

Install both requirements files from the repository root. Launch locally with `python scripts/local.py`. For the integrated AWS deployment use `python deploy/phase-a/scripts/deploy.py deploy` after provisioning. Use this guide for monitoring, TLS, access keys and cleanup. Older commands below describe the original deployment.

# Hello AI – Day 1
Personal interview practice project; not affiliated with Recursive AI.
Python 3.12, FastAPI, Pydantic, HTTP and automated tests.

## Windows PowerShell
Extract this starter archive into a new project folder (or create the files manually).
Open a PowerShell terminal in that folder.

```powershell
py -3.12 --version
git --version
py -3.12 -m venv .venv
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install -r requirements.txt
& $py -m unittest discover -s tests -v
& $py -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```
If the Python launcher is unavailable and `python --version` reports 3.12, replace the `py -3.12` commands with `python`.

In a second terminal:
```powershell
Invoke-RestMethod -Uri "http://127.0.0.1:8000/"
Invoke-RestMethod -Uri "http://127.0.0.1:8000/health"
Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/v1/greet" -Method Post -ContentType "application/json" -Body '{"name":"Praveen"}'
```
Open http://127.0.0.1:8000/docs in your browser.

Expected: 5 automated tests pass, and each API returns HTTP 200 for the valid requests.
Stop Uvicorn with Ctrl+C.

## Git
```powershell
git init
git status
git add .
git commit -m "Day 1: Hello AI FastAPI service and tests"
```
If Git requests an identity, configure a local user name and email before committing.
Do not commit API keys, credentials, company documents, or personal data.

## Scope
Day 1 is a local non-LLM API. Model integration, storage, containers and deployment follow on later days.
