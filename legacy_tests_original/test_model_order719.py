"""Model selection regression tests. All network responses are simulated."""
import unittest
from unittest.mock import Mock, patch
from pathlib import Path
from tempfile import TemporaryDirectory
import config
import studio_models
import studio_quota as quota
import studio_server


class ModelOrderTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        self.addCleanup(config._DEAD_MODELS.clear)
        self.addCleanup(config._DISCOVER_CACHE.clear)
        config._DEAD_MODELS.clear()
        config._DISCOVER_CACHE.clear()

    def test_release_dates_and_new_generation(self):
        self.assertEqual(config.GEMINI_MODEL_CASCADE[:4], ['gemini-4-neon','gemini-4-hydrogen','gemini-4-carbon','gemini-4-argon'])
        self.assertLess(config.GEMINI_MODEL_CASCADE.index('gemini-3.5-flash-lite'),config.GEMINI_MODEL_CASCADE.index('gemini-3.5-flash'))
        self.assertEqual(sorted(['gemini-4-neon','gemini-5.0-flash','gemini-4-hydrogen'],key=config.gemini_model_sort_key)[0],'gemini-5.0-flash')

    def test_live_discovery_filters_and_paginates(self):
        def entry(m, methods=['generateContent']):
            return {'name':'models/'+m,'supportedGenerationMethods':methods}
        first = Mock(); first.json.return_value={'models':[entry('gemini-4-hydrogen'),entry('gemini-4-neon-cyber-permissive'),entry('gemini-4-live')],'nextPageToken':'page2'}
        second = Mock(); second.json.return_value={'models':[entry('gemini-4-neon'),entry('gemini-3.8-flash'),entry('gemini-4-carbon',['embedContent'])]}
        with patch('requests.get',side_effect=[first,second]) as get:
            ids=config.discover_gemini_models('test-key-12345678901234567890',refresh=True,strict=True)
            self.assertEqual(ids,['gemini-4-neon','gemini-4-hydrogen','gemini-3.8-flash'])
            self.assertEqual(get.call_args.kwargs['params']['pageToken'],'page2')

    def test_latest_policy_migrates_saved_old_model_for_write_and_vision(self):
        opts={'writer':'gemini','model':'gemini-2.5-flash','vision_model':'gemini-3.5-flash-lite','backup_model':'gpt-4.1-mini'}
        cfg=studio_models.writer(opts)
        self.assertEqual((cfg.model,cfg.vision_model,cfg.fallback_openai_model),('auto',None,'auto'))
        manual=studio_models.writer(dict(opts,model_policy='manual'))
        self.assertEqual((manual.model,manual.vision_model),('gemini-2.5-flash','gemini-3.5-flash-lite'))
        self.assertEqual(studio_models.writer({'writer':'openai','model':'gpt-4.1-mini'}).model,'auto')
        self.assertIn('model_policy',studio_server.PUBLIC_SETTINGS)

    def test_gemini_exhausts_same_model_across_keys_before_downgrade(self):
        keys=['order719-a','order719-b']; seen=[]
        cfg=config.LLMConfig(provider='gemini',model='auto',api_key=','.join(keys),fallback_openai_key=None)
        def fake():
            m,k=quota.current_model(),quota.current_key(); seen.append((m,k))
            if m=='gemini-4-neon': raise RuntimeError('429 RESOURCE_EXHAUSTED daily')
            return {'ok':True}
        with patch('config.discover_gemini_models',side_effect=lambda key:['gemini-4-hydrogen','gemini-4-neon','gemini-3.8-flash']), quota.session({'ai_rpm':0},self.folder):
            quota.ai_call(cfg,'Đọc hình',fake)
            self.assertEqual(seen[:2],[('gemini-4-neon',keys[0]),('gemini-4-neon',keys[1])])
            self.assertEqual(seen[2][0],'gemini-4-hydrogen')
            seen.clear(); quota.ai_call(cfg,'Kịch bản',fake)
            self.assertEqual(seen[0][0],'gemini-4-hydrogen')

    def test_openai_lists_only_eligible_ids_and_newest_first(self):
        reply=Mock(); reply.json.return_value={'data':[{'id':x} for x in ['gpt-6.2-sol','gpt-6.3-astra','gpt-6.3-cyber','gpt-6.2-astra-healthcare','gpt-5.4-mini','gpt-4.1','gpt-image-2.6-sunburst','gpt-realtime-2.1']]}
        with patch('requests.get',return_value=reply):
            ids=config.discover_openai_models('sk-example-long-test-key-123456',refresh=True,strict=True)
        self.assertEqual(ids,['gpt-6.3-astra','gpt-6.2-sol','gpt-5.4-mini','gpt-4.1'])

    def test_openai_model_permission_does_not_disable_key(self):
        cfg=config.LLMConfig(provider='openai',model='auto',api_key='order-openai-key',fallback_gemini_key=None)
        seen=[]
        def fake():
            m=quota.current_model(); seen.append(m)
            if m=='gpt-6.3-astra': raise RuntimeError('403 You do not have access to model gpt-6.3-astra')
            return {'ok':m}
        with patch('config.discover_openai_models',return_value=['gpt-6.2-sol','gpt-6.3-astra','gpt-5.4-mini']), quota.session({'ai_rpm':0},self.folder):
            self.assertEqual(quota.ai_call(cfg,'Kịch bản',fake),{'ok':'gpt-6.2-sol'})
        self.assertEqual(seen,['gpt-6.3-astra','gpt-6.2-sol'])

    def test_provider_fallback_uses_latest_not_literal_auto(self):
        cfg=config.LLMConfig(provider='gemini',model='auto',api_key='order719-primary',fallback_openai_key='order719-backup',fallback_openai_model='auto')
        seen=[]
        def fake():
            p,m=quota.current_provider(),quota.current_model();seen.append((p,m))
            if p=='gemini': raise RuntimeError('429 RESOURCE_EXHAUSTED daily')
            return {'ok':m}
        with patch('config.discover_gemini_models',return_value=['gemini-4-neon']), patch('config.discover_openai_models',return_value=['gpt-6.2-sol','gpt-6.3-astra']),quota.session({'ai_rpm':0},self.folder):
            self.assertEqual(quota.ai_call(cfg,'Kịch bản',fake),{'ok':'gpt-6.3-astra'})
        self.assertEqual(seen,[('gemini','gemini-4-neon'),('openai','gpt-6.3-astra')])

if __name__=='__main__': unittest.main()
