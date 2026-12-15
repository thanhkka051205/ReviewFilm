"""V7.26 model stickiness and isolated Voicebox contracts (mock runtime)."""
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
import numpy as np
import soundfile as sf
import config
import model_access as ma
import studio_quota as q
import studio_models as sm
import voicebox_local as vb


class Sticky726(unittest.TestCase):
    def setUp(self):
        q._cooling.clear(); q._next.clear(); config._DEAD_MODELS.clear(); ma._cache.clear()
        for item in (q._cooling,q._next,config._DEAD_MODELS,ma._cache): self.addCleanup(item.clear)
        self.addCleanup(setattr,q,'_GOOD_GEMINI_KEY',None)
        self.cfg=config.LLMConfig(provider='gemini',base_url=ma.GEMINI_URL,model='auto',api_key='sticky726-1,sticky726-2',billing_mode='free',free_project_confirmed=True,fallback_openai_key='paid-not-allowed')
        self.models=['gemini-3.6-flash','gemini-3.5-flash-lite','gemini-3.5-flash','gemini-3.1-flash-lite','gemini-3.1-pro-preview','gemini-4-neon']
        self.response=Mock(); self.response.json.return_value={'models':[{'name':'models/'+m,'supportedGenerationMethods':['generateContent']} for m in self.models]}

    def test_keep_model_and_key_even_after_newer_recovers(self):
        seen=[]; fail_new=True; fail_working=False
        def call():
            model,key=q.current_model(),q.current_key();seen.append((model,key))
            if fail_new and model in self.models[:2]:raise RuntimeError('503 Service unavailable')
            if fail_working and model==self.models[2]:raise RuntimeError('429 RESOURCE_EXHAUSTED requests per day')
            return model
        with patch('model_access.requests.get',return_value=self.response),q.session({'ai_rpm':0,'edit_profile':'lucia_story_v1'}) as job:
            self.assertEqual(q.ai_call(self.cfg,'Đọc hình 1',call),self.models[2]); working=seen[-1]
            self.assertEqual(len(seen),5)
            job.transport_accounts.clear();job.transport_lanes.clear();job.transport_counts.clear();fail_new=False
            seen.clear(); self.assertEqual(q.ai_call(self.cfg,'Đọc hình 2',call),self.models[2]);self.assertEqual(seen,[working])
            seen.clear(); self.assertEqual(q.ai_call(self.cfg,'Kịch bản',call),self.models[2]);self.assertEqual(seen,[working])
            fail_working=True;seen.clear(); self.assertEqual(q.ai_call(self.cfg,'Kịch bản',call),self.models[0]);self.assertEqual(seen[0],working)
            seen.clear();self.assertEqual(q.ai_call(self.cfg,'Kịch bản',call),self.models[0]);self.assertEqual(len(seen),1)
        with patch('model_access.requests.get',return_value=self.response),q.session({'ai_rpm':0}):
            self.assertEqual(q.ai_call(self.cfg,'Đọc hình 1',call),self.models[0])
        self.assertFalse(any(m=='gemini-4-neon' for m,k in seen))

    def test_manual_selection_and_billing_scope(self):
        with patch('model_access.requests.get',return_value=self.response),q.session({'ai_rpm':0}) as job:
            chosen=self.cfg.model_copy(update={'model':'gemini-3.5-flash-lite'})
            self.assertEqual(q.ai_call(chosen,'Kịch bản',q.current_model),'gemini-3.5-flash-lite')
            self.assertEqual(job.successful_routes,{})
            self.assertEqual(q.ai_call(self.cfg,'Kịch bản',q.current_model),'gemini-3.6-flash')
            paid=self.cfg.model_copy(update={'billing_mode':'paid','fallback_openai_key':None})
            self.assertEqual(q.ai_call(paid,'Kịch bản',q.current_model),'gemini-3.6-flash')

    def test_vision_route_not_replaced_by_text_only(self):
        # OpenRouter exposes actual input modalities.
        rows=[{'id':n,'created':c,'architecture':{'input_modalities':i,'output_modalities':['text']},'pricing':{'prompt':'0','completion':'0','image':'0','request':'0'}} for n,c,i in [('org/text:free',2,['text']),('org/vision:free',1,['text','image'])]]
        r=Mock();r.json.return_value={'data':rows}
        cfg=config.LLMConfig(provider='openai_compatible',base_url='https://openrouter.ai/api/v1',model='auto',api_key='sticky-router',billing_mode='free')
        with patch('model_access.requests.get',return_value=r),q.session({'ai_rpm':0}):
            self.assertEqual(q.ai_call(cfg,'Kịch bản',q.current_model),'org/text:free')
            self.assertEqual(q.ai_call(cfg,'Đọc hình 1',q.current_model),'org/vision:free')
            self.assertEqual(q.ai_call(cfg,'Kịch bản',q.current_model),'org/text:free')


class Voicebox726(unittest.TestCase):
    def test_no_cit_and_no_external_voicebox_url(self):
        self.assertNotIn('cit_tts',sm.VOICES)
        self.assertEqual(config.OmniVoiceConfig.model_fields['voicebox_voice'].default,'default')
        self.assertNotIn('voicebox_base_url',config.OmniVoiceConfig.model_fields)
        self.assertEqual(sm.voice({'voice_provider':'voicebox_tts','voice_model':'Voicebox Local API','voice':'profile-1'}).voicebox_voice,'profile-1')
        self.assertEqual(vb.URL,'http://127.0.0.1:17494')

    def test_offline_env_and_local_request_no_redirect(self):
        with patch.dict(os.environ,{'GEMINI_API_KEY':'do-not-copy','HF_TOKEN':'private','VOICEBOX_URL':'remote'}):
            env=vb.environment()
        self.assertEqual(env['HF_HUB_OFFLINE'],'1'); self.assertEqual(env['TRANSFORMERS_OFFLINE'],'1')
        self.assertNotIn('GEMINI_API_KEY',env);self.assertNotIn('HF_TOKEN',env);self.assertNotIn('VOICEBOX_URL',env)
        with patch('voicebox_local.requests.Session') as ss:
            sess=ss.return_value.__enter__.return_value; sess.request.return_value.status_code=200
            vb.request('GET','/health'); self.assertFalse(sess.trust_env)
            self.assertEqual(sess.request.call_args.args[1],vb.URL+'/health');self.assertFalse(sess.request.call_args.kwargs['allow_redirects'])
            with self.assertRaises(ValueError):vb.request('GET','//outside.test')

    def test_voice_must_match_language_and_downloaded_engine(self):
        rows=[dict(id='v',name='Vietnamese',language='vi',engine='omnivoice')]
        r=Mock();r.json.return_value={'models':[{'engine':'omnivoice','downloaded':True}]}
        with patch.object(vb,'voices',return_value=rows),patch.object(vb,'request',return_value=r):
            self.assertEqual(vb.selected_voice('v','vi')['id'],'v')
            with self.assertRaises(ValueError): vb.selected_voice('v','ja')
            with self.assertRaises(ValueError): vb.selected_voice('default','vi')
            r.json.return_value={'models':[]}
            with self.assertRaisesRegex(ValueError,'cache'):vb.selected_voice('v','vi')

    def test_normalized_audio_and_no_silent_fallback(self):
        out=io.BytesIO();sf.write(out,np.sin(np.arange(12000)*0.08)*0.3,24000,format='WAV');resp=Mock(content=out.getvalue())
        with tempfile.TemporaryDirectory() as d,patch.object(vb,'selected_voice'),patch.object(vb,'request',return_value=resp) as req:
            target=Path(d)/'voice.wav';_,duration=vb.synthesize('Xin chào','v',1.0,target,'vi',None)
            self.assertAlmostEqual(duration,.5,places=3);self.assertEqual(sf.info(target).samplerate,24000)
            self.assertEqual(req.call_args.args,('POST','/v1/audio/speech'));self.assertEqual(req.call_args.kwargs['json']['voice'],'v')
            old=target.read_bytes();resp.content=b'not a wav'
            with self.assertRaises(ValueError):vb.synthesize('Xin chào','v',1,target,'vi',None)
            self.assertEqual(target.read_bytes(),old)

if __name__=='__main__':unittest.main()
