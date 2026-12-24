import os
import unittest
from unittest.mock import patch
from app import rag


class MultiHistory(unittest.TestCase):
    @patch.dict(os.environ, {"RAG_SHARED_GENERATION": "0"})
    def test_one_event(self):
        q = "What is A and what is B?"
        def run(i):
            source = rag.Source(document_id=i, chunk_id=i, title="Doc",
                                chunk_index=0, content="Fact", score=0.9)
            return (rag.SearchResult(sources=[source], retrieval_latency_ms=3),
                    "Fact [1].", "fake", 1, 5, {"input_tokens": 10, "output_tokens": 4})
        with patch.object(rag, "_answer_part", side_effect=[run(1), run(2)]), \
             patch.object(rag.rag_store, "save_history") as save:
            result = rag.ask(rag.SearchRequest(question=q))
        save.assert_called_once()
        self.assertEqual(save.call_args.args[0]["question"], q)
        self.assertEqual(save.call_args.args[0]["answer"], result.answer)
        self.assertIn("Fact [2]", result.answer)
        self.assertEqual((result.model_calls, result.input_tokens, result.output_tokens), (2, 20, 8))
        self.assertEqual((result.retrieval_latency_ms, result.generation_latency_ms), (6, 10))
