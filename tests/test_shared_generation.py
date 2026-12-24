import unittest
from app.shared_generation import parse


class SharedTests(unittest.TestCase):
    def test_unknown(self):
        self.assertEqual(parse("Q1: A [1]\nQ2: UNKNOWN [3]", [[1], [3]]), ["A [1]", "UNKNOWN"])

    def test_cross_reference(self):
        self.assertEqual(parse("Q1: A [1]\nQ2: B [1]", [[1], [3]]), ["A [1]", None])

    def test_duplicate(self):
        self.assertEqual(parse("Q1: A [1]\nQ1: B [1]", [[1], [3]]), [None, None])

    def test_all_unknown(self):
        self.assertEqual(parse("Q1: UNKNOWN\nQ2: UNKNOWN", [[1], [3]]), [None, None])

    def test_pair(self):
        self.assertEqual(parse("Q1: A [1]\nQ2: B [3]", [[1], [3]]), ["A [1]", "B [3]"])
