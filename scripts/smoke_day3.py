"""Opt-in live local smoke test. Run after seed_day3.py; no paid services.

Requires the local databases, API, embedding model and generation model.
Writes a fictional query-history event to MongoDB.
"""
import httpx

BASE = "http://127.0.0.1:8000/api/v1/rag"
QUESTIONS = [
    ("How many minutes without a vehicle heartbeat trigger an alert?", "Aurora Fleet Monitoring Policy"),
    ("How many vehicles are in the Canary Pilot?", "Aurora Release Policy"),
    ("When is the initial S1 update due?", "Aurora Support Policy"),
]

with httpx.Client(timeout=300, trust_env=False) as client:
    def request(method, path, **kwargs):
        response = client.request(method, BASE + path, **kwargs)
        response.raise_for_status()
        return response.json()

    print("Readiness:", request("GET", "/readiness"))
    documents = request("GET", "/documents")
    titles = {document["title"] for document in documents}
    assert all(title in titles for _, title in QUESTIONS), "Run seed_day3.py first"
    print("Document storage: PASS", len(documents), "documents visible")

    for question, expected_title in QUESTIONS:
        result = request("POST", "/search", json={
            "question": question, "top_k": 3, "min_score": 0.0,
        })
        sources = result["sources"]
        print("Search:", question, [(s["title"], round(s["score"], 3)) for s in sources])
        assert any(source["title"] == expected_title for source in sources), "Expected document missing from top 3"

    question = QUESTIONS[0][0]
    result = request("POST", "/ask", json={"question": question, "top_k": 3, "min_score": 0.0})
    assert result["model_calls"] == 1 and result["sources"], "RAG did not generate using retrieved context"
    assert result["history_saved"] and result["history_id"], "MongoDB history was not recorded"
    history = request("GET", "/history?limit=10")
    assert any(event["history_id"] == result["history_id"] for event in history)
    print("Generation + history: PASS")
    print("Generated answer (manually verify against sample policy; expected 12 minutes):", result["answer"])
    print("Local infrastructure smoke test complete. Quality still requires review.")
