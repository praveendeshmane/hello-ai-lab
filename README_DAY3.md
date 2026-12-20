# Hello AI — Day 3: PostgreSQL, MongoDB, embeddings and RAG

Personal interview-practice project, not affiliated with Recursive AI.
Uses only local Ollama inference for RAG. All supplied data is fictional.

## 1. Apply the Day 3 update

Ensure the successfully working Day 2 project is committed or backed up.
Extract the Day 3 ZIP into its existing root. This adds database configuration,
sample docs, seed/smoke scripts, three app modules and tests, and updates
app/main.py and requirements.txt. Merge any personal changes to those files
instead of overwriting them. Day 1 and Day 2 tests and code are preserved.

From your VS Code PowerShell terminal:

```powershell
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install -r requirements.txt
& $py -m pip check
$env:LANGSMITH_TRACING = "false"
$env:LANGCHAIN_TRACING_V2 = "false"
$env:ENABLE_OPENAI = "false"
& $py -m unittest discover -s tests -v
```

Expected 33 tests (16 regression + 17 new). These offline tests use actual
LangChain components and mock the database and model calls. The local
integration requires Docker Desktop and Ollama on your own machine.

## 2. Prepare the models

```powershell
ollama --version
ollama pull nomic-embed-text:v1.5
ollama list
$body = @{model="nomic-embed-text:v1.5";input="search_query: fleet monitoring"} | ConvertTo-Json
$result = Invoke-RestMethod -Uri "http://127.0.0.1:11434/api/embed" -Method Post -ContentType "application/json" -Body $body
$result.embeddings[0].Count
```

Expected dimensions: 768. The schema is intentionally fixed to that dimension
and model. Switching embedding models requires re-embedding the dataset.

## 3. Start isolated databases

Docker Desktop must run in Linux container mode. Install it for personal use if
needed: https://docs.docker.com/desktop/setup/install/windows-install/

```powershell
docker --version
docker compose version
docker info --format '{{.ServerVersion}}'
docker compose -f compose.day3.yaml up -d --wait
docker compose -f compose.day3.yaml ps
```

If --wait is unsupported, use up -d, then check ps until both are healthy.

Postgres+pgvector listens on 127.0.0.1:5433, MongoDB on 127.0.0.1:27018.
They use an isolated Docker project named hello-ai-lab and named volumes.
The non-secret example password is only suitable for this local lab; do not
publish these ports or reuse it for real data. Do not use production resources.
If either host port is occupied, change it in Compose and also set the
corresponding POSTGRES_DSN or MONGO_URI in the API launch terminal.
The initialization SQL is run automatically in a new Postgres volume.

Verify the extension:
```powershell
docker compose -f compose.day3.yaml exec -T postgres psql -U hello_ai -d hello_ai -c "SELECT extname, extversion FROM pg_extension WHERE extname='vector';"
```

## 4. Start the combined API

Stop any earlier Day 2 Uvicorn process with Ctrl+C first. In that terminal:
```powershell
$py = ".\.venv\Scripts\python.exe"
$env:ENABLE_OPENAI = "false"
$env:LANGSMITH_TRACING = "false"
$env:LANGCHAIN_TRACING_V2 = "false"
$env:OLLAMA_MODEL = "llama3.2:1b"
$env:OLLAMA_BASE_URL = "http://127.0.0.1:11434"
$env:POSTGRES_DSN = "postgresql://hello_ai:hello_ai_local_only@127.0.0.1:5433/hello_ai"
$env:MONGO_URI = "mongodb://hello_ai:hello_ai_local_only@127.0.0.1:27018/?authSource=admin"
& $py -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Open http://127.0.0.1:8000/docs. In a second VS Code PowerShell terminal:

```powershell
Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/v1/rag/readiness"
```

Expected ready, postgres=True, mongo=True. This checks the databases and
schema, not Ollama inference readiness.

Before seeding, optionally ask any question using the RAG API. A new empty
document database must produce no_context, model_calls=0 and no sources,
while still recording a fictional history event.

## 5. Seed the knowledge base

In the second terminal:
```powershell
$py = ".\.venv\Scripts\python.exe"
& $py scripts/seed_day3.py
Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/v1/rag/documents"
```

Expected: three document records if starting from an empty lab. Run the seed
again and ensure those titles are not duplicated. The upsert intentionally
recalculates embeddings and replaces chunks in a single database transaction.

Inspect stored rows:
```powershell
docker compose -f compose.day3.yaml exec -T postgres psql -U hello_ai -d hello_ai -c "SELECT d.title, count(c.id) AS chunks FROM documents d LEFT JOIN document_chunks c ON d.id=c.document_id GROUP BY d.title ORDER BY d.title;"
docker compose -f compose.day3.yaml exec -T postgres psql -U hello_ai -d hello_ai -c "SELECT vector_dims(embedding) AS dimensions FROM document_chunks LIMIT 1;"
```
Expected: 768 dimensions.

## 6. Retrieve and generate

In Swagger or PowerShell, use POST /api/v1/rag/search first and then /ask.

```powershell
$body = @{
    question = "How many minutes without a vehicle heartbeat trigger an alert?"
    top_k = 3
    min_score = 0.35
} | ConvertTo-Json

$search = Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/v1/rag/search" -Method Post -ContentType "application/json" -Body $body
$search.sources | Select-Object title,chunk_index,score,content

$answer = Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/v1/rag/ask" -Method Post -ContentType "application/json" -Body $body
$answer | ConvertTo-Json -Depth 8
```

The fictional expected fact: 12 minutes. Actual generated wording may vary.
Check that the answer is supported by the returned source excerpts rather
than trusting generated citations or inventing scores. A cosine similarity
score is not a probability of correctness. The default threshold 0.35 is a lab
starting point only; tune it with an evaluation dataset on Day 4. If the query
has no relevant results, the model should abstain; the code deterministically
skips generation when no sources pass the threshold.

Inspect MongoDB history via GET /api/v1/rag/history?limit=5:
```powershell
Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/v1/rag/history?limit=5" | ConvertTo-Json -Depth 8

docker compose -f compose.day3.yaml exec -T mongo mongosh --quiet -u hello_ai -p hello_ai_local_only --authenticationDatabase admin hello_ai --eval 'db.query_history.find({}, {_id:0, question:1, status:1}).limit(5).toArray()'
```

Run the opt-in live smoke test:
```powershell
& $py scripts/smoke_day3.py
```
It checks DB readiness, documents, top-3 retrieval, generation and history.
It does not assert that the LLM answer is factually correct; inspect that
answer manually. No OpenAI API or AWS service is used.

## 7. Failure handling and cleanup

The API's /health is liveness only. /rag/readiness checks both databases.
Mongo history failure is non-fatal: ask can succeed with history_saved=false.
Postgres or embedding/model failures return generic HTTP 503.
A blank question or invalid top_k gives HTTP 422.

Optional: stop only this lab's Mongo container, ask one question, confirm the
answer is returned with history_saved=false, then start Mongo again:
```powershell
docker compose -f compose.day3.yaml stop mongo
# Test /ask
docker compose -f compose.day3.yaml start mongo
```

When finished: Ctrl+C the API process. Stop the containers without deleting data:
```powershell
docker compose -f compose.day3.yaml stop
```

Do not run down -v unless intentionally deleting this lab's saved data.

```powershell
git status
git add app/main.py app/rag.py app/rag_store.py app/rag_api.py tests/test_rag.py requirements.txt compose.day3.yaml db sample_docs scripts README_DAY3.md
git diff --cached --stat
git commit -m "Day 3: Implement local semantic retrieval and RAG"
```

## Limitations to explain in an interview

- This is a local, unauthenticated educational service with synthetic data.
- Only text ingestion is covered, not arbitrary file uploads.
- PostgreSQL uses exact cosine search rather than an ANN index for the tiny
  corpus. HNSW and IVFFlat are scale/latency/recall trade-offs to evaluate later.
- PostgreSQL and MongoDB have separate transaction boundaries. MongoDB is
  best-effort history, not a guaranteed durable audit trail.
- A document title is the upsert identity; historical chunk IDs may refer to
  prior content versions after reingestion. Real systems need versioning.
- RAG provides supporting context but does not prevent all hallucinations or
  prompt injection. Evaluate accuracy, retrieval recall, and source attribution.
- Store no proprietary documents or personal information in the lab.
