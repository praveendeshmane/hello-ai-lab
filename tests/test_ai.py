"""Offline model-adapter and prompt-pipeline tests; no provider charges."""
import os
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda

from app.main import app
from app.llm import build_model


def fake_adapter(answers, usage=True):
    """Return a runnable that records real rendered prompts."""
    prompts = []
    responses = iter(answers)

    def fake_invoke(prompt_value):
        prompts.append(prompt_value.to_messages())
        kwargs = {"usage_metadata": {"input_tokens": 12, "output_tokens": 4, "total_tokens": 16}} if usage else {}
        return AIMessage(content=next(responses), **kwargs)

    return RunnableLambda(fake_invoke), prompts


class TestAI(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def tearDown(self):
        self.client.close()

    def test_zero_shot(self):
        model, prompts = fake_adapter(["Docker packages an application and its dependencies."])
        with patch("app.llm.build_model", return_value=(model, "test-model")):
            r = self.client.post("/api/v1/ai/chat", json={"question": "What is Docker?"})
        self.assertEqual(r.status_code, 200)
        data = r.json()
        self.assertEqual(data["provider"], "ollama")
        self.assertEqual(data["model_calls"], 1)
        self.assertEqual(data["input_tokens"], 12)
        self.assertEqual(data["output_tokens"], 4)
        self.assertGreaterEqual(data["latency_ms"], 0)
        self.assertIn("Docker", data["answer"])
        self.assertEqual(prompts[0][-1].content, "What is Docker?")
        self.assertEqual(len(prompts[0]), 2)

    def test_few_shot(self):
        model, prompts = fake_adapter(["RISK"])
        with patch("app.llm.build_model", return_value=(model, "test-model")):
            r = self.client.post("/api/v1/ai/chat", json={
                "question": "A supplier may miss the deadline.", "mode": "few_shot"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["answer"], "RISK")
        self.assertEqual(len(prompts[0]), 8)
        self.assertEqual(prompts[0][2].content, "RISK")
        self.assertEqual(prompts[0][-1].content, "A supplier may miss the deadline.")

    def test_prompt_chain(self):
        model, prompts = fake_adapter(["A fictional service is down.", "Check logs and restore service."])
        with patch("app.llm.build_model", return_value=(model, "test-model")):
            r = self.client.post("/api/v1/ai/chat", json={
                "question": "A fictional service is down.", "mode": "chain"})
        self.assertEqual(r.status_code, 200)
        data = r.json()
        self.assertEqual(data["model_calls"], 2)
        self.assertEqual(data["input_tokens"], 24)
        self.assertEqual(data["output_tokens"], 8)
        self.assertIn(data["intermediate"], prompts[1][-1].content)
        self.assertEqual(data["answer"], "Check logs and restore service.")

    def test_missing_usage_is_null(self):
        model, _ = fake_adapter(["Hello"], usage=False)
        with patch("app.llm.build_model", return_value=(model, "test-model")):
            r = self.client.post("/api/v1/ai/chat", json={"question": "Hello"})
        self.assertEqual(r.status_code, 200)
        self.assertIsNone(r.json()["input_tokens"])
        self.assertIsNone(r.json()["output_tokens"])

    def test_blank_question(self):
        r = self.client.post("/api/v1/ai/chat", json={"question": "   "})
        self.assertEqual(r.status_code, 422)

    def test_invalid_provider(self):
        r = self.client.post("/api/v1/ai/chat", json={"question": "Hello", "provider": "other"})
        self.assertEqual(r.status_code, 422)

    def test_openai_disabled(self):
        with patch.dict(os.environ, {"ENABLE_OPENAI": "false"}):
            r = self.client.post("/api/v1/ai/chat", json={"question": "Hello", "provider": "openai"})
        self.assertEqual(r.status_code, 403)

    def test_openai_missing_key(self):
        with patch.dict(os.environ, {"ENABLE_OPENAI": "true", "OPENAI_API_KEY": ""}):
            r = self.client.post("/api/v1/ai/chat", json={"question": "Hello", "provider": "openai"})
        self.assertEqual(r.status_code, 403)

    def test_provider_failure_is_503(self):
        with patch("app.llm.build_model", side_effect=ConnectionError("sensitive exception detail")):
            r = self.client.post("/api/v1/ai/chat", json={"question": "Hello"})
        self.assertEqual(r.status_code, 503)
        self.assertNotIn("sensitive", r.text)

    def test_openai_adapter_config_only(self):
        # Constructor verification only: no HTTP request is made.
        with patch.dict(os.environ, {"ENABLE_OPENAI": "true", "OPENAI_API_KEY": "test-not-real", "OPENAI_MODEL": "gpt-6-luna"}):
            model, name = build_model("openai")
        self.assertEqual(name, "gpt-6-luna")
        self.assertTrue(model.use_responses_api)
        self.assertEqual(model.max_retries, 0)
        self.assertEqual(model.max_tokens, 256)

    def test_ollama_adapter_config_only(self):
        # Constructor verification only: no inference is made.
        with patch.dict(os.environ, {"OLLAMA_MODEL": "llama3.2:1b", "OLLAMA_BASE_URL": "http://127.0.0.1:11434"}):
            model, name = build_model("ollama")
        self.assertEqual(name, "llama3.2:1b")
        self.assertEqual(model.num_predict, 256)


if __name__ == "__main__":
    unittest.main()
