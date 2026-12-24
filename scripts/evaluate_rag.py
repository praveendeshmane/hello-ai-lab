"""Offline scoring and local HTTP evaluation for the Aurora training corpus."""
import argparse, csv, json, re, statistics, time
from pathlib import Path
from urllib.request import Request, urlopen
from datetime import datetime

M = "Aurora Fleet Monitoring Policy"
S = "Aurora Support Policy"
facts = {2:(M,"check|frequen|every"),12:(M,"heartbeat|threshold|alert"),
         20:(M,"acknowledg"),15:(S,"update|initial|support")}
cases = [
 ("Threshold","What is the heartbeat alert threshold?",[12],False),
 ("Frequency","How often are heartbeats checked?",[2],False),
 ("S1","What is the S1 initial update deadline?",[15],False),
 ("Three facts","What is the heartbeat checking frequency, missing heartbeat alert threshold, and engineer acknowledgement deadline?",[2,12,20],False),
 ("Two policies","What is the missing vehicle heartbeat alert threshold and when must the initial S1 support update be sent?",[12,15],False),
 ("Unknown","What is the annual salary of the Aurora Fleet CEO?",[],True),
 ("Salary","What is the heartbeat alert threshold and what is the CEO's annual salary?",[12],True),
 ("Residence","How often are heartbeats checked and where does the CEO live?",[2],True),
 ("Revenue","What is the S1 initial update deadline and what is the company's annual revenue?",[15],True)]
ref = re.compile(r"\[(\d+)\]")
minutes = re.compile(r"\b(\d+)\s+(?:consecutive\s+)?min(?:ute)?s?\b",re.I)
def supports(n,s):
    return (s.get("title")==facts[n][0] and s.get("chunk_index")==0
            and str(n) in minutes.findall(s.get("content","")))
def score(case,r):
    _,_,expected,unknown = case
    sources=r["sources"]
    lines=[s.strip() for s in r["answer"].replace("*","").splitlines()
           if s.strip() and not s.strip().endswith("?")]
    found=set(); cited=set(); errors=[]; refused=False
    for line in lines:
        for part in re.split(r"(?<=[.!;])\s+(?!\[)",line):
            ids=[int(x) for x in ref.findall(part)]
            nums=[int(x) for x in minutes.findall(part)]
            if re.fullmatch(r"I don['’]t know based on the provided documents\.?",part,re.I):
                refused=True
                continue
            if not nums or any(n not in expected for n in nums):
                errors.append("unexpected wording or fact")
                continue
            for n in nums:
                if not re.search(facts[n][1],part,re.I):
                    errors.append("check claim wording")
                    continue
                found.add(n)
                if ids and all(1<=i<=len(sources) and supports(n,sources[i-1]) for i in ids):
                    cited.add(n)
                else:
                    errors.append("missing or mismatched citation")
    if refused!=unknown: errors.append("check refusal")
    if set(expected)!=found: errors.append("missing fact")
    hits=sum(any(supports(n,s) for s in sources) for n in expected)
    return dict(result="REVIEW" if errors else "PASS",reason=" / ".join(sorted(set(errors))),
                expected=len(expected),retrieved=hits,answered=len(found),cited=len(cited))
def check():
    a=dict(title=M,chunk_index=0,content="Every 2 minutes. 12 consecutive minutes.")
    b=dict(title=S,chunk_index=0,content="Within 15 minutes.")
    def test(i,answer,ok):
        assert (score(cases[i],dict(answer=answer,sources=[a,b]))["result"]=="PASS")==ok
    test(7,"How often are heartbeats checked?\nHeartbeats are checked every 2 minutes [1].\n\nWhere does the CEO live?\nI don't know based on the provided documents.",True)
    test(7,"I don't know based on the provided documents.",False)
    test(4,"Alert threshold is 12 minutes [1]. Initial update within 15 minutes [2].",True)
    test(4,"Alert threshold is 12 minutes [2]. Initial update within 15 minutes [1].",False)
    test(0,"Threshold is 12 minutes [0].",False)
    test(0,"Threshold is 12 minutes.",False)
    test(5,"I don't know based on the provided documents.",True)
    print("7 offline checks passed")
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--self-test",action="store_true")
    p.add_argument("--top-k",type=int,choices=range(1,6),default=3)
    p.add_argument("--repeat",type=int,default=1)
    args=p.parse_args()
    if args.self_test: return check()
    if args.repeat<1: p.error("repeat must be positive")
    out=Path("benchmarks/results"); out.mkdir(parents=True,exist_ok=True)
    base=out/datetime.now().strftime("aurora_%Y%m%d_%H%M%S_%f")
    rows=[]
    for run in range(args.repeat):
        for case in cases:
            name,q,expected,_=case
            row=dict(run=run+1,case=name,question=q,top_k=args.top_k,result="ERROR",
                     reason="",expected=len(expected),retrieved=0,answered=0,cited=0)
            payload=json.dumps(dict(question=q,top_k=args.top_k,min_score=0.35)).encode()
            start=time.perf_counter()
            try:
                req=Request("http://127.0.0.1:8000/api/v1/rag/ask",payload,{"Content-Type":"application/json"})
                with urlopen(req,timeout=120) as response: r=json.load(response)
                row["wall_s"]=round(time.perf_counter()-start,3)
                row.update(score(case,r))
                row.update({k:r.get(k) for k in ("answer","model","model_calls","retrieval_latency_ms","generation_latency_ms","input_tokens","output_tokens","history_saved")})
                row["sources"]=" | ".join(f"[{i}] {s['title']} #{s['chunk_index']}" for i,s in enumerate(r["sources"],1))
            except Exception as e:
                row.update(result="ERROR",reason=type(e).__name__+" "+str(getattr(e,"code","")))
            rows.append(row)
            print(name,row["result"],row["reason"],row.get("wall_s",""),flush=True)
    with base.with_suffix(".csv").open("w",newline="",encoding="utf-8-sig") as f:
        w=csv.DictWriter(f,fieldnames=list(dict.fromkeys(k for r in rows for k in r)))
        w.writeheader(); w.writerows(rows)
    times=[r["wall_s"] for r in rows if r["result"]!="ERROR"]
    summary={k:sum(r["result"]==k for r in rows) for k in ("PASS","REVIEW","ERROR")}
    summary.update({k:sum(r[k] for r in rows) for k in ("expected","retrieved","answered","cited")})
    summary["median_wall_seconds"]=statistics.median(times) if times else None
    summary["under_5s"]=sum(t<5 for t in times)
    base.with_suffix(".json").write_text(json.dumps(summary,indent=2),encoding="utf-8")
    print(summary,base)
if __name__=="__main__": main()
