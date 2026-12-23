"""Bounded-cardinality HTTP metrics and privacy-conscious completion logs.

Single-process educational app. Scrape each replica separately; counters reset
on process restart. Do not expose the metrics endpoint to the public Internet.
"""
import json
import logging
import socket
import sys
from datetime import datetime, timezone
from time import perf_counter
from uuid import uuid4

from prometheus_client import CollectorRegistry, Counter, Histogram, generate_latest

EXCLUDED = {"/metrics", "/health", "/health/startup", "/health/live", "/health/ready"}
METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"}
LOGGER = logging.getLogger("hello_ai.request")
if not LOGGER.handlers:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter("%(message)s"))
    LOGGER.addHandler(handler)
LOGGER.setLevel(logging.INFO)
LOGGER.propagate = False


class Telemetry:
    def __init__(self):
        self.registry = CollectorRegistry()
        self.requests = Counter(
            "hello_ai_http_requests", "Completed HTTP requests (excluding health and metrics)",
            ("route", "method", "status_class"), registry=self.registry,
        )
        self.latency = Histogram(
            "hello_ai_http_request_duration_seconds", "ASGI request duration in seconds",
            ("route", "method"), registry=self.registry,
            buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2, 5, 15, 30, 60, 120, 300),
        )

    def render(self):
        return generate_latest(self.registry)


class RequestTelemetryMiddleware:
    def __init__(self, app, telemetry):
        self.app = app
        self.telemetry = telemetry

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope.get("path") in EXCLUDED:
            await self.app(scope, receive, send)
            return

        request_id = uuid4().hex  # never trust externally supplied IDs
        started = perf_counter()
        status = 500
        error_type = None

        async def tracked_send(message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                headers = [(k, v) for k, v in message.get("headers", []) if k.lower() != b"x-request-id"]
                headers.append((b"x-request-id", request_id.encode("ascii")))
                message = {**message, "headers": headers}
            await send(message)

        try:
            await self.app(scope, receive, tracked_send)
        except Exception as exc:
            # Preserve framework exception handling and do not log raw exception text.
            error_type = type(exc).__name__
            raise
        finally:
            seconds = perf_counter() - started
            route = getattr(scope.get("route"), "path", None) or "__unmatched__"
            method = scope.get("method", "")
            method = method if method in METHODS else "OTHER"
            status_class = f"{status // 100}xx" if 100 <= status <= 599 else "other"
            self.telemetry.requests.labels(route, method, status_class).inc()
            self.telemetry.latency.labels(route, method).observe(seconds)
            event = {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "event": "http_request",
                "request_id": request_id,
                "instance": socket.gethostname(),
                "route": route,
                "method": method,
                "status_code": status,
                "duration_ms": round(seconds * 1000, 3),
            }
            if error_type:
                event["error_type"] = error_type
            # No payload, query strings, model responses, client IP, auth headers,
            # environment variables, raw URL or exception messages.
            LOGGER.info(json.dumps(event, separators=(",", ":")))
