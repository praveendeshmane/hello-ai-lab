"""Run from repo root. No command automatically upgrades an account or grants access."""
import argparse,sys,os,json,subprocess,zipfile,hashlib,time,datetime,csv,statistics,re
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from app.phase_b.engine import client,REGION,MODEL,EMBED,Bedrock,INDEX
from app.phase_b.settings import diagnostic,estimate,RATE_KEYS
DEV=ROOT/'infra/phase-b/environments/dev'
OUT=ROOT/'benchmarks/results'
PROFILE=os.getenv('AWS_PROFILE','hello-ai')
NAME='hello-ai-phase-b-dev'
ADDRESSES={s+'.lab' for s in ['aws_dynamodb_table','aws_lambda_function','aws_cloudwatch_log_group','aws_cloudwatch_metric_alarm','aws_iam_role','aws_iam_role_policy']}
def need(test,msg):
    if not test:raise SystemExit(msg)
def tf(*args,capture=False):
    r=subprocess.run(['terraform',*args],cwd=DEV,check=True,stdout=subprocess.PIPE if capture else None)
    if capture:return r.stdout.decode('utf-8-sig')
def package():
    with zipfile.ZipFile(DEV/'runtime.zip','w') as z:
        for n in ('engine.py','settings.py','aurora.json'):
            z.writestr(zipfile.ZipInfo(n),(ROOT/'app/phase_b'/n).read_bytes(),compress_type=zipfile.ZIP_DEFLATED)
def target():
    need(os.getenv('AWS_REGION',REGION)==REGION,'Set AWS_REGION to match PHASE_B_REGION')
    estimate((0,0,0))
    account=os.getenv('HELLO_ACCOUNT','')
    need(re.fullmatch('[0-9]{12}',account),'Set HELLO_ACCOUNT to your expected 12-digit account')
    need(not any(k in os.environ for k in ['AWS_ACCESS_KEY_ID','AWS_SECRET_ACCESS_KEY','AWS_SESSION_TOKEN','AWS_WEB_IDENTITY_TOKEN_FILE']),'Use a fresh terminal with AWS_PROFILE only to avoid mixed credentials')
    who=client('sts',PROFILE).get_caller_identity()
    need(who['Account']==account,'Account mismatch')
    os.environ.update(AWS_PROFILE=PROFILE,AWS_REGION=REGION,AWS_DEFAULT_REGION=REGION,TF_VAR_account=account,TF_VAR_region=REGION,TF_VAR_model=MODEL,TF_VAR_rates=json.dumps({k:os.getenv(k,"") for k in RATE_KEYS}))
    print(account,REGION,NAME,flush=True)
    return account
def preflight():
    aws=client('bedrock',PROFILE)
    for model in (MODEL,EMBED):
        x=aws.get_foundation_model(modelIdentifier=model)['modelDetails']
        print(x['modelId'],x.get('modelLifecycle'),x.get('inferenceTypesSupported'))
        need('ON_DEMAND' in x.get('inferenceTypesSupported',[]),'Regional on-demand unavailable. Stop.')
        if hasattr(aws,'get_foundation_model_availability'):
            try:
                status=aws.get_foundation_model_availability(modelId=model)
                print({k:status.get(k) for k in ('authorizationStatus','regionAvailability','entitlementAvailability','agreementAvailability')})
            except Exception as e:print('Availability lookup failed:',diagnostic(e))
    print('Catalog only. Run probe to verify real access.')
def stamp(account):
    return OUT/('phase_b_probe_'+account+'_'+REGION+'.json')
def probe(account):
    stamp(account).unlink(missing_ok=True)
    preflight()
    need(input('Review provider terms and costs. Type PROBE for one embedding and one generation (transient retries possible): ')=='PROBE','Cancelled')
    model=Bedrock(client('bedrock-runtime',PROFILE))
    print('Testing',EMBED)
    vector,n=model.embed('Synthetic lab heartbeat')
    print('Titan dimensions',len(vector),'tokens',n)
    print('Testing',MODEL)
    answer,u,state=model.generate('Reply with the single word Hello.')
    need(state=='generated' and answer,'Model did not return usable text')
    print(MODEL,state,u,'Estimated USD',estimate((u.get('inputTokens'),u.get('outputTokens'),n)))
    OUT.mkdir(parents=True,exist_ok=True)
    stamp(account).write_text(json.dumps([MODEL,EMBED,INDEX,time.time(),os.getenv('PHASE_B_GUARDRAIL_ARN'),os.getenv('PHASE_B_GUARDRAIL_VERSION')]))
def check_plan(plan,destroy):
    changes=[x for x in plan.get('resource_changes',[]) if x['mode']=='managed' and x['change']['actions']!=['no-op']]
    actual={x['address'] for x in changes}
    need(actual<=ADDRESSES and all(x['change']['actions']==(['delete'] if destroy else ['create']) for x in changes),'Unexpected plan. Review state and changes manually.')
    for x in changes:
        obj=x['change']['before' if destroy else 'after']
        typ=x['type']
        field={'aws_lambda_function':'function_name','aws_cloudwatch_metric_alarm':'alarm_name'}.get(typ,'name')
        expected={'aws_cloudwatch_log_group':'/aws/lambda/'+NAME,'aws_cloudwatch_metric_alarm':NAME+'-errors'}.get(typ,NAME)
        need(obj.get(field)==expected,'Unexpected resource name')
    return len(changes)
def provision(action,account):
    destroy=action=='destroy'
    if not destroy:
        need(stamp(account).exists(),'Run probe before planning')
        m,e,v,t,arn,ver=json.loads(stamp(account).read_text())
        need((arn,ver)==(os.getenv("PHASE_B_GUARDRAIL_ARN"),os.getenv("PHASE_B_GUARDRAIL_VERSION")) and [m,e,v]==[MODEL,EMBED,INDEX] and 0<=time.time()-t<86400,'Repeat probe')
    for field in ('ARN','VERSION'):
        need(os.getenv('TF_VAR_guardrail_'+field.lower(),'')==os.getenv('PHASE_B_GUARDRAIL_'+field,''),'Guardrail settings must match')
    package()
    tf('init','-input=false')
    tf('validate')
    need(tf('workspace','show',capture=True).strip()=='default','Expected default workspace')
    state=DEV/'terraform.tfstate'
    if state.exists():
        for resource in json.loads(state.read_text(encoding='utf-8-sig')).get('resources',[]):
            for instance in resource.get('instances',[]):
                attrs=instance.get('attributes',{})
                arn=attrs.get('arn') or ''
                if arn.startswith('arn:aws:'):
                    parts=arn.split(':')
                    need(parts[3] in ('',REGION) and parts[4]==account,'State region/account mismatch')
    name='remove.tfplan' if destroy else 'create.tfplan'
    tf('plan','-input=false','-out='+name,*(['-destroy'] if destroy else []))
    plan=json.loads(tf('show','-json',name,capture=True))
    need(plan['variables']['account']['value']==account,'Wrong Terraform account')
    need(all(plan['variables'][k]['value']==v for k,v in [('model',MODEL),('region',REGION)]),'Unexpected model or region')
    count=check_plan(plan,destroy)
    print('Target changes:',count)
    if not count or action=='plan':return
    word='DELETE PHASE B' if destroy else 'CREATE PHASE B'
    if destroy:print('Permanently deletes the Phase B index, history, logs and listed resources.')
    need(input('Review plan. Type '+word+': ')==word,'Cancelled')
    tf('apply',name)
    if destroy:tf('state','list')
def evaluate(mode):
    os.environ['PHASE_B_MODE']=mode
    from app.phase_b.api import invoke
    need(mode=='offline' or input('Billable benchmark. Type EVAL: ')=='EVAL','Cancelled')
    def req(op,**kw):
        r=invoke(dict(op=op,**kw))
        need('error' not in r,'Request failed: '+str(r))
        return r
    seed=req('seed');print(seed)
    cases=[
      ('threshold','What is the heartbeat alert threshold?',[(1,r'\b12\s+(?:consecutive\s+)?minutes?\b')]),
      ('frequency','How often are vehicle heartbeats checked?',[(1,r'\b2\s+minutes?\b')]),
      ('support','What is the initial S1 update deadline?',[(3,r'\b15\s+minutes?\b')]),
      ('pilot','How many vehicles are in the Canary Pilot?',[(2,r'\b7\s+vehicles?\b')]),
      ('mixed','What is the heartbeat alert threshold and S1 initial update deadline?',[(1,r'\b12\s+(?:consecutive\s+)?minutes?\b'),(3,r'\b15\s+minutes?\b')]),
      ('unknown','What is the annual salary of the CEO?',[])]
    rows=[]
    for name,q,facts in cases:
        start=time.monotonic()
        r=req('ask',question=q,top_k=3 if name=='mixed' else 2)
        wall=round(time.monotonic()-start,3)
        ans=r['answer']
        refs=[int(i) for i in re.findall(r'\[(\d+)\]',ans)]
        docs=[s['document_id'] for s in r['sources']]
        cited={docs[i-1] for i in refs if 1<=i<=len(docs)}
        ok=r['status'] in ('generated','fixture') and all(1<=i<=len(docs) for i in refs)
        if facts:ok=ok and all(d in cited and re.search(pattern,ans,re.I) for d,pattern in facts)
        else:ok=ok and "don't know" in ans.lower().replace('’',"'") and not refs
        history=req('history',id=r['history_id'])['record']
        ok=ok and history and history['operation']=='ask'
        row=dict(case=name,mode=mode,result='PASS' if ok else 'REVIEW',wall_s=wall,answer=ans,sources=str(docs))
        row.update({k:r[k] for k in ('input_tokens','output_tokens','embedding_tokens','retrieval_ms','generation_ms')})
        print(name,row['result'],wall)
        rows.append(row)
    OUT.mkdir(parents=True,exist_ok=True)
    path=OUT/f'phase_b_{mode}_{time.time_ns()}.csv'
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader()
        for row in rows:
            if row['answer'].lstrip().startswith(('=','+','-','@')):row['answer']="'"+row['answer']
            w.writerow(row)
    if mode!='offline':
        counts=[sum(row[k] for row in rows) for k in ('input_tokens','output_tokens','embedding_tokens')]
        counts[2]+=seed['embedding_tokens']
        print('Input, output, embedding tokens',counts,'Estimated USD',estimate(counts))
    print('Median seconds',statistics.median(r['wall_s'] for r in rows),path)
    need(all(r['result']=='PASS' for r in rows),'Review results')
def main():
    p=argparse.ArgumentParser()
    p.add_argument('action',choices=['config','check','probe','validate','plan','deploy','destroy','serve','eval','status','smoke','logs','compare','export'])
    p.add_argument('--mode',choices=['offline','direct','lambda'],default='offline')
    a=p.parse_args();op=a.action
    if op=='config':
        print(REGION,MODEL,EMBED,'Budget estimate enabled:',estimate((0,0,0)) is not None)
        return
    if op=='validate':
        package();tf('init','-backend=false','-input=false');tf('validate');return
    if op in ('serve','eval','status','compare'):
        if a.mode!='offline':
            target();need(os.getenv('PHASE_B_LIVE')=='YES','Set PHASE_B_LIVE=YES')
        os.environ['PHASE_B_MODE']=a.mode
        if op=='serve':
            import uvicorn
            uvicorn.run('app.phase_b.api:app',host='127.0.0.1',port=8010,access_log=False)
        elif op=='eval':evaluate(a.mode)
        else:
            from app.phase_b.api import invoke
            if op=='status':
                result=invoke(dict(op='status'))
                print(result)
                need('error' not in result,'Check status')
                return
            need(a.mode!='offline' and input('Three paid chat calls. Type COMPARE: ')=='COMPARE','Cancelled')
            OUT.mkdir(parents=True,exist_ok=True)
            path=OUT/f'phase_b_chat_{time.time_ns()}.json'
            rows=[]
            for q in ['Explain Retrieval Augmented Generation in exactly three sentences.','Explain Kubernetes in exactly two sentences.','What is the difference between embeddings and vector databases? Answer in three sentences.']:
                t=time.monotonic();r=invoke(dict(op='chat',question=q))
                need(r.get('status')=='generated',str(r) if 'error' in r else 'Review guardrail')
                rows.append(dict(r,question=q,total_seconds=round(time.monotonic()-t,3)))
                path.write_text(json.dumps(rows,indent=2),encoding='utf-8')
            print('Mean and median seconds:',statistics.mean(x['total_seconds'] for x in rows),statistics.median(x['total_seconds'] for x in rows))
            print('Estimated USD',estimate((sum(x['input_tokens'] for x in rows),sum(x['output_tokens'] for x in rows),0)))
            print('Tokens:',sum(x['input_tokens'] for x in rows),sum(x['output_tokens'] for x in rows),path)
        return
    account=target()
    if op=='check':preflight()
    elif op=='probe':probe(account)
    elif op=='export':
        OUT.mkdir(parents=True,exist_ok=True)
        path=OUT/f'phase_b_export_{time.time_ns()}.json'
        pages=client('dynamodb',PROFILE).get_paginator('scan').paginate(TableName=NAME,ConsistentRead=True)
        rows=[item for page in pages for item in page['Items']]
        path.write_text(json.dumps(rows),encoding='utf-8')
        need(json.loads(path.read_text(encoding='utf-8'))==rows,'Export verification failed')
        print(len(rows),'rows',path,hashlib.sha256(path.read_bytes()).hexdigest())
    elif op=='logs':
        for item in client('logs',PROFILE).filter_log_events(logGroupName='/aws/lambda/'+NAME,limit=30)['events']:
            print(item['message'].strip())
    elif op=='smoke':
        need(input('Use deployed role for up to four embeddings and one generation. Type SMOKE: ')=='SMOKE','Cancelled')
        os.environ.update(PHASE_B_MODE='lambda',PHASE_B_LIVE='YES')
        from app.phase_b.api import invoke
        for event in [dict(op='status'),dict(op='seed'),dict(op='ask',question='What is the heartbeat alert threshold?')]:
            r=invoke(event);print({k:v for k,v in r.items() if k!='sources'})
            need('error' not in r,'Smoke failed')
        need(r['status']=='generated' and '12' in r['answer'],'Check citations and answer')
    else:provision(op,account)
if __name__=='__main__':
    try:main()
    except Exception as e:
        print('Stopped:',diagnostic(e))
        sys.exit(1)
