import csv
import sys
import statistics

from pathlib import Path
from time import perf_counter

sys.path.insert(
    0, str(Path(__file__).resolve().parents[1])
)

from app import rag


QUESTIONS = [
    "What is the heartbeat alert threshold?",
    "How often are vehicle heartbeats checked?",
    "What is the S1 initial update deadline?",
    "What is the engineer acknowledgement deadline?",
    "What is the CEO annual salary?",
]

results = []


def execute(question, mode, run):

    request = rag.SearchRequest(
        question=question,
        top_k=2,
        min_score=0.35,
    )

    before = rag.cached_query_embedding.cache_info()

    start = perf_counter()

    response = rag.retrieve(request)

    elapsed = (perf_counter() - start) * 1000

    after = rag.cached_query_embedding.cache_info()

    results.append({
        "run": run,
        "mode": mode,
        "question": question,
        "latency_ms": round(elapsed, 2),
        "sources": len(response.sources),
        "hits": after.hits - before.hits,
        "misses": after.misses - before.misses,
    })


def main():

    print("Warming up embedding model...")

    rag.retrieve(
        rag.SearchRequest(
            question="Embedding warmup",
            top_k=2,
        )
    )

    rag.cached_query_embedding.cache_clear()

    for run in range(1, 6):

        print(f"Running iteration {run}")

        for question in QUESTIONS:

            rag.cached_query_embedding.cache_clear()

            execute(question, "MISS", run)
            execute(question, "HIT", run)

    print("\\nBenchmark Results")

    for mode in ("MISS", "HIT"):

        values = [
            row["latency_ms"]
            for row in results
            if row["mode"] == mode
        ]

        print(
            f"{mode}: "
            f"Average={statistics.mean(values):.2f} ms, "
            f"Median={statistics.median(values):.2f} ms, "
            f"Min={min(values):.2f} ms, "
            f"Max={max(values):.2f} ms"
        )

    miss = statistics.median([
        r["latency_ms"]
        for r in results
        if r["mode"] == "MISS"
    ])

    hit = statistics.median([
        r["latency_ms"]
        for r in results
        if r["mode"] == "HIT"
    ])

    improvement = ((miss - hit) / miss) * 100

    print(f"Latency reduction: {improvement:.2f}%")

    output = Path(
        "benchmarks/results/embedding_cache.csv"
    )

    output.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    with output.open(
        "w", newline="", encoding="utf-8-sig"
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=results[0].keys()
        )

        writer.writeheader()
        writer.writerows(results)

    print(f"Saved: {output}")


if __name__ == "__main__":
    main()