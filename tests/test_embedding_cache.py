import unittest
from unittest.mock import patch

from app import rag


class TestEmbeddingCache(unittest.TestCase):

    def setUp(self):
        rag.cached_query_embedding.cache_clear()

    def tearDown(self):
        rag.cached_query_embedding.cache_clear()

    @patch("app.rag.build_embedder")
    def test_cache_hit(self, mock_builder):

        embedder = mock_builder.return_value
        embedder.embed_query.return_value = [0.1, 0.2]

        args = (
            rag.EMBEDDING_MODEL,
            "http://127.0.0.1:11434",
            "Heartbeat threshold?",
        )

        first = rag.cached_query_embedding(*args)
        second = rag.cached_query_embedding(*args)

        self.assertEqual(first, second)
        self.assertEqual(
            embedder.embed_query.call_count, 1
        )

        info = rag.cached_query_embedding.cache_info()

        self.assertEqual(info.hits, 1)
        self.assertEqual(info.misses, 1)

    @patch("app.rag.build_embedder")
    def test_different_questions(self, mock_builder):

        embedder = mock_builder.return_value
        embedder.embed_query.return_value = [0.1, 0.2]

        for question in ("Question A", "Question B"):
            rag.cached_query_embedding(
                rag.EMBEDDING_MODEL,
                "http://127.0.0.1:11434",
                question,
            )

        self.assertEqual(
            embedder.embed_query.call_count, 2
        )

    def test_cache_capacity(self):

        info = rag.cached_query_embedding.cache_info()

        self.assertEqual(info.maxsize, 256)


if __name__ == "__main__":
    unittest.main()