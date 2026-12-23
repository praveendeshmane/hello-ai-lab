"""Offline probe/API regression and manifest consistency tests."""
import unittest
from pathlib import Path
from unittest.mock import patch

import yaml
from fastapi.testclient import TestClient
from app.main import app

ROOT = Path(__file__).resolve().parents[1]


def docs(name):
    return list(yaml.safe_load_all((ROOT / "k8s" / name).read_text()))


class Day5Tests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def tearDown(self):
        self.client.close()

    def test_probe_routes(self):
        with patch("app.main.Path.exists", return_value=False):
            for path in ("/health/live", "/health/ready", "/health/startup"):
                self.assertEqual(self.client.get(path).status_code, 200)

    def test_readiness_failure_does_not_fail_liveness(self):
        with patch("app.main.Path.exists", autospec=True, side_effect=lambda path: path.name == "hello-ai-not-ready"):
            self.assertEqual(self.client.get("/health/ready").status_code, 503)
            self.assertEqual(self.client.get("/health/live").status_code, 200)

    def test_liveness_fault(self):
        with patch("app.main.Path.exists", autospec=True, side_effect=lambda path: path.name == "hello-ai-not-live"):
            self.assertEqual(self.client.get("/health/live").status_code, 503)
            self.assertEqual(self.client.get("/health/ready").status_code, 200)

    def test_runtime_identity(self):
        with patch("app.main.socket.gethostname", return_value="pod-test"):
            self.assertEqual(self.client.get("/api/v1/runtime").json(), {"instance": "pod-test", "version": app.version})

    def test_every_manifest_is_namespaced(self):
        for path in (ROOT / "k8s").glob("*.yaml"):
            for item in docs(path.name):
                self.assertTrue(item["apiVersion"])
                if item["kind"] != "Namespace":
                    self.assertEqual(item["metadata"]["namespace"], "hello-ai-lab")

    def test_api_probes_services_and_image(self):
        config, secret, deployment, service = docs("10-api.yaml")
        template = deployment["spec"]["template"]
        container = template["spec"]["containers"][0]
        self.assertEqual(service["spec"]["selector"], template["metadata"]["labels"])
        self.assertEqual(container["image"], "hello-ai:day5")
        self.assertEqual(container["imagePullPolicy"], "Never")
        self.assertEqual(service["spec"]["type"], "ClusterIP")
        self.assertEqual(service["spec"]["ports"][0]["targetPort"], container["ports"][0]["name"])
        for probe in ("startupProbe", "readinessProbe", "livenessProbe"):
            path = container[probe]["httpGet"]["path"]
            with patch("app.main.Path.exists", return_value=False):
                self.assertEqual(self.client.get(path).status_code, 200)
        self.assertEqual(config["data"]["ENABLE_OPENAI"], "false")
        for env in container["env"]:
            self.assertIn(env["valueFrom"]["secretKeyRef"]["key"], secret["stringData"])

    def test_database_schema_matches_day3(self):
        schema = docs("20-databases.yaml")[0]["data"]["001-init.sql"]
        self.assertEqual(schema.strip(), (ROOT / "db" / "init.sql").read_text().strip())

    def test_services_and_claims_match(self):
        for filename in ("20-databases.yaml", "30-ollama.yaml"):
            resources = docs(filename)
            claims = {r["metadata"]["name"] for r in resources if r["kind"] == "PersistentVolumeClaim"}
            for deployment in (r for r in resources if r["kind"] == "Deployment"):
                self.assertEqual(deployment["spec"]["strategy"]["type"], "Recreate")
                pod = deployment["spec"]["template"]
                service = next(r for r in resources if r["kind"] == "Service" and r["metadata"]["name"] == deployment["metadata"]["name"])
                self.assertEqual(service["spec"]["selector"], pod["metadata"]["labels"])
                for vol in pod["spec"]["volumes"]:
                    if "persistentVolumeClaim" in vol:
                        self.assertIn(vol["persistentVolumeClaim"]["claimName"], claims)

    def test_storage_exercises_do_not_claim_local_path_is_csi(self):
        for name, sc in (("40-storage-lab.yaml", "local-path"), ("41-csi-lab.yaml", "csi-hostpath-sc")):
            claim, pod = docs(name)
            self.assertEqual(claim["spec"]["storageClassName"], sc)
            self.assertEqual(pod["spec"]["volumes"][0]["persistentVolumeClaim"]["claimName"], claim["metadata"]["name"])

    def test_compose_reuses_environment_without_cloud(self):
        data = yaml.safe_load((ROOT / "compose.day5.yaml").read_text())
        api = data["services"]["api"]
        self.assertEqual(api["environment"]["ENABLE_OPENAI"], "false")
        self.assertEqual(api["image"], "hello-ai:day5")
        self.assertEqual(api["ports"], ["127.0.0.1:8000:8000"])
        self.assertEqual(set(api["depends_on"]), {"postgres", "mongo"})
