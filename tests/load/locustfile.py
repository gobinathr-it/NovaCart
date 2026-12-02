"""Locust load test for AegisRAG query & health endpoints.

Run locally against Docker Compose:
    locust -f tests/load/locustfile.py --host http://localhost:8001
"""

from locust import HttpUser, between, task


class RagUser(HttpUser):
    wait_time = between(0.2, 0.8)

    @task(6)
    def query_rag(self) -> None:
        self.client.post(
            "/v1/query",
            json={"query": "What is the parental leave policy?", "top_k": 4},
        )

    @task(1)
    def check_health(self) -> None:
        self.client.get("/health")
