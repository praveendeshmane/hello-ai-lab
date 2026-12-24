import json,re,urllib.request
def call(path,data=None):
    req=urllib.request.Request("http://hello-ai:8000"+path,None if data is None else json.dumps(data).encode(),{"Content-Type":"application/json"})
    with urllib.request.urlopen(req,timeout=240) as r:
        return json.load(r)
def require(ok,msg):
    if not ok: raise RuntimeError(msg)
ready=call("/api/v1/rag/readiness")
require(ready.get("postgres") and ready.get("mongo"),"Databases unavailable")
title="Phase A synthetic heartbeat smoke test"
doc=call("/api/v1/rag/documents",dict(title=title,content="Aurora Fleet monitoring policy: Each vehicle sends a heartbeat every 2 minutes. If no heartbeat arrives for 12 consecutive minutes, a HEARTBEAT_MISSING alert is created."))
r=call("/api/v1/rag/ask",dict(question="How many minutes without a vehicle heartbeat trigger an alert?",top_k=2,min_score=0.35))
a=r["answer"]
require(r["model"]=="qwen3:1.7b" and r["model_calls"]==1,"Unexpected model or call count")
require(re.search(r"\b12\s+(?:consecutive\s+)?minutes?\b",a,re.I),"Wrong threshold")
refs=[int(n) for n in re.findall(r"\[(\d+)\]",a)]
require(refs and all(0<i<=len(r["sources"]) and "12 consecutive minutes" in r["sources"][i-1]["content"] for i in refs),"Check source citations")
require(r["history_saved"] and any(e["history_id"]==r["history_id"] for e in call("/api/v1/rag/history")),"History check failed")
print("PASS: pgvector, MongoDB history, embeddings, Qwen, citation and API",a)
