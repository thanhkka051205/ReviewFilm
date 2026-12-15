"""V7.25 cost/availability contracts; all provider responses mocked."""
import unittest
from unittest.mock import Mock, patch
from pathlib import Path
from tempfile import TemporaryDirectory
import requests
import config
import model_access as m
import studio_models as sm
import studio_quota as q
import studio_server as server


def g(name, methods=('generateContent',)):
    return {'name':'models/'+name,'supportedGenerationMethods':list(methods)}


def page(data):
    r=Mock(); r.json.return_value=data; return r


def router(mid, created, prices, vision=True):
    return {'id':mid,'created':created,'architecture':{'input_modalities':['text','image'] if vision else ['text'],'output_modalities':['text']},'pricing':prices}


class ModelAccess725(unittest.TestCase):
    def setUp(self):
        m._cache.clear(); config._DEAD_MODELS.clear(); q._cooling.clear(); q._next.clear()
        self.addCleanup(m._cache.clear); self.addCleanup(config._DEAD_MODELS.clear)
        self.addCleanup(q._cooling.clear); self.addCleanup(q._next.clear)
        self.addCleanup(setattr,q,'_GOOD_GEMINI_KEY',None)
        self.t=TemporaryDirectory(); self.addCleanup(self.t.cleanup)
        self.dir=Path(self.t.name)

    def gemini(self, mode='free', **kwargs):
        return config.LLMConfig(**dict({'provider':'gemini','model':'auto','api_key':'catalog-725-one,catalog-725-two',
             'base_url':m.GEMINI_URL,'billing_mode':mode,'free_project_confirmed':True,
             'fallback_openai_key':'backup-paid-725','fallback_openai_model':'auto','fallback_gemini_key':None},**kwargs))

    def test_complete_catalog_pages_and_retired_and_unknown(self):
        p1=page({'models':[g('gemini-3.6-flash'),g('gemini-4-neon'),g('gemini-2.5-flash'),g('gemini-3.8-flash-tts')],'nextPageToken':'p2'})
        p2=page({'models':[g('gemini-3.5-flash-lite'),g('gemini-3.1-pro-preview'),g('gemini-3.6-other'),g('gemini-3.8-flash'),g('gemini-4-carbon'),g('gemini-5.0-flash'),g('gemma-4-31b-it'),g('gemini-2.5-flash-lite'),g('gemini-4-other',('embedContent',))]})
        with patch('model_access.requests.get',side_effect=[p1,p2]) as get:
            rows=m.catalog('gemini',m.GEMINI_URL,'test-725',refresh=True)
        d={x['id']:x for x in rows}
        self.assertEqual(get.call_count,2); self.assertEqual(get.call_args.kwargs['params']['pageToken'],'p2')
        self.assertEqual(set(d),{'gemini-3.6-flash','gemini-3.5-flash-lite','gemini-3.1-pro-preview','gemini-3.6-other','gemini-2.5-flash-lite'})
        self.assertEqual(d['gemini-3.6-other']['price'],'unknown'); self.assertEqual(d['gemini-3.6-flash']['price'],'dual')
        self.assertEqual(d['gemini-3.1-pro-preview']['price'],'paid')
        self.assertEqual(d['gemini-2.5-flash-lite']['status'],'restricted_legacy')

    def test_live_counts_and_no_price_probe(self):
        response=page({'models':[g('gemini-3.1-pro-preview'),g('gemini-3.6-flash'),g('gemini-3.5-flash-lite'),g('gemini-3.6-other'),g('gemini-4-neon')]})
        with patch('model_access.requests.get',return_value=response) as get:
            result=sm.discover({'writer':'gemini','writer_key':'test-725','billing_mode':'free'},'model')
        self.assertEqual(result['counts'],{'free':2,'paid':3,'all':4})
        self.assertEqual([v[0] for v in result['items']],['auto','gemini-3.6-flash','gemini-3.5-flash-lite'])
        self.assertEqual(get.call_count,1)
        self.assertNotIn('test-725',str(result))

    def test_free_exhaustion_never_calls_paid_or_backup(self):
        cfg=self.gemini(); seen=[]
        response=page({'models':[g('gemini-3.1-pro-preview'),g('gemini-3.6-flash'),g('gemini-3.5-flash-lite'),g('gemini-3.6-other'),g('gemini-4-neon')]})
        def fail():
            seen.append((q.current_provider(),q.current_model(),q.current_key())); raise RuntimeError('429 RESOURCE_EXHAUSTED daily')
        with patch('model_access.requests.get',return_value=response) as get, q.session({'ai_rpm':0},self.dir):
            with self.assertRaises(q.QuotaStop): q.ai_call(cfg,'Kịch bản',fail)
        self.assertEqual([x[1] for x in seen],['gemini-3.6-flash']*2+['gemini-3.5-flash-lite']*2)
        self.assertTrue(all(x[0]=='gemini' for x in seen)); self.assertEqual(get.call_count,2)
        self.assertTrue(all('googleapis' in c.args[0] for c in get.call_args_list))

    def test_manual_paid_not_allowed_even_when_no_auto_fallback(self):
        cfg=self.gemini(model='gemini-3.1-pro-preview')
        cb=Mock()
        with patch('model_access.requests.get',return_value=page({'models':[g('gemini-3.1-pro-preview'),g('gemini-3.6-flash')]})):
            with self.assertRaisesRegex(ValueError,'phù hợp nhóm giá'): q.ai_call(cfg,'Kịch bản',cb,auto_fallback=False)
        cb.assert_not_called()

    def test_free_requires_free_project_confirmation(self):
        cfg=self.gemini(free_project_confirmed=False); cb=Mock()
        with patch('model_access.requests.get') as get:
            with self.assertRaisesRegex(ValueError,'Free Tier'): q.ai_call(cfg,'Kịch bản',cb)
        get.assert_not_called(); cb.assert_not_called()

    def test_paid_newest_per_key_and_no_unknown(self):
        cfg=self.gemini('paid',fallback_openai_key=None)
        one=page({'models':[g('gemini-3.5-flash-lite'),g('gemini-3.6-other')]})
        two=page({'models':[g('gemini-3.1-pro-preview'),g('gemini-3.6-flash')]})
        seen=[]
        with patch('model_access.requests.get',side_effect=[one,two]), q.session({'ai_rpm':0},self.dir):
            self.assertEqual(q.ai_call(cfg,'Kịch bản',lambda: seen.append((q.current_model(),q.current_key())) or 'ok'),'ok')
        self.assertEqual(seen,[('gemini-3.6-flash','catalog-725-two')])

    def test_catalog_failure_does_not_guess_or_generate(self):
        cfg=self.gemini(fallback_openai_key=None); cb=Mock()
        with patch('model_access.requests.get',side_effect=requests.Timeout('down')):
            with self.assertRaisesRegex(ValueError,'Không có model khả dụng'): q.ai_call(cfg,'Kịch bản',cb)
        cb.assert_not_called()

    def test_openrouter_price_and_vision_and_created(self):
        zero={'prompt':'0','completion':'0','request':'0','image':'0'}
        data={'data':[router('org/latest-text:free',20,zero,False),router('org/new-paid',30,{'prompt':'0.00001','completion':'0'}),router('org/old-vision:free',10,zero),router('org/unknown:free',40,{}),router('org/fee',50,{'prompt':'0','completion':'0','request':'0.001'}),router('org/embed',60,zero)]}
        cfg=config.LLMConfig(provider='openai_compatible',base_url='https://openrouter.ai/api/v1',api_key='router725',model='auto',billing_mode='free',fallback_gemini_key=None,fallback_openai_key=None)
        seen=[]
        with patch('model_access.requests.get',return_value=page(data)), q.session({'ai_rpm':0},self.dir):
            self.assertEqual(q.ai_call(cfg,'Kịch bản',lambda: q.current_model()),'org/latest-text:free')
            self.assertEqual(q.ai_call(cfg,'Đọc hình 1',lambda: q.current_model()),'org/old-vision:free')
            result=m.discovery(cfg,refresh=False)
        self.assertEqual(result['counts'],{'free':2,'paid':2,'all':5})
        self.assertEqual(m.chat_cost_options(cfg,cfg.base_url)['extra_body']['provider']['max_price']['prompt'],0)
        self.assertEqual(m.price_from_metadata({'prompt':'0','completion':'nan'}),'unknown')
        self.assertEqual(m.price_from_metadata({'prompt':'0','completion':'0','request':'-1'}),'unknown')

    def test_openai_only_paid_and_shutdown_not_listed(self):
        cfg=config.LLMConfig(provider='openai',base_url=m.OPENAI_URL,api_key='openai725',model='auto',billing_mode='paid',fallback_gemini_key=None)
        data={'data':[{'id':v,'created':i} for i,v in enumerate(['gpt-5.4-mini','gpt-6.2-sol','gpt-6.3-astra','gpt-5','gpt-6-cyber','gpt-image-2.5','gpt-5.5-pro'])]}
        with patch('model_access.requests.get',return_value=page(data)):
            result=m.discovery(cfg); self.assertEqual([v['id'] for v in result['models']],['gpt-6.3-astra','gpt-6.2-sol','gpt-5.4-mini'])
            self.assertEqual(result['counts']['free'],0)
        with patch('model_access.requests.get') as get:
            with self.assertRaisesRegex(ValueError,'Free Tier'): q.ai_call(cfg.model_copy(update={'billing_mode':'free'}),'Kịch bản',Mock())
            get.assert_not_called()

    def test_ui_and_saved_settings(self):
        cfg=sm.writer({'writer':'gemini','model_policy':'latest','billing_mode':'free','free_project_confirmed':True})
        self.assertEqual(cfg.model,'auto'); self.assertFalse(cfg.enable_web_search); self.assertTrue(cfg.free_project_confirmed)
        self.assertIn('billing_mode',server.PUBLIC_SETTINGS)
        cfg=sm.writer({'writer':'openrouter','model_policy':'latest','billing_mode':'free'})
        self.assertEqual(cfg.model,'auto')
        html=(Path(__file__).resolve().parents[1]/'web/index.html').read_text()
        self.assertIn('id="billing_mode"',html); self.assertIn('id="catalogVision"',html)

    def test_unknown_provider_is_not_assumed_free(self):
        rows=list(m._other_rows('groq',{'data':[{'id':'fast-lite','created':4}]}))
        self.assertEqual(rows[0]['price'],'unknown'); self.assertFalse(m.allowed('free',rows[0]['price']))
        self.assertFalse(m.allowed('paid',rows[0]['price']))
        self.assertTrue(m.allowed('all',rows[0]['price']))

    def test_failed_refresh_invalidates_cached_catalog(self):
        with patch('model_access.requests.get',return_value=page({'models':[g('gemini-3.6-flash')]})):
            self.assertEqual(len(m.catalog('gemini',m.GEMINI_URL,'refresh725')),1)
        with patch('model_access.requests.get',side_effect=requests.Timeout('offline')) as get:
            with self.assertRaises(requests.Timeout): m.catalog('gemini',m.GEMINI_URL,'refresh725',refresh=True)
            with self.assertRaises(requests.Timeout): m.catalog('gemini',m.GEMINI_URL,'refresh725')
        self.assertEqual(get.call_count,2)

    def test_inactive_removed_and_old_text_only_model(self):
        rows=list(m._other_rows('openai',{'data':[{'id':'gpt-4'},{'id':'gpt-6.2-sol','active':False},{'id':'gpt-6.3-astra','status':'retired'}]}))
        self.assertEqual([r['id'] for r in rows],['gpt-4']); self.assertIs(rows[0]['vision'],False)
        self.assertEqual(list(m._google_rows({'models':[dict(g('gemini-3.6-flash'),state='RETIRED')]})),[])

if __name__=='__main__': unittest.main()
