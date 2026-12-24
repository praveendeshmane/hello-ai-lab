"""Phase A13. Run from the project root with the SSM tunnel open."""
import csv, json, re, statistics, time, urllib.request
from pathlib import Path
from datetime import datetime
DOCS = {'Aurora Fleet Monitoring Policy': 'Aurora Fleet Demo is a fictional training company, not a real operational system.\n\nFleet monitoring policy: The telemetry platform checks each vehicle heartbeat every 2 minutes. If no heartbeat arrives for 12 consecutive minutes, the system creates a HEARTBEAT_MISSING alert. The on-call engineer must acknowledge the alert within 20 minutes. The engineer should inspect device connectivity and recent gateway logs before escalating.\n\nEvery alert records the vehicle reference, event category, last heartbeat timestamp, and current investigation status. All times in the lab are treated as UTC. The customer-facing status report should state impact and next planned update without assuming the root cause.\n\nThis policy is invented solely for the Hello AI RAG lab.\n', 'Aurora Release Policy': 'Aurora Fleet Demo fictional release policy.\n\nAll API releases require automated unit tests and a staging smoke test. Deployments are normally scheduled for Tuesday between 10:00 and 12:00 JST. If a smoke test fails, the release owner must stop the rollout and assess whether rollback is required. Production deployment requires recorded approval from the release owner.\n\nFor the educational lab, the fictional Canary Pilot covers exactly 7 vehicles. The pilot remains under observation for 45 minutes before the release owner decides whether to expand the rollout. These numbers are sample data only, not recommendations for real production systems.\n', 'Aurora Support Policy': 'Aurora Fleet Demo fictional support guide.\n\nSeverity S1 means the simulated service is unavailable. The support team sends an initial status update within 15 minutes. The next update is due every 30 minutes while investigation continues. If the recovery time is unknown, the message must explicitly say that the estimated recovery time is not yet available.\n\nSeverity S2 means a partial functional degradation with an available workaround. The fictional support lead assigns an incident owner and tracks outstanding actions. The support team should distinguish observed symptoms from unconfirmed root causes. These practices and deadlines are invented teaching examples.\n'}
CASES = [('Threshold', 'What is the heartbeat alert threshold?'), ('Frequency', 'How often are heartbeats checked?'), ('S1', 'What is the S1 initial update deadline?'), ('Three facts', 'What is the heartbeat checking frequency, missing heartbeat alert threshold, and engineer acknowledgement deadline?'), ('Two policies', 'What is the missing vehicle heartbeat alert threshold and when must the initial S1 support update be sent?'), ('Unknown', 'What is the annual salary of the Aurora Fleet CEO?'), ('Salary', "What is the heartbeat alert threshold and what is the CEO's annual salary?"), ('Residence', 'How often are heartbeats checked and where does the CEO live?'), ('Revenue', "What is the S1 initial update deadline and what is the company's annual revenue?")]
FACTS = [[12],[2],[15],[2,12,20],[12,15],[],[12],[2],[15]]
EMB = 'nomic-embed-text:v1.5'
def api(path, body=None):
    req=urllib.request.Request('http://127.0.0.1:18080/api/v1/'+path,
        None if body is None else json.dumps(body).encode(),{'Content-Type':'application/json'})
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req,timeout=240) as resp:
        return json.load(resp)

def check(i,r):
    a=r['answer'].lower().replace('’',"'").replace('*','')
    sources=r['sources']
    errors=[]
    if r['status']!='generated' or r.get('model')!='qwen3:1.7b' or r.get('embedding_model')!=EMB or r['model_calls']<1:
        errors.append('generation/model')
    # Bind a citation-only attribution to a single preceding time claim.
    def join_reference(m):
        if len(re.findall(r'\b\d+\s+(?:consecutive\s+)?minutes?\b',m[1]))!=1 or '[' in m[1]:
            return m[0]
        return m[1]+' '+m[2]+'.'
    a=re.sub(r'([^.!?;\n]+)\.\s+this (?:information|answer) is (?:supported by|stated in) (?:the )?(?:excerpts?|sources?)\s*(\[\d+\])\s*\.',join_reference,a)
    # Attach a standalone reference to the preceding sentence.
    a=re.sub(r'[.]\s+(\[\d+\])',r' \1.',a)
    sentences=re.split(r'[.?!\n;]+',a)
    for n in FACTS[i]:
        pat=rf'\b{n}\s+(?:consecutive\s+)?minutes?\b'
        def supports(s):
            content=s['content'].lower()
            return re.search(pat,content) and ('s1' if n==15 else 'heartbeat') in content
        if not any(map(supports,sources)): errors.append(f'retrieval {n}')
        lines=[x for x in sentences if re.search(pat,x)]
        if not lines: errors.append(f'answer {n}')
        elif not any(1<=j<=len(sources) and supports(sources[j-1]) for x in lines
                     for j in map(int,re.findall(r'\[(\d+)\]',x))):
            errors.append(f'citation {n}')
    if any(not 1<=int(j)<=len(sources) for j in re.findall(r'\[(\d+)\]',a)): errors.append('invalid reference')
    if i>=5:
        tail=a.rsplit('?',1)[-1].strip()
        if not re.search(r"don't know|not (?:available|provided|specified|mentioned)|no information",tail):
            errors.append('abstention')
        if i==5 and not re.fullmatch(r"i don't know based on the provided documents\.?",tail):
            errors.append('check unknown answer')
        if i>5 and re.search(r'\d',re.sub(r'\[\d+\]|\b(?:2|12|15) (?:consecutive )?minutes?|s1','',tail)):
            errors.append('unexpected number')
    return errors

def main():
    runtime=api('runtime')
    if not runtime['instance'].startswith('hello-ai-'): raise RuntimeError('Check SSM target')
    ready=api('rag/readiness')
    if not (ready['postgres'] and ready['mongo']): raise RuntimeError(ready)
    print(runtime,ready)
    existing={x['title'] for x in api('rag/documents')}
    for title,content in DOCS.items():
        if title not in existing:
            api('rag/documents',dict(title=title,content=content))
            print('Added',title)
        else: print('Reusing',title)
    stored={x['title']:x['chunk_count'] for x in api('rag/documents')}
    for title,q in zip(DOCS,['How often are vehicle heartbeats checked?', 'How many vehicles are in the Canary Pilot?', 'When is the initial S1 support update due?']):
        s=api('rag/search',dict(question=q,top_k=5,min_score=.35))
        if not stored.get(title) or s.get('embedding_model')!=EMB or not any(x['title']==title for x in s['sources']):
            raise RuntimeError('Verify chunks/search for '+title)
        print('Search OK',title)
    folder=Path('benchmarks/results')
    folder.mkdir(parents=True,exist_ok=True)
    base=folder/('a13_'+datetime.now().strftime('%Y%m%d_%H%M%S'))
    rows=[]
    for i,(case,q) in enumerate(CASES):
        row=dict(case=case,question=q,result='ERROR',reason='',wall_s=None,answer='',sources='',history_verified=False)
        try:
            start=time.perf_counter()
            r=api('rag/ask',dict(question=q,top_k=2,min_score=.35))
            row['wall_s']=round(time.perf_counter()-start,3)
            row.update({k:v for k,v in r.items() if k not in ('sources','history_id')})
            row['sources']=' | '.join(f"[{j}] {x['title']} chunk {x.get('chunk_index')}" for j,x in enumerate(r['sources'],1))
            errors=check(i,r)
            row['history_verified']=bool(r['history_saved'] and r.get('history_id') and any(
                h.get('history_id')==r['history_id'] for h in api('rag/history')))
            if not row['history_verified']: errors.append('history')
            row.update(result='REVIEW' if errors else 'PASS',reason=', '.join(errors))
        except Exception as exc:
            row['reason']=str(exc)
        print(case,row['result'],row['wall_s'],row['reason'],flush=True)
        rows.append(row)
        with base.with_suffix('.csv').open('w',newline='',encoding='utf-8-sig') as f:
            w=csv.DictWriter(f,fieldnames=list(dict.fromkeys(k for x in rows for k in x)))
            w.writeheader()
            w.writerows(rows)
    times=[x['wall_s'] for x in rows if x['wall_s'] is not None]
    summary={k:sum(x['result']==k for x in rows) for k in ['PASS','REVIEW','ERROR']}
    summary.update(median_wall_seconds=statistics.median(times) if times else None,
        under_5s=sum(t<5 for t in times),history_verified=sum(x['history_verified'] for x in rows),
        single_call=sum(x.get('model_calls')==1 for x in rows),local_reference_median_s=3.274,
        local_reference_runs=27,aws_cases=len(rows),runtime=runtime)
    out=json.dumps(summary,indent=2)
    base.with_suffix('.json').write_text(out,encoding='utf8')
    print(base,out,sep='\n')
    if summary['PASS']!=9: raise SystemExit(1)
if __name__=='__main__': main()
