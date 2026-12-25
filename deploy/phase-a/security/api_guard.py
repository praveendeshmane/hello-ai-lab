import os, hmac, time, collections, base64
from starlette.responses import JSONResponse
from app.config import configure
configure()
from app.main import app as backend
original=backend.openapi
def schema():
    doc=original()
    doc.setdefault('components',{}).setdefault('securitySchemes',{})['ApiKey']={'type':'apiKey','in':'header','name':'X-API-Key'}
    doc['security']=[{'ApiKey':[]}]
    return doc
backend.openapi=schema
keys={k:os.environ['EXT_'+k.upper()].encode() for k in ('admin','reader','metrics','docs')}
if min(map(len,keys.values()))<32 or len(set(keys.values()))!=4:raise RuntimeError('Invalid service keys')
windows=collections.defaultdict(collections.deque)
public={'/health/live','/health/ready','/api/v1/rag/readiness'}
reader={('GET','/api/v1/rag/documents'),('POST','/api/v1/rag/search'),('POST','/api/v1/rag/ask')}
def match(scope,name,value):
    items=[v for k,v in scope['headers'] if k.lower()==name]
    return len(items)==1 and hmac.compare_digest(items[0],value)
def limit(role,now):
    q=windows[role]
    while q and q[0]<=now-60:q.popleft()
    if len(q)>=30:return False
    q.append(now)
    return True
async def app(scope,receive,send):
    if scope['type']=='websocket':return await send({'type':'websocket.close','code':1008})
    if scope['type']!='http':return await backend(scope,receive,send)
    path,method=scope['path'],scope['method']
    role=next((r for r in ['reader','admin'] if match(scope,b'x-api-key',keys[r])),None)
    headers={}
    if method=='GET' and path in public:status=0
    elif method=='GET' and path=='/metrics' and match(scope,b'authorization',b'Bearer '+keys['metrics']):status=0
    elif method=='GET' and path in ('/docs','/redoc','/openapi.json') and not role:
        status=0 if match(scope,b'authorization',b'Basic '+base64.b64encode(b'docs:'+keys['docs'])) else 401
        headers={'WWW-Authenticate':'Basic realm="Hello AI docs"'}
    elif not role:status=401
    elif role=='reader' and (method,path) not in reader:status=403
    else:status=0 if limit(role,time.monotonic()) else 429
    if status:return await JSONResponse({'detail':'Rate limited' if status==429 else 'Access denied'},status,headers)(scope,receive,send)
    return await backend(scope,receive,send)
