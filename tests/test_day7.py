"""Day 7 functionality and configuration tests (no live cloud dependencies)."""
import argparse
import json
import re
import unittest
from pathlib import Path

import yaml
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.main import app, telemetry
from app.observability import RequestTelemetryMiddleware, Telemetry
from scripts.observe_day7 import percentile, validated_base

ROOT = Path(__file__).resolve().parents[1]


class Day7Tests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def tearDown(self):
        self.client.close()

    def test_request_ids_are_server_generated(self):
        first = self.client.get("/", headers={"X-Request-ID": "untrusted-secret"})
        second = self.client.get("/")
        self.assertRegex(first.headers["x-request-id"], r"^[0-9a-f]{32}$")
        self.assertNotEqual(first.headers["x-request-id"], second.headers["x-request-id"])

    def test_completion_logs_no_payload_or_raw_query(self):
        with self.assertLogs("hello_ai.request", level="INFO") as logs:
            result = self.client.post("/api/v1/greet?private=DO_NOT_LOG_QUERY",
                                      json={"name": "DO_NOT_LOG_BODY"},
                                      headers={"Authorization": "Bearer DO_NOT_LOG_TOKEN"})
        self.assertEqual(result.status_code, 200)
        text = logs.records[-1].getMessage()
        self.assertNotIn("DO_NOT_LOG", text)
        event = json.loads(text)
        self.assertEqual(event["route"], "/api/v1/greet")
        self.assertEqual(event["status_code"], 200)
        self.assertEqual(event["request_id"], result.headers["x-request-id"])
        self.assertGreaterEqual(event["duration_ms"], 0)

    def test_metrics_counter_and_histogram(self):
        tags = {"route": "/", "method": "GET", "status_class": "2xx"}
        before = telemetry.registry.get_sample_value("hello_ai_http_requests_total", tags) or 0
        self.client.get("/")
        after = telemetry.registry.get_sample_value("hello_ai_http_requests_total", tags)
        self.assertEqual(after, before + 1)
        text = self.client.get("/metrics").text
        self.assertIn("hello_ai_http_request_duration_seconds_bucket", text)
        self.assertIn("hello_ai_http_requests_total", text)

    def test_unknown_path_uses_bounded_label(self):
        with self.assertLogs("hello_ai.request") as logs:
            self.assertEqual(self.client.get("/secret-unique-path-2389").status_code, 404)
        event = json.loads(logs.records[-1].getMessage())
        self.assertEqual(event["route"], "__unmatched__")
        self.assertNotIn("secret-unique-path", self.client.get("/metrics").text)

    def test_health_and_scrape_excluded(self):
        before = telemetry.render()
        self.client.get("/health/live")
        self.client.get("/metrics")
        self.assertEqual(before, telemetry.render())

    def test_unhandled_exception_recorded_without_raw_message(self):
        mini = FastAPI()
        isolated = Telemetry()
        mini.add_middleware(RequestTelemetryMiddleware, telemetry=isolated)
        @mini.get("/explode")
        def explode():
            raise RuntimeError("DO_NOT_LOG_EXCEPTION")
        with TestClient(mini, raise_server_exceptions=False) as client:
            with self.assertLogs("hello_ai.request") as logs:
                response = client.get("/explode")
        self.assertEqual(response.status_code, 500)
        event = json.loads(logs.records[-1].getMessage())
        self.assertEqual(event["status_code"], 500)
        self.assertNotIn("DO_NOT_LOG_EXCEPTION", logs.records[-1].getMessage())

    def test_bounded_benchmark(self):
        self.assertEqual(percentile([1, 2, 3, 4], .95), 4)
        self.assertEqual(validated_base("http://127.0.0.1:8081/"), "http://127.0.0.1:8081")
        for url in ("https://example.com", "http://192.168.1.1:8000", "http://localhost:8000/private"):
            with self.assertRaises(argparse.ArgumentTypeError):
                validated_base(url)

    def test_monitoring_manifest_scrapes_pod_ips(self):
        docs = list(yaml.safe_load_all((ROOT / "k8s/50-prometheus.yaml").read_text(encoding="utf-8")))
        headless, config, dep, svc = docs
        self.assertEqual(headless["spec"]["clusterIP"], "None")
        scrape = yaml.safe_load(config["data"]["prometheus.yml"])["scrape_configs"][0]
        self.assertEqual(scrape["dns_sd_configs"][0]["port"], 8000)
        self.assertEqual(dep["spec"]["template"]["spec"]["automountServiceAccountToken"], False)
        self.assertEqual(svc["spec"]["type"], "ClusterIP")

    def test_cloudwatch_opt_in_and_scope(self):
        variables = (ROOT / "infra/day6/compute/variables.tf").read_text(encoding="utf-8")
        config = (ROOT / "infra/day6/compute/observability.tf").read_text(encoding="utf-8")
        bootstrap = (ROOT / "infra/day6/compute/bootstrap.sh.tftpl").read_text(encoding="utf-8")
        self.assertRegex(variables, r'variable "enable_cloudwatch_logs"\s*\{\s*type\s*=\s*bool\s*default\s*=\s*false')
        self.assertIn("var.enable_cloudwatch_logs ? 1 : 0", config)
        self.assertRegex(config, r"retention_in_days\s*=\s*1")
        self.assertIn(":log-stream:*", config)
        self.assertNotIn("logs:*", config)
        self.assertIn("awslogs-create-group=false", bootstrap)

    def test_oidc_warning_fixed_and_account_check_retained(self):
        workflow = (ROOT / ".github/workflows/publish-ecr.yml").read_text(encoding="utf-8")
        self.assertNotIn("allowed-account-ids:", workflow)
        self.assertIn('[[ "$actual_account" == "$LAB_ACCOUNT" ]]', workflow)


if __name__ == "__main__":
    unittest.main()
