"""Run on the node through loopback. Never log API keys or chat content."""
import subprocess,json,base64,urllib.request,urllib.error,sys,re,time
def k(*args):
    return subprocess.check_output(['k3s','kubectl','-n','hello-ai-a',*args])
def secret(name,key):
    return base64.b64decode(json.loads(k('get','secret',name,'-o','json'))['data'][key]).decode()
keys={'reader':secret('phase-keys','reader'),'admin':secret('phase-keys','admin')}
def call(route,body=None,role='admin',code=200,headers=None):
    h={'Content-Type':'application/json',**(headers or {})}
    if role:h['X-API-Key']=keys[role]
    req=urllib.request.Request('http://127.0.0.1:18080'+route,None if body is None else json.dumps(body).encode(),h)
    try:
        with urllib.request.urlopen(req,timeout=480) as r:status,data=r.status,r.read()
    except urllib.error.HTTPError as e:status,data=e.code,b''
    if status!=code:raise RuntimeError(f'{route} HTTP {status}, expected {code}')
    if data and route!='/metrics':return json.loads(data)
    return data
def need(cond,text):
    if not cond:raise RuntimeError(text)
def main():
    if 'paid' in sys.argv:
        r=call('/api/v1/ai/chat',dict(provider='openai',mode='zero_shot',question='Say hello in English.'))
        need(r['provider']=='openai' and r['answer'],'OpenAI failed')
        print('PASS OpenAI',r['model']);return
    call('/docs',role=None,code=401)
    call('/api/v1/rag/history',role='reader',code=403)
    call('/api/v1/rag/documents',role=None,code=401)
    basic=base64.b64encode(('docs:'+secret('ext-docs','password')).encode()).decode()
    schema=call('/openapi.json',role=None,headers={'Authorization':'Basic '+basic})
    need('ApiKey' in schema['components']['securitySchemes'],'Swagger authorization')
    need(b'hello_ai_http' in call('/metrics',role=None,headers={'Authorization':'Bearer '+secret('ext-metrics','token')}),'metrics')
    print('PASS security, Swagger and metrics')
    docs=json.load(open('documents.json'))
    existing={x['title'] for x in call('/api/v1/rag/documents')}
    for doc in docs:
        if doc['title'] not in existing:call('/api/v1/rag/documents',doc)
    print('PASS document setup')
    tests=[]
    def test(name,path,body,validate):
        t=time.monotonic()
        try:
            r=call('/api/v1/'+path,body)
            status='PASS' if validate(r) else 'REVIEW'
            extra={x:r[x] for x in ['model_calls','tool_calls','retrieval_latency_ms','generation_latency_ms','input_tokens','output_tokens'] if x in r}
        except Exception as e:
            status='ERROR';extra={'exception':type(e).__name__}
        row=dict(case=name,result=status,seconds=round(time.monotonic()-t,3),**extra)
        print(json.dumps(row),flush=True);tests.append(row)
    for mode,q in [('zero_shot','Name the capital of Japan.'),('few_shot','The customer wants a new export feature.'),('chain','Testing found two defects. The release is Friday.')]:
        test(mode,'ai/chat',dict(provider='ollama',mode=mode,question=q),lambda r:r['provider']=='ollama' and bool(r['answer']) and (('tokyo' in r['answer'].lower()) if mode=='zero_shot' else ('REQUEST' in r['answer'].upper()) if mode=='few_shot' else r['model_calls']==2 and bool(r.get('intermediate'))))
    body=dict(question='What is the missing heartbeat alert threshold?',top_k=3,min_score=.35)
    def fact(x):return re.search(r'\b12\s+(?:consecutive\s+)?minutes?\b',x,re.I)
    for route in ['rag/search','lab/retrieval/llamaindex']:
        test(route,route,body,lambda r:any(fact(s['content']) for s in r['sources']))
    def cited(r):
        refs=[int(i) for i in re.findall(r'\[(\d+)\]',r['answer'])]
        return fact(r['answer']) and refs and all(0<i<=len(r['sources']) and fact(r['sources'][i-1]['content']) for i in refs)
    for variant in ['standard','evidence_only']:
        test(variant,'lab/prompt',dict(**body,prompt_variant=variant),cited)
    for tool,q in [('list_policies','Use list_policies to list the available policies.'),('search_knowledge','Use search_knowledge. What is the missing heartbeat alert threshold?')]:
        test(tool,'lab/agent',dict(question=q),lambda r:r['status']=='completed' and tool in r['tool_calls'] and (tool=='list_policies' or (r['sources'] and fact(r['answer']))))
    test('cross-policy','rag/ask',dict(body,question='What is the missing heartbeat alert threshold and when is the initial S1 support update due?'),lambda r:fact(r['answer']) and '15' in r['answer'] and r['model_calls']==1 and r['history_saved'])
    test('unknown','rag/ask',dict(body,question='What is the CEO salary?'),lambda r:"don't know" in r['answer'].lower().replace('’',"'"))
    json.dump(tests,open('/var/lib/hello-extended/results.json','w'),indent=2)
    print('Checks',len(tests),'passed',sum(t['result']=='PASS' for t in tests),'Review results.json before acceptance.')
if __name__=='__main__':main()
