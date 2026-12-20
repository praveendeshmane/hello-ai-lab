"""Day 4 tests run real agent graph and in-memory retrieval with simulated models/DBs."""
import json
import unittest
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient
from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
from langchain_core.messages import AIMessage

from app import agent_lab, index_retrieval, rag, lab_api
from app.main import app
from scripts import benchmark_day4 as bench


class FakeToolChat(FakeMessagesListChatModel):
    def bind_tools(self, tools, **kwargs):
        return self


def tool_msg(name, args, call_id="tool-1"):
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": call_id, "type": "tool_call"}])


HIT = rag.Source(document_id=1, chunk_id=10, title="Aurora Fleet Monitoring Policy",
                 chunk_index=0, content="Alert after 12 minutes.", score=0.91)
VECTOR = [1.0] + [0.0] * 767
OTHER = [0.0, 1.0] + [0.0] * 766
ROWS = [
    {"document_id": 1, "chunk_id": 10, "title": HIT.title, "chunk_index": 0,
     "content": HIT.content, "embedding": json.dumps(VECTOR)},
    {"document_id": 2, "chunk_id": 20, "title": "Aurora Release Policy", "chunk_index": 0,
     "content": "7 vehicles", "embedding": json.dumps(OTHER)},
]


class TestDay4(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def tearDown(self):
        self.client.close()

    def run_fake(self, responses):
        return patch("app.agent_lab.build_agent_model", return_value=(FakeToolChat(responses=responses), "fake-tool-model"))

    def test_agent_search_real_graph(self):
        with self.run_fake([tool_msg("search_knowledge", {"query": "heartbeat"}),
                            AIMessage(content="12 minutes.")]), patch(
            "app.rag.retrieve", return_value=rag.SearchResult(sources=[HIT], retrieval_latency_ms=1)
        ) as search:
            result = self.client.post("/api/v1/lab/agent", json={"question": "Search the heartbeat policy."})
        self.assertEqual(result.status_code, 200)
        data = result.json()
        self.assertEqual(data["tool_calls"], ["search_knowledge"])
        self.assertEqual(data["model_calls"], 2)
        self.assertEqual(data["sources"][0]["chunk_id"], 10)
        self.assertEqual(data["status"], "completed")
        self.assertEqual(search.call_args.args[0].question, "heartbeat")

    def test_agent_catalog_real_graph(self):
        with self.run_fake([tool_msg("list_policies", {}), AIMessage(content="Fleet Monitoring Policy")]), patch(
            "app.rag_store.list_documents", return_value=[{"document_id": 1, "title": "Fleet Monitoring Policy", "chunk_count": 1}]
        ):
            result = self.client.post("/api/v1/lab/agent", json={"question": "List policies"})
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json()["tool_calls"], ["list_policies"])
        self.assertEqual(result.json()["status"], "completed")

    def test_agent_no_tool_does_not_return_ungrounded_answer(self):
        with self.run_fake([AIMessage(content="invented answer")]):
            response = self.client.post("/api/v1/lab/agent", json={"question": "Explain policy"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "no_tool_called")
        self.assertNotIn("invented answer", response.text)

    def test_agent_no_evidence_abstains(self):
        with self.run_fake([tool_msg("search_knowledge", {"query": "unknown"}),
                            AIMessage(content="invented answer")]), patch(
            "app.rag.retrieve", return_value=rag.SearchResult(sources=[], retrieval_latency_ms=1)
        ):
            response = self.client.post("/api/v1/lab/agent", json={"question": "Unknown facts"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "no_evidence")
        self.assertEqual(response.json()["answer"], rag.NO_CONTEXT)

    def test_agent_model_call_limit(self):
        responses = [tool_msg("list_policies", {}, f"tool-{i}") for i in range(7)]
        with self.run_fake(responses), patch("app.rag_store.list_documents", return_value=[]) as catalog:
            response = self.client.post("/api/v1/lab/agent", json={"question": "Keep listing"})
        self.assertEqual(response.status_code, 503)
        self.assertLessEqual(catalog.call_count, agent_lab.TOOL_LIMIT)

    def test_agent_parallel_tool_limit(self):
        repeated = AIMessage(content="", tool_calls=[
            {"name": "list_policies", "args": {}, "id": f"tool-{i}", "type": "tool_call"}
            for i in range(6)
        ])
        with self.run_fake([repeated, AIMessage(content="Done")]), patch(
            "app.rag_store.list_documents", return_value=[]
        ) as catalog:
            response = self.client.post("/api/v1/lab/agent", json={"question": "List"})
        self.assertEqual(response.status_code, 503)
        self.assertLessEqual(catalog.call_count, agent_lab.TOOL_LIMIT)

    def test_agent_blank_rejected(self):
        response = self.client.post("/api/v1/lab/agent", json={"question": "  "})
        self.assertEqual(response.status_code, 422)

    def test_llamaindex_real_retrieval(self):
        embedder = Mock()
        embedder.embed_query.return_value = VECTOR
        with patch("app.rag_store.snapshot_chunks", return_value=ROWS), patch(
            "app.rag.build_embedder", return_value=embedder
        ):
            response = self.client.post("/api/v1/lab/retrieval/llamaindex", json={"question":"heartbeat","top_k":2,"min_score":0.35})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual([s["chunk_id"] for s in response.json()["sources"]], [10])
        embedder.embed_query.assert_called_once_with("search_query: heartbeat")
        embedder.embed_documents.assert_not_called()

    def test_llamaindex_empty_corpus(self):
        with patch("app.rag_store.snapshot_chunks", return_value=[]), patch("app.rag.build_embedder") as builder:
            response = self.client.post("/api/v1/lab/retrieval/llamaindex", json={"question":"heartbeat"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["sources"], [])
        builder.assert_not_called()

    def test_llamaindex_dependency_failure(self):
        with patch("app.rag_store.snapshot_chunks", side_effect=ConnectionError("secret uri")):
            response = self.client.post("/api/v1/lab/retrieval/llamaindex", json={"question":"heartbeat"})
        self.assertEqual(response.status_code, 503)
        self.assertNotIn("secret uri",response.text)

    def test_benchmark_variant_requests(self):
        path, request = bench.variant_request("baseline", "question")
        self.assertEqual(request["provider"], "ollama")
        self.assertEqual(bench.variant_request("rag_k1", "question")[1]["top_k"],1)
        self.assertEqual(bench.variant_request("rag_k3", "question")[1]["top_k"],3)
        self.assertIn("llamaindex",bench.variant_request("llamaindex","question")[0])

    def test_benchmark_metrics(self):
        template = dict(status=200,error=None,elapsed_ms=100,heuristic_pass=True,source_hit=True,
                        input_tokens=20,output_tokens=5,retrieval_ms=5,generation_ms=90)
        rows = [template, {**template,"elapsed_ms":200,"heuristic_pass":False}, {**template,"status":503,"error":"HTTPStatusError"}]
        report = bench.summarize(rows)
        self.assertEqual(report["successful"],2)
        self.assertEqual(report["p50_ms_success"],150)
        self.assertEqual(report["p95_ms_success"],200)
        self.assertEqual(report["heuristic_pass_pct_success"],50)
        self.assertEqual(report["error_rate_pct"],33.33)

    def test_prompt_ab_same_pipeline(self):
        for name, expected in [("standard",rag.RAG_PROMPT),("evidence_only",lab_api.EVIDENCE_PROMPT)]:
            with patch("app.rag.ask", return_value=rag.AskResult(
                answer="12 minutes",status="generated",sources=[HIT],model="fake",
                model_calls=1,retrieval_latency_ms=1,generation_latency_ms=2,history_saved=False
            )) as ask:
                response=self.client.post("/api/v1/lab/prompt",json={"question":"heartbeat","top_k":3,"prompt_variant":name})
            self.assertEqual(response.status_code,200)
            self.assertIs(ask.call_args.kwargs["prompt"],expected)
            self.assertEqual(ask.call_args.args[0].top_k,3)
        self.assertEqual(bench.variant_request("prompt_standard","question")[1]["prompt_variant"],"standard")
        self.assertEqual(bench.variant_request("prompt_evidence","question")[1]["prompt_variant"],"evidence_only")

    def test_dataset_and_abstention(self):
        data=json.loads((bench.ROOT/"benchmarks/cases.json").read_text(encoding="utf-8"))
        self.assertEqual(len(data),8)
        self.assertTrue(bench.heuristic("12 minutes",data[0]))
        self.assertFalse(bench.heuristic("15 minutes",data[0]))
        self.assertTrue(bench.heuristic("I don't know based on the provided documents.",data[-1]))


if __name__ == "__main__":
    unittest.main()
