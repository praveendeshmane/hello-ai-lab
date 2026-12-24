import os, hmac, time, collections
from starlette.responses import JSONResponse
from app.main import app as backend

keys = {role: os.environ['A14_'+role.upper()].encode() for role in ('reader','admin')}
if min(map(len,keys.values())) < 32 or len(set(keys.values())) != 2:
    raise RuntimeError('Invalid key configuration')
windows = collections.defaultdict(collections.deque)
public = {'/health/live','/health/ready','/api/v1/rag/readiness'}
reader = {('GET','/api/v1/rag/documents'),('POST','/api/v1/rag/search'),('POST','/api/v1/rag/ask')}
def limit(role,now):
    q=windows[role]
    while q and q[0]<=now-60: q.popleft()
    if len(q)>=30: return False
    q.append(now)
    return True

async def app(scope,receive,send):
    if scope['type']=='websocket':
        return await send({'type':'websocket.close','code':1008})
    if scope['type']!='http': return await backend(scope,receive,send)
    path,method=scope['path'],scope['method']
    if method=='GET' and path in public: return await backend(scope,receive,send)
    values=[v for k,v in scope['headers'] if k.lower()==b'x-api-key']
    role=next((r for r,k in keys.items() if len(values)==1 and hmac.compare_digest(values[0],k)),None)
    status=401 if not role else 403 if role=='reader' and (method,path) not in reader else 429 if not limit(role,time.monotonic()) else 0
    if status:
        return await JSONResponse({'detail':'Rate limited' if status==429 else 'Access denied'},status)(scope,receive,send)
    await backend(scope,receive,send)
