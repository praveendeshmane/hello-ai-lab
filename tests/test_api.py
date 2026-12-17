import unittest

from fastapi.testclient import TestClient
from app.main import app


class TestHelloAI(unittest.TestCase):
    def setUp(self) -> None:
        self.client = TestClient(app)

    def tearDown(self) -> None:
        self.client.close()

    def test_hello_world(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {"message": "Hello World from Recursive AI Lab!"},
        )

    def test_health(self):
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})

    def test_greeting(self):
        response = self.client.post("/api/v1/greet", json={"name": "Praveen"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"message": "Hello, Praveen!"})

    def test_missing_name_is_rejected(self):
        response = self.client.post("/api/v1/greet", json={})
        self.assertEqual(response.status_code, 422)

    def test_empty_name_is_rejected(self):
        response = self.client.post("/api/v1/greet", json={"name": ""})
        self.assertEqual(response.status_code, 422)


if __name__ == "__main__":
    unittest.main()
