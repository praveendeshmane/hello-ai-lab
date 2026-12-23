"""Offline guardrail checks: these are not terraform validate or live AWS tests."""
import re
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


class Day6ConfigurationTests(unittest.TestCase):
    def test_ci_is_unprivileged(self):
        ci = yaml.safe_load(read(".github/workflows/ci.yml"))
        self.assertEqual(ci["permissions"], {"contents": "read"})
        self.assertIn("pull_request", ci["on"])
        self.assertIn("smoke_container_day6.sh", str(ci))
        self.assertNotIn("configure-aws-credentials", str(ci))

    def test_publish_manual_main_only(self):
        cd = yaml.safe_load(read(".github/workflows/publish-ecr.yml"))
        self.assertEqual(set(cd["on"]), {"workflow_dispatch"})
        self.assertEqual(cd["permissions"]["id-token"], "write")
        self.assertEqual(cd["jobs"]["publish"]["if"], "github.ref == 'refs/heads/main'")
        self.assertNotIn("AWS_SECRET_ACCESS_KEY", str(cd))
        self.assertNotIn("terraform apply", str(cd))
        self.assertIn("imageDigest", str(cd))

    def test_aws_account_guards(self):
        for stack in ("registry", "compute"):
            self.assertIn("allowed_account_ids = [var.aws_account_id]", read(f"infra/day6/{stack}/versions.tf"))

    def test_registry_is_immutable_and_not_force_deleted(self):
        registry = read("infra/day6/registry/main.tf")
        self.assertIn('image_tag_mutability = "IMMUTABLE"', registry)
        self.assertRegex(registry, r"force_delete\s*=\s*false")
        self.assertIn("repo:praveendeshmane@17041909/hello-ai-lab@1506846190:ref:refs/heads/main",registry,)
        self.assertNotIn("ecr:*", registry)
        self.assertNotIn('resource "aws_iam_openid_connect_provider"', registry)

    def test_compute_is_ssm_only(self):
        compute = read("infra/day6/compute/main.tf")
        self.assertNotRegex(compute, r'(?m)^\s*ingress\s*\{')
        self.assertNotIn('resource "aws_nat_gateway"', compute)
        self.assertNotIn('resource "aws_lb"', compute)
        self.assertRegex(compute, r'http_tokens\s*=\s*"required"')
        self.assertIn('cpu_credits = "standard"', compute)
        self.assertIn('instance_initiated_shutdown_behavior = "terminate"', compute)
        self.assertIn('delete_on_termination = true', compute)

    def test_deploy_digest_loopback_and_cloud_disabled(self):
        compute = read("infra/day6/compute/main.tf")
        bootstrap = read("infra/day6/compute/bootstrap.sh.tftpl")
        self.assertRegex(compute, r"image_digest\s*=\s*var.image_digest")
        self.assertIn("127.0.0.1:8000:8000", bootstrap)
        self.assertIn("ENABLE_OPENAI=false", bootstrap)
        self.assertIn("shutdown -P", bootstrap)
        self.assertNotIn("OPENAI_API_KEY", bootstrap)

    def test_state_and_plans_are_ignored(self):
        ignore = read(".gitignore")
        for pattern in ("*.tfstate", "*.tfvars", "*.tfplan", ".env", "**/.terraform/"):
            self.assertIn(pattern, ignore)


if __name__ == "__main__":
    unittest.main()
