"""Offline tests of the real Day 3 chunking, prompt and API logic.

Storage and model responses are simulated. No external connections or API fees.
"""
import json
import unittest
from datetime import datetime, timezone
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda

from app.main import app
from app import rag, rag_store

VECTOR = [1.0] + [0.0] * 767
HIT = {
    "document_id": 1, "chunk_id": 3, "title": "Fictional telemetry policy",
    "chunk_index": 0, "content": "A missing heartbeat alert is raised after 12 minutes.",
    "score": 0.91,
}
LOW_HIT = {**HIT, "chunk_id": 4, "score": 0.12}


def local_embedder():
    embedder = Mock()
    embedder.embed_query.return_value = VECTOR
    embedder.embed_documents.side_effect = lambda chunks: [VECTOR for _ in chunks]
    return embedder


def fake_model():
    prompts = []

    def invoke(prompt_value, *, num_predict=None):
        prompts.append(prompt_value.to_messages())
        return AIMessage(content="12 minutes [1].", usage_metadata={
            "input_tokens": 40, "output_tokens": 6, "total_tokens": 46,
        })

    return RunnableLambda(invoke), prompts


class TestRAG(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        rag.cached_query_embedding.cache_clear()
        self.addCleanup(rag.cached_query_embedding.cache_clear)

    def tearDown(self):
        self.client.close()

    def test_vector_parameter(self):
        self.assertEqual(json.loads(rag_store.vector_parameter(VECTOR)), VECTOR)

    def test_wrong_dimension_rejected(self):
        with self.assertRaises(ValueError):
            rag_store.vector_parameter([1, 2, 3])

    def test_nan_and_zero_vectors_rejected(self):
        for vector in ([float("nan")] + VECTOR[1:], [0.0] * 768):
            with self.assertRaises(ValueError):
                rag_store.vector_parameter(vector)

    def test_splitter(self):
        content = "Fictional telemetry service reports status. " * 70
        chunks = rag.split_text(content)
        self.assertGreater(len(chunks), 1)
        self.assertTrue(all(0 < len(chunk) <= rag.CHUNK_SIZE for chunk in chunks))

    def test_embedder_config_without_inference(self):
        embedder = rag.build_embedder()
        self.assertEqual(embedder.model, "nomic-embed-text:v1.5")

    def test_ingest(self):
        embedder = local_embedder()
        with patch("app.rag.build_embedder", return_value=embedder), patch(
            "app.rag_store.upsert_document", return_value={"document_id": 1, "title": "Policy", "chunk_count": 1}
        ) as store:
            response = self.client.post("/api/v1/rag/documents", json={"title": "Policy", "content": "A short fictional policy."})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["chunk_count"], 1)
        embedder.embed_documents.assert_called_once_with(["search_document: A short fictional policy."])
        store.assert_called_once_with("Policy", "A short fictional policy.", ["A short fictional policy."], [VECTOR])

    def test_invalid_document_rejected(self):
        response = self.client.post("/api/v1/rag/documents", json={"title": "Policy", "content": "  "})
        self.assertEqual(response.status_code, 422)

    def test_document_listing(self):
        with patch("app.rag_store.list_documents", return_value=[{"document_id": 1, "title": "Policy", "chunk_count": 2}]):
            response = self.client.get("/api/v1/rag/documents")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()[0]["chunk_count"], 2)

    def test_search_filters_by_score_and_prefix(self):
        embedder = local_embedder()
        with patch("app.rag.build_embedder", return_value=embedder), patch(
            "app.rag_store.search_chunks", return_value=[HIT, LOW_HIT]
        ) as search:
            response = self.client.post("/api/v1/rag/search", json={"question": "Heartbeat threshold?", "top_k": 2, "min_score": 0.5})
        self.assertEqual(response.status_code, 200)
        self.assertEqual([s["chunk_id"] for s in response.json()["sources"]], [3])
        embedder.embed_query.assert_called_once_with("search_query: Heartbeat threshold?")
        search.assert_called_once_with(VECTOR, 2)

    def test_search_validates_top_k(self):
        response = self.client.post("/api/v1/rag/search", json={"question": "Heartbeat?", "top_k": 99})
        self.assertEqual(response.status_code, 422)

    def test_grounded_prompt_and_history(self):
        model, prompts = fake_model()
        with patch("app.rag.build_embedder", return_value=local_embedder()), patch(
            "app.rag_store.search_chunks", return_value=[HIT]
        ), patch("app.rag.build_model", return_value=(model, "fake-llama")) as builder, patch(
            "app.rag_store.save_history"
        ) as history:
            response = self.client.post("/api/v1/rag/ask", json={"question": "How long until the heartbeat alert?"})
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["answer"], "12 minutes [1].")
        self.assertEqual(data["model_calls"], 1)
        self.assertEqual(data["input_tokens"], 40)
        self.assertEqual(data["sources"][0]["chunk_id"], 3)
        self.assertTrue(data["history_saved"])
        builder.assert_called_once_with("ollama")
        self.assertIn(HIT["content"], prompts[0][-1].content)
        self.assertIn("How long until the heartbeat alert?", prompts[0][-1].content)
        event = history.call_args.args[0]
        self.assertEqual(event["history_id"], data["history_id"])
        self.assertEqual(event["sources"][0]["chunk_id"], 3)
        self.assertNotIn("content", event["sources"][0])

    def test_no_context_skips_generation(self):
        with patch("app.rag.build_embedder", return_value=local_embedder()), patch(
            "app.rag_store.search_chunks", return_value=[]
        ), patch("app.rag.build_model") as builder, patch("app.rag_store.save_history") as history:
            response = self.client.post("/api/v1/rag/ask", json={"question": "Unanswerable question"})
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["status"], "no_context")
        self.assertEqual(data["answer"], rag.NO_CONTEXT)
        self.assertEqual(data["model_calls"], 0)
        self.assertEqual(data["sources"], [])
        builder.assert_not_called()
        history.assert_called_once()

    def test_mongo_failure_does_not_break_answer(self):
        model, _ = fake_model()
        with patch("app.rag.build_embedder", return_value=local_embedder()), patch(
            "app.rag_store.search_chunks", return_value=[HIT]
        ), patch("app.rag.build_model", return_value=(model, "fake-llama")), patch(
            "app.rag_store.save_history", side_effect=ConnectionError("private details")
        ):
            response = self.client.post("/api/v1/rag/ask", json={"question": "Heartbeat?"})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["history_saved"])
        self.assertIsNone(response.json()["history_id"])
        self.assertNotIn("private details", response.text)

    def test_postgres_failure_returns_503(self):
        with patch("app.rag.build_embedder", return_value=local_embedder()), patch(
            "app.rag_store.search_chunks", side_effect=ConnectionError("private connection string")
        ):
            response = self.client.post("/api/v1/rag/ask", json={"question": "Heartbeat?"})
        self.assertEqual(response.status_code, 503)
        self.assertNotIn("private connection string", response.text)

    def test_readiness(self):
        for state, expected in [({"postgres": True, "mongo": True}, 200),
                                ({"postgres": True, "mongo": False}, 503)]:
            with patch("app.rag_store.database_status", return_value=state):
                response = self.client.get("/api/v1/rag/readiness")
            self.assertEqual(response.status_code, expected)
            self.assertEqual(response.json()["mongo"], state["mongo"])

    def test_history(self):
        event = {
            "history_id": "test", "created_at": datetime.now(timezone.utc), "question": "Heartbeat?",
            "answer": "12 minutes", "status": "generated", "model": "fake-llama",
            "sources": [{"document_id": 1, "chunk_id": 3, "title": "Policy", "score": 0.9}],
        }
        with patch("app.rag_store.list_history", return_value=[event]) as history:
            response = self.client.get("/api/v1/rag/history?limit=3")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()[0]["answer"], "12 minutes")
        history.assert_called_once_with(3)

    def test_store_uses_parameterized_sql(self):
        connection = Mock()
        connection.__enter__ = Mock(return_value=connection)
        connection.__exit__ = Mock(return_value=False)
        connection.execute.return_value.fetchone.return_value = {"id": 25}
        cursor = Mock()
        cursor.__enter__ = Mock(return_value=cursor)
        cursor.__exit__ = Mock(return_value=False)
        connection.cursor.return_value = cursor
        with patch("app.rag_store.pg_connect", return_value=connection):
            output = rag_store.upsert_document("Fiction's policy", "text", ["text"], [VECTOR])
        self.assertEqual(output["document_id"], 25)
        sql, params = connection.execute.call_args_list[0].args
        self.assertIn("ON CONFLICT (title)", sql)
        self.assertNotIn("Fiction's policy", sql)
        self.assertEqual(params[0], "Fiction's policy")
        sql, params = cursor.executemany.call_args.args
        self.assertIn("%s::vector", sql)
        self.assertEqual(json.loads(params[0][3]), VECTOR)


if __name__ == "__main__":
    unittest.main()
