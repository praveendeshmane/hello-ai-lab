import io
import json
import os
import unittest
from unittest.mock import Mock, patch
from app.phase_b import settings as s, engine as e

class Failure(Exception):
    def __init__(self, code, msg=""):
        self.response = {"Error":{"Code":code,"Message":msg},
                         "ResponseMetadata":{"RequestId":"abc-123","HTTPStatusCode":400}}

class Upgrade(unittest.TestCase):
    def test_choices(self):
        for model in (s.MICRO,s.LITE,s.QWEN):
            self.assertEqual(s.select('us-east-1',model)[1],model)
        self.assertEqual(s.select('ap-south-1',s.QWEN)[1],s.QWEN)

    def test_no_cross_region(self):
        for region in ('ap-south-1','invalid'):
            with self.assertRaises(ValueError):
                s.select(region,s.MICRO)

    @patch('app.phase_b.settings.time.sleep')
    def test_backoff(self,sleep):
        fn=Mock(side_effect=[Failure('ThrottlingException'),Failure('ServiceUnavailableException'),42])
        with patch.object(s.random,'uniform',side_effect=lambda a,b:b):
            self.assertEqual(s.request(fn),42)
        self.assertEqual([c.args[0] for c in sleep.call_args_list],[0.5,1.0])

    @patch('app.phase_b.settings.time.sleep')
    def test_bounded(self,sleep):
        fn=Mock(side_effect=Failure('InternalServerException'))
        with self.assertRaises(Failure):s.request(fn)
        self.assertEqual(fn.call_count,3)

    def test_no_retry(self):
        for err in (Failure('AccessDeniedException'),Failure('ValidationException'),TimeoutError()):
            fn=Mock(side_effect=err)
            with self.assertRaises(type(err)):s.request(fn)
            self.assertEqual(fn.call_count,1)

    def test_sanitized(self):
        info=s.diagnostic(Failure('AccessDeniedException','Your account is currently being verified. private text'))
        self.assertEqual(info['request_id'],'abc-123')
        self.assertIn('verification',info['hint'])
        self.assertNotIn('private',str(info))

    def test_missing_rates(self):
        self.assertIsNone(s.estimate([1,2,3],{}))

    def test_rates(self):
        rates=dict(zip(s.RATE_KEYS,['1','2','3']))
        self.assertEqual(s.estimate([1000,2000,3000],rates),'0.014')
        rates[s.RATE_KEYS[0]]='-1'
        with self.assertRaises(ValueError):s.estimate([0,0,0],rates)

    def test_mock_rag(self):
        api=Mock()
        def embed(**args):
            self.assertEqual(args['modelId'],s.EMBED)
            self.assertEqual(json.loads(args['body'])['dimensions'],512)
            return {'body':io.BytesIO(json.dumps({'embedding':[1.0]*512,'inputTextTokenCount':6}).encode())}
        api.invoke_model.side_effect=embed
        api.converse.return_value={'usage':dict(inputTokens=20,outputTokens=6),
            'stopReason':'end_turn','output':{'message':{'content':[{'text':'12 consecutive minutes [1].'}]}}}
        lab=e.Lab(e.Bedrock(api),e.Store(),'direct')
        self.assertEqual(lab.run({'op':'seed'})['embedding_tokens'],18)
        self.assertTrue(lab.run({'op':'seed'})['reused'])
        with patch.dict(os.environ,dict.fromkeys(s.RATE_KEYS,'1')):
            out=lab.run(dict(op='ask',question='heartbeat threshold'))
        self.assertEqual(api.invoke_model.call_count,4)
        self.assertEqual(api.converse.call_args.kwargs['modelId'],s.MODEL)
        self.assertEqual(out['estimated_usd'],'0.000032')
        self.assertEqual(out['status'],'generated')
        self.assertEqual(lab.run(dict(op='history',id=out['history_id']))['record']['output_tokens'],6)
