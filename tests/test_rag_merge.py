import unittest
from types import SimpleNamespace as Obj
from app.rag_merge import merge_parts


class MergeTests(unittest.TestCase):
    def setUp(self):
        self.a = Obj(document_id=1, chunk_id=1)
        self.b = Obj(document_id=2, chunk_id=1)

    def merge(self, answer, sources):
        return merge_parts([
            ("First?", Obj(sources=[self.a]), "12 minutes [1]."),
            ("Second?", Obj(sources=sources), answer),
        ], "Unknown")

    def test_remap(self):
        text, sources = self.merge("15 minutes [1]. Also [2].", [self.b, self.a])
        self.assertEqual(sources, [self.a, self.b])
        self.assertIn("15 minutes [2]. Also [1].", text)

    def test_partial(self):
        text, _ = self.merge("Unknown", [])
        self.assertIn("12 minutes [1]", text)
        self.assertIn("Second?\nUnknown", text)

    def test_bad_refs(self):
        for answer in ("Unsupported [0]", "Unsupported [2]", "Unsupported"):
            self.assertNotIn("Unsupported", self.merge(answer, [self.b])[0])
