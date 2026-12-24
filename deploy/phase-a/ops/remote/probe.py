import json, subprocess, base64, urllib.request, urllib.error, time, statistics, re, sys
secret=json.loads(subprocess.check_output(['k3s','kubectl','-n','hello-ai-a','get','secret','phase-keys','-o','json']))['data']
def call(path,role=None,body=None,expected=200):
    headers={'Content-Type':'application/json'}
    if role: headers['X-API-Key']=base64.b64decode(secret[role]).decode() if role in secret else 'invalid'
    req=urllib.request.Request('http://127.0.0.1:18080'+path,None if body is None else json.dumps(body).encode(),headers)
    try:
        with urllib.request.urlopen(req,timeout=180) as f: code,data=f.status,f.read()
    except urllib.error.HTTPError as e: code,data=e.code,None
    if code!=expected: raise RuntimeError(f'{path} returned {code}, expected {expected}')
    if data: return json.loads(data)
if sys.argv[1]=='security':
    for path in ['/docs','/openapi.json','/api/v1/rag/history','/api/v1/runtime']:
        call(path,expected=401)
    call('/api/v1/runtime','bad',expected=401)
    call('/api/v1/rag/documents','reader',{},403)
    call('/api/v1/rag/history','reader',expected=403)
    call('/api/v1/rag/documents','reader')
    call('/api/v1/runtime','admin')
    call('/api/v1/rag/ask',None,{},401)
    print('PASS authentication, authorization, protected docs and database read')
else:
    times=[]
    for q,n in [('What is the heartbeat alert threshold?',12),('How often are heartbeats checked?',2),('What is the S1 initial update deadline?',15)]*2:
        t=time.monotonic()
        r=call('/api/v1/rag/ask','reader',dict(question=q,top_k=2,min_score=.35))
        elapsed=round(time.monotonic()-t,3)
        times.append(elapsed)
        pat=rf'\b{n}\s+(?:consecutive\s+)?minutes?\b'
        refs=[int(x) for x in re.findall(r'\[(\d+)\]',r['answer'])]
        ok=bool(r['history_saved'] and r['model_calls']==1 and re.search(pat,r['answer'],re.I) and refs and all(0<i<=len(r['sources']) and re.search(pat,r['sources'][i-1]['content'],re.I) for i in refs))
        print(json.dumps(dict(seconds=elapsed,expected_minutes=n,check='PASS' if ok else 'REVIEW',generation_ms=r['generation_latency_ms'],retrieval_ms=r['retrieval_latency_ms'])),flush=True)
    print(json.dumps(dict(median_s=statistics.median(times),max_s=max(times),under5=sum(t<5 for t in times))))
