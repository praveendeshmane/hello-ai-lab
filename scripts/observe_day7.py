"""Bounded synthetic HTTP probe: local or SSM/kubectl tunnel only.
No LLM calls, payloads, or external load testing. Measures client latency.
"""
import argparse
import json
import math
from concurrent.futures import ThreadPoolExecutor
from time import perf_counter
from urllib.parse import urlsplit

import httpx


def percentile(samples, quantile):
    if not samples:
        raise ValueError("No latency samples")
    ordered = sorted(samples)
    return ordered[max(0, math.ceil(quantile * len(ordered)) - 1)]


def validated_base(value):
    parsed = urlsplit(value)
    if (parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost"}
            or parsed.username or parsed.password or parsed.query or parsed.fragment
            or parsed.path not in {"", "/"} or parsed.port is None):
        raise argparse.ArgumentTypeError("Use http://127.0.0.1:PORT or http://localhost:PORT")
    return value.rstrip("/")


def run(base, count, workers):
    with httpx.Client(base_url=base, timeout=5, trust_env=False, follow_redirects=False) as client:
        def request(unused):
            started = perf_counter()
            try:
                response = client.get("/api/v1/runtime")
                status = response.status_code
            except httpx.HTTPError:
                status = 0  # client/transport error, not an HTTP status
            return (perf_counter() - started) * 1000, status

        started = perf_counter()
        with ThreadPoolExecutor(max_workers=workers) as pool:
            results = list(pool.map(request, range(count)))
        elapsed = perf_counter() - started
    durations = [duration for duration, status in results]
    success = sum(200 <= status < 300 for _, status in results)
    report = {
        "url": base + "/api/v1/runtime",
        "requests": count,
        "concurrency": workers,
        "success_count": success,
        "http_5xx_count": sum(500 <= status < 600 for _, status in results),
        "transport_errors": sum(status == 0 for _, status in results),
        "success_pct": round(success / count * 100, 2),
        "duration_seconds": round(elapsed, 3),
        "throughput_rps": round(count / elapsed, 2),
        "p50_ms": round(percentile(durations, 0.50), 2),
        "p95_ms": round(percentile(durations, 0.95), 2),
        "p99_ms": round(percentile(durations, 0.99), 2),
    }
    report["sample_slo_pass"] = success / count >= .99 and percentile(durations, .95) < 500
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", type=validated_base, default="http://127.0.0.1:8000")
    parser.add_argument("--requests", type=int, default=30, choices=range(1, 101), metavar="1-100")
    parser.add_argument("--concurrency", type=int, default=2, choices=range(1, 5), metavar="1-4")
    args = parser.parse_args()
    print(json.dumps(run(args.base_url, args.requests, args.concurrency), indent=2))


if __name__ == "__main__":
    main()
