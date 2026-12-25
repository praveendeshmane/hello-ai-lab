import unittest,os,json,io,runpy
from unittest.mock import patch,Mock
from pathlib import Path
from fastapi.testclient import TestClient
from app.phase_b import engine as b
from app.phase_b.offline import Fixture
with patch.dict(os.environ,PHASE_B_MODE='offline'):
    from app.phase_b import api
cli=runpy.run_path(str(Path(__file__).resolve().parents[1]/'scripts/phase_b.py'))

class PhaseB(unittest.TestCase):
    def setUp(self):
        self.lab=b.Lab(Fixture(),b.Store(),'offline')
    def test_seed(self):
        self.assertFalse(self.lab.run(dict(op='seed'))['reused'])
        self.assertTrue(self.lab.run(dict(op='seed'))['reused'])
    def test_missing(self):
        self.assertEqual(b.safe(self.lab,dict(op='ask',question='test')),{'error':'seed_required'})
    def test_vector(self):
        for v in [[1],[0]*512,[float('nan')]*512]:
            with self.assertRaises(ValueError):b.unit(v)
    def test_embed(self):
        client=Mock()
        client.invoke_model.return_value={'body':io.BytesIO(json.dumps(dict(embedding=[1]*512,inputTextTokenCount=4)).encode())}
        vector,count=b.Bedrock(client).embed('test')
        self.assertAlmostEqual(sum(x*x for x in vector),1)
        self.assertEqual(count,4)
        self.assertEqual(client.invoke_model.call_args.kwargs['modelId'],b.EMBED)
    def test_converse(self):
        client=Mock()
        client.converse.return_value=dict(usage={},stopReason='guardrail_intervened')
        self.assertEqual(b.Bedrock(client).generate('x')[2],'blocked')
        client.converse.return_value['stopReason']='max_tokens'
        with self.assertRaises(RuntimeError):b.Bedrock(client).generate('x')
    def test_citations(self):
        self.lab.run(dict(op='seed'))
        with patch.object(self.lab.runtime,'generate',return_value=('12 minutes [9]',{},'generated')):
            self.assertEqual(self.lab.run(dict(op='ask',question='heartbeat'))['status'],'review')
    def test_ttl(self):
        db=Mock()
        store=b.Store(db,'lab')
        store.put('H#x',{'operation':'ask'})
        row=db.put_item.call_args.kwargs['Item']
        self.assertIn('expires_at',row)
        db.get_item.return_value={'Item':row}
        self.assertEqual(store.get('H#x')['operation'],'ask')
    def test_opt_in(self):
        with patch.dict(os.environ,PHASE_B_LIVE=''):
            with self.assertRaises(RuntimeError):api.build('lambda')
    def test_http(self):
        with patch.object(api,'invoke',api.build('offline')),TestClient(api.app) as c:
            base='/api/v1/bedrock/'
            self.assertEqual(c.get('/docs').status_code,200)
            self.assertEqual(c.post(base+'ask',json={'question':'x','top_k':4}).status_code,422)
            self.assertEqual(c.post(base+'seed').json()['indexed'],3)
            r=c.post(base+'ask',json={'question':'What is the heartbeat alert threshold?'}).json()
            self.assertIn('12',r['answer'])
            meta=c.get(base+'history/'+r['history_id']).json()['record']
            self.assertNotIn('answer',meta)
            self.assertNotIn('question',meta)
    def test_lambda(self):
        with patch.object(b,'_lab',self.lab):
            self.assertFalse(b.handler({'op':'status'},None)['indexed'])
    def test_plan(self):
        change=dict(mode='managed',type='aws_iam_role',address='aws_iam_role.lab',change=dict(actions=['delete'],before=dict(name=cli['NAME'])))
        plan={'resource_changes':[change]}
        self.assertEqual(cli['check_plan'](plan,True),1)
        with self.assertRaises(SystemExit):cli['check_plan'](plan,False)
        change['change']['before']['name']='phase-a'
        with self.assertRaises(SystemExit):cli['check_plan'](plan,True)
