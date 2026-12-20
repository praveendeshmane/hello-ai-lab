"""Paired local experiments using actual API responses. No paid calls."""
import argparse
import csv
import json
import math
import re
import statistics
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter

import httpx

ROOT = Path(__file__).resolve().parents[1]
URL = "http://127.0.0.1:8000"
EXPERIMENTS = {
    "grounding": ("baseline", "rag_k3"),
    "depth": ("rag_k1", "rag_k3"),
    "prompt": ("prompt_standard", "prompt_evidence"),
    "retriever": ("pgvector", "llamaindex"),
}
ABSTAIN = re.compile(r"don't know|do not know|cannot (?:determine|answer)|not (?:provided|specified|mentioned|available|disclosed|stated|included|known)|no (?:information|evidence)|insufficient information", re.I)


def percentile(values, q):
    """Nearest-rank percentile; adequate for a small teaching sample."""
    ordered = sorted(values)
    return ordered[max(0, math.ceil(len(ordered) * q) - 1)] if ordered else None


def heuristic(answer, case):
    """String-match proxy only: it may pass incorrect or contradictory answers."""
    return bool(re.search(case["pattern"], answer, re.I)) if case["pattern"] else bool(ABSTAIN.search(answer))


def variant_request(variant, question):
    if variant == "baseline":
        return "/api/v1/ai/chat", {"question": question, "provider": "ollama", "mode": "zero_shot"}
    payload = {"question": question, "top_k": 1 if variant == "rag_k1" else 3, "min_score": 0.35}
    if variant in {"prompt_standard", "prompt_evidence"}:
        return "/api/v1/lab/prompt", {**payload, "prompt_variant": "standard" if variant == "prompt_standard" else "evidence_only"}
    paths = {"rag_k1": "/api/v1/rag/ask", "rag_k3": "/api/v1/rag/ask",
             "pgvector": "/api/v1/rag/search", "llamaindex": "/api/v1/lab/retrieval/llamaindex"}
    return paths[variant], payload


def trial(client, variant, case, repeat):
    path, payload = variant_request(variant, case["question"])
    start = perf_counter()
    row = {
        "variant": variant, "case_id": case["id"], "repeat": repeat,
        "question": case["question"], "expected": case["expected"], "expected_source": case["source"],
        "status": None, "error": None, "elapsed_ms": None, "answer": None, "heuristic_pass": None,
        "source_hit": None, "source_titles": None, "retrieval_ms": None, "generation_ms": None,
        "model": None, "model_calls": None, "input_tokens": None, "output_tokens": None,
    }
    try:
        response = client.post(URL + path, json=payload)
        row["status"] = response.status_code
        response.raise_for_status()
        data = response.json()
        row.update(model=data.get("model"), model_calls=data.get("model_calls"),
                   input_tokens=data.get("input_tokens"), output_tokens=data.get("output_tokens"),
                   retrieval_ms=data.get("retrieval_latency_ms"), generation_ms=data.get("generation_latency_ms"))
        if isinstance(data.get("answer"), str):
            row["answer"] = data["answer"]
            row["heuristic_pass"] = heuristic(data["answer"], case)
        if "sources" in data:
            titles = [s["title"] for s in data["sources"]]
            row["source_titles"] = json.dumps(titles, ensure_ascii=False)
            if case["source"]:
                row["source_hit"] = case["source"] in titles
    except Exception as exc:
        row["error"] = type(exc).__name__
    row["elapsed_ms"] = round((perf_counter() - start) * 1000, 2)
    return row


def summarize(rows):
    successful = [r for r in rows if r["status"] == 200 and not r["error"]]
    latencies = [r["elapsed_ms"] for r in successful]
    def rate(key):
        values = [r[key] for r in successful if r[key] is not None]
        return round(100 * sum(values) / len(values), 2) if values else None
    def avg(key):
        values = [r[key] for r in successful if r[key] is not None]
        return round(statistics.mean(values), 2) if values else None
    return {
        "requests": len(rows), "successful": len(successful),
        "error_rate_pct": round(100 * (len(rows)-len(successful)) / len(rows), 2) if rows else None,
        "p50_ms_success": round(statistics.median(latencies),2) if latencies else None,
        "p95_ms_success": percentile(latencies,0.95),
        "heuristic_pass_pct_success": rate("heuristic_pass"),
        "expected_document_hit_pct_success": rate("source_hit"),
        "mean_input_tokens_reported": avg("input_tokens"),
        "mean_output_tokens_reported": avg("output_tokens"),
        "mean_retrieval_ms_reported": avg("retrieval_ms"),
        "mean_generation_ms_reported": avg("generation_ms"),
        "local_model_api_fee": "none; local compute/electricity not measured",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--experiment", choices=EXPERIMENTS, default="grounding")
    parser.add_argument("--repeats", type=int, choices=range(1, 6), default=1)
    parser.add_argument("--limit", type=int, choices=range(1, 9), default=8, help="Quick test: use --limit 3")
    parser.add_argument("--label", default="run", help="Tag the run, e.g. llama32 or qwen3")
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", args.label):
        parser.error("--label must be letters, digits, underscore or hyphen")
    cases = json.loads((ROOT / "benchmarks/cases.json").read_text(encoding="utf-8"))
    if args.experiment == "retriever":
        cases = [case for case in cases if case["source"]]
    cases = cases[:args.limit]
    variants = EXPERIMENTS[args.experiment]
    rows = []
    with httpx.Client(timeout=300, trust_env=False) as client:
        ready = client.get(URL + "/api/v1/rag/readiness")
        ready.raise_for_status()
        titles = {d["title"] for d in client.get(URL + "/api/v1/rag/documents").raise_for_status().json()}
        missing = {c["source"] for c in cases if c["source"]} - titles
        if missing:
            raise SystemExit("Seed the Day 3 policy documents first.")
        # One warm-up per variant, logged separately, not in the measured sample.
        for variant in variants:
            warm = trial(client, variant, cases[0], 0)
            print("Warm-up (excluded):", variant, warm["status"], warm["elapsed_ms"], flush=True)
        for repeat in range(1, args.repeats + 1):
            for i, case in enumerate(cases):
                order = variants if (i + repeat) % 2 else variants[::-1]
                for variant in order:
                    row = trial(client, variant, case, repeat)
                    rows.append(row)
                    print(variant, case["id"], row["status"], row["elapsed_ms"], "ms", flush=True)
    summary = {variant: summarize([row for row in rows if row["variant"] == variant]) for variant in variants}
    out = ROOT / "benchmarks" / "results"
    out.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    prefix = out / f"{args.experiment}_{args.label}_{timestamp}"
    with prefix.with_suffix(".csv").open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    prefix.with_suffix(".json").write_text(json.dumps({
        "experiment": args.experiment, "repeats": args.repeats, "cases": len(cases),
        "variants": summary,
        "notes": "Paired local lab benchmark, not a statistically powered experiment. Heuristic matches are not correctness; inspect answers and evidence. Retrieval-only runs exclude generation. LlamaIndex latency includes snapshot/index construction. RAG /ask writes fictional query history.",
    }, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))
    print("Results:", prefix.with_suffix(".csv"), prefix.with_suffix(".json"))
    if any(row["error"] for row in rows):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
