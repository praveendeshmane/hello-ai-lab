"""Small, opt-in load test. Use ONLY against your local Hello AI lab."""
from locust import HttpUser, between, task


class ApiUser(HttpUser):
    host = "http://127.0.0.1:8000"
    wait_time = between(1, 2)

    @task(3)
    def health(self):
        self.client.get("/health", name="/health", timeout=15)

    @task(1)
    def documents(self):
        self.client.get("/api/v1/rag/documents", name="/rag/documents", timeout=15)


class SemanticSearchUser(HttpUser):
    host = "http://127.0.0.1:8000"
    wait_time = between(3, 5)

    @task
    def search(self):
        self.client.post(
            "/api/v1/rag/search", name="/rag/search",
            json={"question": "What is the fictional heartbeat alert threshold?", "top_k": 3, "min_score": 0.35},
            timeout=180,
        )
