"""Separate FastAPI entrypoint preserves the existing Phase A API."""
import json,os
from .settings import diagnostic,MODEL
from fastapi import FastAPI,HTTPException
from pydantic import BaseModel,Field
from .engine import Lab,Store,Bedrock,client,safe,REGION
from .offline import Fixture
MODE=os.getenv('PHASE_B_MODE','offline')
NAME='hello-ai-phase-b-dev'
class Query(BaseModel):
    question:str=Field(min_length=1,max_length=600)
    top_k:int=Field(default=2,ge=1,le=3)
app=FastAPI(title='Hello AI | Bedrock lab',version='2.0.0-dev')
def build(mode):
    if mode=='offline':
        lab=Lab(Fixture(),Store(),mode)
    else:
        if mode not in ('direct','lambda') or os.environ.get('PHASE_B_LIVE')!='YES':raise RuntimeError('Live mode requires explicit opt-in')
        profile=os.environ.get('AWS_PROFILE','hello-ai')
        account=client('sts',profile).get_caller_identity()['Account']
        if account!=os.environ.get('HELLO_ACCOUNT'):raise RuntimeError('Account mismatch')
        if mode=='lambda':
            fn=client('lambda',profile)
            def remote(e):
                result=fn.invoke(FunctionName=f'arn:aws:lambda:{REGION}:{account}:function:{NAME}',Payload=json.dumps(e).encode())
                if result.get('FunctionError'):return dict(error='lambda_failed')
                data=json.loads(result['Payload'].read())
                if data.get('model',MODEL)!=MODEL or data.get('region',REGION)!=REGION:
                    return dict(error='deployment_configuration_mismatch')
                return data
            return remote
        lab=Lab(Bedrock(client('bedrock-runtime',profile)),Store(),mode)
    return lambda e:safe(lab,e)
invoke=build(MODE)
def call(op,**kw):
    try:r=invoke(dict(op=op,**kw))
    except Exception as e:raise HTTPException(503,diagnostic(e)) from None
    if 'error' in r:raise HTTPException({'seed_required':409,'invalid_input_or_configuration':422}.get(r['error'],503),r)
    return r
@app.get('/health/live')
def health():return dict(mode=MODE,alive=True)
@app.get('/api/v1/bedrock/status')
def status():return call('status')
@app.post('/api/v1/bedrock/seed')
def seed():return call('seed')
@app.post('/api/v1/bedrock/search')
def search(q:Query):return call('search',**q.model_dump())
@app.post('/api/v1/bedrock/ask')
def ask(q:Query):return call('ask',**q.model_dump())
@app.post('/api/v1/bedrock/chat')
def chat(q:Query):return call('chat',**q.model_dump())
@app.get('/api/v1/bedrock/history/{uid}')
def history(uid:str):return call('history',id=uid)
