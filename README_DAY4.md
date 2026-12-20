# Hello AI — Day 4: LangChain Agents, LlamaIndex and quantitative evaluation

Personal interview-practice project, not affiliated with Recursive AI.
Everything in the Day 4 lab uses local Ollama, not the OpenAI API.
Use only the fictional Day 3 documents. The API is not production-safe or
authenticated; bind it to the loopback address.

## 1. Apply the update and start local services

Commit/back up your Day 3 project. Extract the Day 4 update into its root.
Merge customized versions of app/main.py, app/rag.py, app/rag_store.py,
requirements.txt, and .gitignore instead of overwriting personal changes.
The Day 3 data schema and Docker volumes are unchanged. No migration or
re-seeding is required if Day 3 was completed and data remains available.

With Rancher Desktop running in Docker-compatible mode:

```powershell
docker version
docker compose -f compose.day3.yaml up -d --wait
docker compose -f compose.day3.yaml ps
ollama pull qwen3:1.7b
ollama list
```

The new agent model is separate from the Day 3 RAG model. It is small to
limit hardware and disk requirements; actual tool calling is model-dependent.
Do not upgrade model size until you have tested this one.

From the existing VS Code project PowerShell terminal:

```powershell
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install -r requirements.txt
& $py -m pip check
$env:ENABLE_OPENAI = "false"
$env:LANGSMITH_TRACING = "false"
$env:LANGCHAIN_TRACING_V2 = "false"
& $py -m unittest discover -s tests -v
```

Expected: 47 tests (33 earlier + 14 Day 4). Actual LangChain agent graph
and in-memory LlamaIndex retrieval are tested with simulated model and DB
responses; no live containers or inference were run in the authoring environment.

Stop the previous API process if needed. In its launch terminal:

```powershell
$env:ENABLE_OPENAI = "false"
$env:OLLAMA_MODEL = "llama3.2:1b"
$env:OLLAMA_AGENT_MODEL = "qwen3:1.7b"
$env:OLLAMA_BASE_URL = "http://127.0.0.1:11434"
& $py -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Preserve any previously customized POSTGRES_DSN/MONGO_URI. Use
http://127.0.0.1:8000/docs and confirm GET /api/v1/rag/readiness and
GET /api/v1/rag/documents. If the lab database is empty, run the Day 3
seed script again in a second terminal. Only the example local lab data
should be present for reproducible benchmark results.

## 2. LangChain agent

Test POST /api/v1/lab/agent in Swagger:
```json
{"question":"Use the search_knowledge tool to find the heartbeat alert threshold in the fictional company policy."}
```
Expected fact: 12 minutes. Verify the returned tools and sources, not just
the text. Try a catalog query:
```json
{"question":"Use the list_policies tool to list the available policy titles."}
```

The agent is built with langchain.agents.create_agent, which uses a LangGraph
execution graph. It can call exactly two allowlisted read-only tools:
search_knowledge and list_policies. There is no shell, arbitrary SQL,
deployment, email, data mutation, or web browsing tool.

Model calls <= 4 and tool calls <= 4 per invocation via limit middleware;
a graph recursion limit provides another stop condition. Budget errors
produce a generic HTTP 503. Provider calls have a 120-second timeout each;
this is not a strict overall elapsed-time deadline. A response labelled
no_tool_called is not a passed tool-calling trial. If the model does not
invoke a tool, explicitly request it again and inspect actual logs.
The model may still give inaccurate answers despite tool evidence. Sources
are search refs, not a guarantee of correct citation or grounding.

## 3. Compare LlamaIndex with pgvector

Same request in both POST /api/v1/rag/search and
POST /api/v1/lab/retrieval/llamaindex:

```json
{"question":"How many minutes without heartbeat trigger an alert?","top_k":3,"min_score":0.35}
```

The LlamaIndex endpoint reads a snapshot of at most 500 existing PostgreSQL
chunks and their vectors, builds an in-memory VectorStoreIndex with TextNodes,
then retrieves using the same local Nomic query embeddings. It does not
re-embed stored chunks or use a cloud default. It does not create a second
durable database. Compare source titles, chunk IDs and ranking; tied or
near-equal scores can differ because of numeric precision/tie handling.
The experiment includes per-request snapshot and index-build overhead, so
it is a comparison of these specific implementations, not a universal
LangChain-versus-LlamaIndex performance result.

## 4. Run paired A/B benchmarks

In a second project PowerShell terminal:
```powershell
$py = ".\.venv\Scripts\python.exe"
& $py scripts/benchmark_day4.py --experiment grounding --limit 3 --label llama32
```

Quick run uses three cases; then run the complete 8-question dataset:
```powershell
& $py scripts/benchmark_day4.py --experiment grounding --label llama32
& $py scripts/benchmark_day4.py --experiment prompt --label llama32
& $py scripts/benchmark_day4.py --experiment depth --label llama32
& $py scripts/benchmark_day4.py --experiment retriever --label llama32
```

Experiments:
- grounding: baseline LLM versus RAG top_k=3. Whole pipeline comparison
  (prompt + retrieval changes), not isolated prompt or model A/B.
- prompt: same RAG retriever/top_k/model, standard versus evidence-only
  answer prompt. Changes only the generation prompt.
- depth: same RAG prompt/model with top_k=1 versus top_k=3.
- retriever: PostgreSQL exact vector search versus a LlamaIndex in-memory
  snapshot; six answerable cases, retrieval only, no generation.

The runner warms each variant once, excludes warm-up samples, alternates
order per query/repetition and records actual HTTP latency, HTTP status,
model token counts if reported, expected-document hit, and a simple
regex-based answer/abstention proxy. The p95 uses nearest rank for a tiny
sample; this is a lab comparison, not statistically powered A/B testing.
Case errors are kept in the report and return a nonzero exit code.
Use --repeats 2 or 3 for more observations if your machine permits.
Do not modify the knowledge base or switch models during a paired run.

CSV and JSON reports go into benchmarks/results/ (gitignored). Inspect
individual English answers against the ground truth and retrieved sources;
a keyword match can pass a contradictory answer. The score is not a
human-verified accuracy or a faithfulness metric. Token counts may be null.
The retrieval-only experiment has no answer accuracy or generation tokens.
RAG requests create local fictional MongoDB history. Local model API fee is
zero, but hardware, electricity and compute cost are not measured.

Optional model experiment: stop the API, set OLLAMA_MODEL=qwen3:1.7b,
restart with the same documents and config, then repeat --experiment prompt
or grounding with --label qwen3. Compare the reports carefully (same cases,
machine and workload). This changes the regular RAG model; agent model
remains independently configured. Restore OLLAMA_MODEL=llama3.2:1b afterward.
No OpenAI benchmark is required.

## 5. Optional small Locust load test

Use a separate local environment to avoid changing API dependencies.
Only test your own loopback API, not workplace or internet systems.

```powershell
py -3.12 -m venv .venv-load
$loadpy = ".\.venv-load\Scripts\python.exe"
& $loadpy -m pip install -r requirements-load.txt
New-Item -ItemType Directory -Force benchmarks/results
& $loadpy -m locust -f locustfile.py --headless -u 2 -r 1 -t 30s --host http://127.0.0.1:8000 --csv benchmarks/results/api_load ApiUser
```

ApiUser uses health and document-list requests only. Inspect request rates,
failures and average/percentile latency.
Optional local embedding load test (one user initially):
```powershell
& $loadpy -m locust -f locustfile.py --headless -u 1 -r 1 -t 30s --stop-timeout 30 --host http://127.0.0.1:8000 --csv benchmarks/results/search_load SemanticSearchUser
```
Stop if the laptop becomes unresponsive. Small models on CPU and Rancher
Desktop can compete for 16-GB machine resources. Do not benchmark generation
concurrency until you have assessed resource usage. Locust throughput is
requests/second for the tested workload, not GPU tokens/second.

## 6. Performance optimization decision

Compare your measured reports, not hypothetical numbers:
- If k=1 retains source hits and answer quality, choose a smaller context.
- If many relevant documents are missed, try k=3 with threshold tuning.
- If the evidence-only prompt helps abstention, validate it on more cases.
- Separate database, embedding, generation, and total latency. Optimize the
  observed bottleneck: reuse persistent connections and indexes; measure
  caching hit rates/invalidation; investigate model size and batching.
- For large pgvector data, benchmark HNSW/IVFFlat against exact search to
  quantify recall/latency; never assume an index is automatically faster.
- Production needs authentication, quotas, deadlines, prompt-injection
  controls, tenant isolation, versioned evals and observability. This lab
  does not implement those deployment controls.

## 7. Commit the code

```powershell
git status
git add app tests scripts benchmarks/cases.json requirements.txt requirements-load.txt locustfile.py README_DAY4.md .gitignore
git diff --cached --stat
git commit -m "Day 4: Add bounded agents, LlamaIndex and local evaluation"
```

Complete live tool-calling, retrieval comparisons, benchmark CSV/JSON and
at least a small local load test before claiming hands-on completion.
Keep reports locally and never paste secrets or real customer data.
