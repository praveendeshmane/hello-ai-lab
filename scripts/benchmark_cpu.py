"""Run from the Hello AI project root with the existing scripts/evaluate_rag.py."""
import argparse, csv, math, os, random, runpy, statistics, sys, time
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

def save(path, rows):
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

def summary(rows):
    out = []
    for threads in dict.fromkeys(r["threads"] for r in rows):
        group = [r for r in rows if r["threads"] == threads]
        times = sorted(r["wall_s"] for r in group if r["result"] != "ERROR")
        out.append(dict(threads=threads, tests=len(group),
            passed=sum(r["result"]=="PASS" for r in group),
            review=sum(r["result"]=="REVIEW" for r in group),
            errors=len(group)-len(times),
            median_s=round(statistics.median(times),3) if times else "",
            p95_s=times[math.ceil(.95*len(times))-1] if times else "",
            under5_pct=round(100*sum(t<5 for t in times)/len(group),2)))
    return out

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--rounds",type=int,default=3)
    p.add_argument("--threads",nargs="+",default=["auto","4","6","8","12"],
                   choices=["auto","4","6","8","12"])
    args=p.parse_args()
    if args.rounds < 1: p.error("Use at least one round")
    sys.path.insert(0,str(Path.cwd()))
    os.environ["OLLAMA_MODEL"]="qwen3:1.7b"
    from app import rag
    from app.main import app
    from fastapi.testclient import TestClient
    ev=runpy.run_path("scripts/evaluate_rag.py")
    ev["check"]()
    prompt=str(rag.RAG_PROMPT)
    if "25 days of annual leave" not in prompt:
        raise SystemExit("Restore the original one-shot RAG_PROMPT before benchmarking.")
    build=rag.build_model
    base,name=build("ollama")
    if name!="qwen3:1.7b" or getattr(base,"reasoning",None) is not False:
        raise SystemExit("Check Qwen model and reasoning=False.")
    out=Path("benchmarks/results")/datetime.now().strftime("cpu_%Y%m%d_%H%M%S")
    out.mkdir(parents=True)
    print("Results:",out,flush=True)
    rows=[]
    with TestClient(app) as client, patch.object(rag.rag_store,"save_history",return_value=None):
        for rnd in range(args.rounds):
            order=list(dict.fromkeys(args.threads))
            random.Random(817+rnd).shuffle(order)
            cases=list(ev["cases"])
            random.Random(502+rnd).shuffle(cases)
            for setting in order:
                def factory(provider):
                    model, model_name=build(provider)
                    return model.model_copy(update={"num_thread":None if setting=="auto" else int(setting)}),model_name
                with patch.object(rag,"build_model",side_effect=factory):
                    def ask(question):
                        response=client.post("/api/v1/rag/ask",json=dict(question=question,top_k=2,min_score=.35))
                        response.raise_for_status()
                        return response.json()
                    warm=ask("How often are vehicle heartbeats checked?")
                    if warm.get("model")!=name or not warm.get("model_calls"):
                        raise RuntimeError("Warm-up failed. Check retrieval and Ollama.")
                    print("Round",rnd+1,"threads",setting,flush=True)
                    for case in cases:
                        row=dict(threads=setting,round=rnd+1,case=case[0],result="ERROR",reason="",
                            wall_s="",retrieval_latency_ms="",generation_latency_ms="",model_calls="",
                            input_tokens="",output_tokens="",answer="",sources="")
                        start=time.perf_counter()
                        try:
                            r=ask(case[1])
                            row["wall_s"]=round(time.perf_counter()-start,4)
                            score=ev["score"](case,r)
                            for key in ("result","reason"): row[key]=score[key]
                            for key in ("retrieval_latency_ms","generation_latency_ms","model_calls",
                                        "input_tokens","output_tokens","answer"): row[key]=r.get(key)
                            row["sources"]=" | ".join(f"[{i}] {s['title']} #{s['chunk_index']}" for i,s in enumerate(r["sources"],1))
                        except Exception as exc:
                            row["result"]="ERROR"
                            row["reason"]=type(exc).__name__
                        rows.append(row)
                        print(row["case"],row["result"],row["wall_s"],flush=True)
                        save(out/"requests.csv",rows)
                    save(out/"cpu_comparison.csv",summary(rows))
    for result in summary(rows): print(result)
    print(out/"cpu_comparison.csv")
if __name__=="__main__": main()
