import os,sys,types,asyncio
from pathlib import Path
from unittest.mock import patch
import runpy
async def backend(scope,receive,send): await send(dict(status=200))
fake=types.ModuleType('app.main')
fake.app=backend
with patch.dict(sys.modules,{'app.main':fake}),patch.dict(os.environ,{'A14_ADMIN':'a'*40,'A14_READER':'r'*40}):
    g=runpy.run_path(str(Path(__file__).parent.parent/'security/guard.py'))
async def test():
    async def check(path,key,status,method='GET'):
        results=[]
        async def send(event):
            if 'status' in event: results.append(event['status'])
        await g['app'](dict(type='http',path=path,method=method,headers=[(b'x-api-key',key.encode())] if key else []),None,send)
        assert results==[status],results
    await check('/health/live','',200)
    await check('/docs','',401)
    await check('/api/v1/rag/documents','bad',401)
    await check('/api/v1/rag/documents','r'*40,403,'POST')
    await check('/api/v1/rag/history','r'*40,403)
    await check('/docs','a'*40,200)
    for _ in range(30): await check('/api/v1/rag/ask','r'*40,200,'POST')
    await check('/api/v1/rag/ask','r'*40,429,'POST')
    assert g['limit']('test',0) and g['limit']('test',61) and len(g['windows']['test'])==1
    print('Guard tests passed')
asyncio.run(test())
