import unittest

from app.query_decomposer import decompose_query


class TestQueryDecomposer(unittest.TestCase):

    def test_single_question(self):
        question = "What is the alert threshold?"

        self.assertEqual(
            decompose_query(question),
            [question],
        )

    def test_multiple_questions(self):
        question = (
            "What is the heartbeat alert threshold "
            "and what is the CEO salary?"
        )

        self.assertEqual(
            decompose_query(question),
            [
                "What is the heartbeat alert threshold?",
                "What is the CEO salary?",
            ],
        )

    def test_different_question_types(self):
        question = (
            "How often are heartbeats checked "
            "and where does the CEO live?"
        )

        self.assertEqual(
            decompose_query(question),
            [
                "How often are heartbeats checked?",
                "Where does the CEO live?",
            ],
        )

    def test_preserve_compound_phrase(self):
        question = (
            "What are the support and escalation policies?"
        )

        self.assertEqual(
            decompose_query(question),
            [question],
        )

    def test_empty_question(self):
        self.assertEqual(decompose_query(""), [])

    def test_preserve_acronym(self):
        question = (
            "What is the S1 deadline "
            "and what is the CEO salary?"
        )

        result = decompose_query(question)

        self.assertIn("S1", result[0])
        self.assertIn("CEO", result[1])

    def test_maximum_parts(self):
        question = (
            "What is A and what is B "
            "and what is C and what is D?"
        )

        self.assertEqual(
            decompose_query(question),
            [question],
        )

    def test_case_insensitive(self):
        question = "What is A AND What is B?"

        self.assertEqual(
            decompose_query(question),
            ["What is A?", "What is B?"],
        )


if __name__ == "__main__":
    unittest.main()