"""Hello AI P5.4. Run from the repository root. No application edits."""
import argparse, csv, math, runpy, sys, time, random
from pathlib import Path
from statistics import median
from datetime import datetime
from unittest.mock import patch

def write(path,rows):
    with path.open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

def summarize(rows):
    baseline={(r["round"],r["case"]):r for r in rows if r["ctx"]==4096}
    result=[]
    for ctx in (4096,2048,1024):
        group=[r for r in rows if r["ctx"]==ctx]
        times=sorted(r["wall_s"] for r in group if r["result"]!="ERROR")
        for r in group:
            ref=baseline.get((r["round"],r["case"]))
            if not ref or not ref["part_tokens"] or not r["part_tokens"] or "?" in r["part_tokens"]+ref["part_tokens"]:
                r["input_check"]="unknown"
            elif r["part_tokens"]!=ref["part_tokens"]:
                r["input_check"]="changed"
            else:
                r["input_check"]="same"
        result.append(dict(ctx=ctx,tests=len(group),passed=sum(r["result"]=="PASS" for r in group),
            review=sum(r["result"]=="REVIEW" for r in group),errors=len(group)-len(times),
            input_flags=sum(r["input_check"]!="same" for r in group),
            budget_flags=sum(r["budget_flag"] for r in group),
            median_s=round(median(times),3) if times else "",
            p95_s=times[math.ceil(.95*len(times))-1] if times else "",
            under5_pct=round(100*sum(t<5 for t in times)/len(group),2) if group else ""))
    return result

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rounds",type=int,default=3)
    args=parser.parse_args()
    if args.rounds<1: parser.error("Use at least one round")
    sys.path.insert(0,str(Path.cwd()))
    from app import rag
    from app.main import app
    from fastapi.testclient import TestClient
    ev=runpy.run_path("scripts/evaluate_rag.py")
    ev["check"]()
    build=rag.build_model
    original=rag._answer_part
    model,name=build("ollama")
    print("Model",name,"threads",model.num_thread,"reasoning",model.reasoning,"limit",model.num_predict)
    if (name,model.num_thread,model.reasoning,model.num_predict)!=("qwen3:1.7b",8,False,256):
        raise SystemExit("Expected qwen3:1.7b, 8 threads, reasoning=False, num_predict=256.")
    if "25 days of annual leave" not in str(rag.RAG_PROMPT):
        raise SystemExit("Restore the original one-shot prompt first.")
    out=Path("benchmarks/results")/datetime.now().strftime("context_%Y%m%d_%H%M%S")
    out.mkdir(parents=True)
    print(out,flush=True)
    rows=[]
    with TestClient(app) as client, patch.object(rag.rag_store,"save_history",return_value=None):
        def ask(q):
            resp=client.post("/api/v1/rag/ask",json=dict(question=q,top_k=2,min_score=.35))
            resp.raise_for_status()
            return resp.json()
        for rnd in range(args.rounds):
            order=[4096,2048,1024]
            i=rnd%3
            cases=list(ev["cases"])
            random.Random(502+rnd).shuffle(cases)
            for ctx in order[i:]+order[:i]:
                def factory(provider):
                    m,n=build(provider)
                    return m.model_copy(update={"num_ctx":ctx}),n
                tokens=[]
                def capture(*a,**kw):
                    result=original(*a,**kw)
                    if result[3]: tokens.append(result[5].get("input_tokens"))
                    return result
                with patch.object(rag,"build_model",side_effect=factory),patch.object(rag,"_answer_part",side_effect=capture):
                    print("Round",rnd+1,"context",ctx,flush=True)
                    warm=ask("How often are vehicle heartbeats checked?")
                    if warm.get("model")!=name or not warm.get("model_calls"):
                        raise RuntimeError("Warm-up failed. Check retrieval and Ollama.")
                    for case in cases:
                        tokens.clear()
                        row=dict(ctx=ctx,round=rnd+1,case=case[0],result="ERROR",reason="",wall_s="",
                            part_tokens="",input_check="",budget_flag=False,model_calls="",output_tokens="",
                            retrieval_latency_ms="",generation_latency_ms="",answer="",sources="")
                        start=time.perf_counter()
                        try:
                            r=ask(case[1])
                            row["wall_s"]=round(time.perf_counter()-start,4)
                            score=ev["score"](case,r)
                            for field in ("result","reason"): row[field]=score[field]
                            for field in ("model_calls","output_tokens","retrieval_latency_ms","generation_latency_ms","answer"):
                                row[field]=r.get(field)
                            row["sources"]=" | ".join(f"[{i}] {s['title']} #{s['chunk_index']}" for i,s in enumerate(r["sources"],1))
                            row["part_tokens"]="|".join(str(t or "?") for t in tokens)
                            row["budget_flag"]=any(t and t+256>ctx for t in tokens)
                        except Exception as exc:
                            row.update(result="ERROR",reason=type(exc).__name__)
                        rows.append(row)
                        print(case[0],row["result"],row["wall_s"],flush=True)
                    write(out/"requests.csv",rows)
            summary=summarize(rows)
            write(out/"context_comparison.csv",summary)
            write(out/"requests.csv",rows)
    for item in summary: print(item)
    print(out/"context_comparison.csv")
if __name__=="__main__": main()
