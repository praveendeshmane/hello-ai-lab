from locust import HttpUser, task, between


class Lab(HttpUser):

    wait_time = between(5, 8)

    @task
    def ready(self):
        self.client.get(
            "/api/v1/rag/readiness",
            headers={
                "Connection": "close"
            },
            timeout=15
        )