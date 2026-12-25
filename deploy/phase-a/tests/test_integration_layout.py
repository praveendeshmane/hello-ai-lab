import unittest,sys,types,tarfile,io,json,runpy,contextlib,os
from unittest.mock import patch
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'ops'))
from cloud import payload,yaml
sys.path.insert(0,os.getcwd())
from app.config import configure
class Test(unittest.TestCase):
    def test_invalid(self):
        for values in [dict(OLLAMA_NUM_THREAD='0'),dict(ENABLE_OPENAI='true'),dict(KUBERNETES_SERVICE_HOST='k')]:
            with self.assertRaises(ValueError):configure(values)
    def test_config(self):
        self.assertEqual(configure({})['ENABLE_OPENAI'],'false')
    def test_bundle(self):
        with tarfile.open(fileobj=io.BytesIO(payload('sample'))) as tar:
            self.assertTrue({'guard.py','monitor.py','verify.py','tls.yaml','features.sh','hpa.yaml','setup.sh'} <= set(tar.getnames()))
            for f in tar:
                if f.name.endswith('.yaml'):list(yaml.safe_load_all(tar.extractfile(f)))
            cm,d,s=list(yaml.safe_load_all(tar.extractfile('api.yaml')))
            self.assertEqual(cm['data']['OLLAMA_NUM_THREAD'],'2')
            self.assertNotIn('OPENAI_API_KEY',cm['data'])
            self.assertEqual(d['spec']['template']['spec']['containers'][0]['image'],'sample')
            self.assertNotIn(b'disable metrics-server',tar.extractfile('node.sh').read())
            self.assertEqual(len(json.load(tar.extractfile('documents.json'))),3)
    def test_monitor(self):
        buf=io.StringIO()
        with contextlib.redirect_stdout(buf):runpy.run_path('deploy/phase-a/monitoring/monitor.py')
        docs=json.loads(buf.getvalue())['items']
        self.assertEqual(sum(x['kind']=='Deployment' for x in docs),2)
    def test_access(self):
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        env={'EXT_'+k:k*12 for k in ['ADMIN','READER','DOCS','METRICS']}
        with patch.dict(os.environ,env,clear=True),patch.dict(sys.modules,{'app.main':types.SimpleNamespace(app=FastAPI())}):
            client=TestClient(runpy.run_path('deploy/phase-a/security/api_guard.py')['app'])
            self.assertEqual(client.get('/docs').status_code,401)
            self.assertEqual(client.get('/docs',auth=('docs',env['EXT_DOCS'])).status_code,200)
            self.assertEqual(client.get('/api/v1/rag/history',headers={'X-API-Key':env['EXT_READER']}).status_code,403)
            self.assertEqual(client.get('/metrics').status_code,401)
if __name__=='__main__':unittest.main()
