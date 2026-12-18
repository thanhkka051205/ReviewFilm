import base64, json, shutil, subprocess, tempfile, unittest
from pathlib import Path
from unittest.mock import patch, Mock
from types import SimpleNamespace
import offline736 as off
import studio_quota as quota
from config import LLMConfig, OmniVoiceConfig, ReviewConfig
from scene_extractor import HighlightClip
from vision_analyzer import analyze_clips_with_vision
from subtitle_engine import translate_segments
from review_timeline import _match_sentences
from studio_models import writer, voice

class Offline736(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name)
        self.llm=LLMConfig(provider='gemini',model='auto',api_key='mock',offline_pipeline=True,enable_vision=True)
    def test_migrate_old_settings(self):
        s=off.normalize(dict(voice_provider='edge_tts',subtitle_ocr='gemini',search_names=True,yt_ai=True,yt_lookup=True,local_vision_model='cloud'),voice_job=True)
        self.assertTrue(s['offline_pipeline']);self.assertEqual(s['voice_provider'],'vieneu_tts');self.assertEqual(s['subtitle_ocr'],'auto');self.assertEqual(s['local_vision_model'],off.DEFAULT_MODEL)
        self.assertFalse(any(s[k] for k in ('search_names','yt_ai','yt_lookup')))
        self.assertTrue(writer(s).offline_pipeline);self.assertEqual(voice(s).mode,'vieneu_tts')
    def test_block_remote_nonwriter(self):
        send=Mock(side_effect=AssertionError('cloud'))
        for stage,model in [('Đọc hình 1',None),('Quét hardsub 2',None),('Ghép câu với cảnh',None),('Lọc đầu và cuối phim',None),('Vision','auto')]:
            with self.assertRaises(ValueError):quota.ai_call(self.llm,stage,send,model)
        send.assert_not_called()
    def test_cloud_voice_and_nonlocal_vibe_rejected(self):
        for mode in ('edge_tts','gemini_tts','openai_tts','elevenlabs_tts','azure_tts','api'):
            with self.assertRaises(ValueError):off.check_voice(OmniVoiceConfig(mode=mode))
        with self.assertRaises(ValueError):off.check_voice(OmniVoiceConfig(mode='vibevoice_tts',vibevoice_base_url='http://example.org'))
        off.check_voice(OmniVoiceConfig(mode='vibevoice_tts',vibevoice_base_url='http://127.0.0.1:8000'))
    def test_remote_model_not_accepted(self):
        row=dict(name=off.DEFAULT_MODEL,digest='123',size=999000000,remote_host='cloud.example')
        with patch('offline736._request',return_value={'models':[row]}):self.assertIsNone(off.installed(off.DEFAULT_MODEL))
        row.pop('remote_host')
        with patch('offline736._request',return_value={'models':[row]}):self.assertEqual(off.installed(off.DEFAULT_MODEL),'123')
    def test_missing_visual_model(self):
        clip=HighlightClip(1,0,3,1.)
        with patch('offline736.installed',return_value=None),patch('vision_analyzer._describe_batch_gemini',side_effect=AssertionError('cloud')):
            self.assertEqual(analyze_clips_with_vision(self.root/'a.mp4',[clip],self.llm,self.root/'frames',transcript=[{'text':'Lan đi.'}]),{})
            with self.assertRaises(ValueError):analyze_clips_with_vision(self.root/'a.mp4',[clip],self.llm,self.root/'frames',transcript=[])
    def test_local_translation_count_and_cache(self):
        calls=[]
        def request(path,payload=None,timeout=5):
            if path=='/api/tags':return {'models':[dict(name=off.DEFAULT_MODEL,digest='d',size=999000000)]}
            calls.append(payload);return {'message':{'content':'{"translations":["Lan walks.","An waits."]}'}}
        with quota.session({'offline_pipeline':True},self.root),patch('offline736._request',side_effect=request),patch('subtitle_engine._call_llm_json',side_effect=AssertionError('cloud')):
            for i in range(2):self.assertEqual(translate_segments(['Lan đi.','An chờ.'],'vi','en',self.llm),['Lan walks.','An waits.'])
        self.assertEqual(len(calls),1);self.assertNotIn('images',calls[0]['messages'][0]);self.assertEqual(calls[0]['model'],off.DEFAULT_MODEL)
    def test_bad_translation_no_silent_drop(self):
        with patch('offline736.installed',return_value='d'),patch('offline736.chat',return_value='{"translations":[]}'):
            with self.assertRaises(ValueError):translate_segments(['Lan đi.'],'vi','en',self.llm)
    def test_offline_match_never_cloud(self):
        cfg=ReviewConfig(input_video=self.root/'a.mp4',output_dir=self.root,llm=self.llm)
        with patch('review_timeline._call_llm_json',side_effect=AssertionError('cloud')):self.assertEqual(_match_sentences(cfg,[],{1:{'visual_description':'x'}}),{})
    def test_request_is_loopback_and_no_redirect(self):
        with patch('offline736.requests.Session') as session:
            sess=session.return_value.__enter__.return_value;sess.request.return_value.status_code=200;sess.request.return_value.json.return_value={'models':[]}
            off._request('/api/tags');args,kw=sess.request.call_args
            self.assertEqual(args,('GET','http://127.0.0.1:11434/api/tags'));self.assertFalse(kw['allow_redirects']);self.assertFalse(sess.trust_env)
    @unittest.skipUnless(shutil.which('ffmpeg'),'FFmpeg required')
    def test_real_frame_local_payload_and_resume(self):
        src=self.root/'a.mp4';subprocess.run(['ffmpeg','-y','-v','error','-f','lavfi','-i','color=red:s=320x180:r=25:d=4','-c:v','libx264','-threads','1',str(src)],check=True,capture_output=True)
        clip=HighlightClip(1,0,4,1.);calls=[]
        def request(path,payload=None,timeout=5):
            if path=='/api/tags':return {'models':[dict(name=off.DEFAULT_MODEL,digest='d',size=999000000)]}
            calls.append(payload);return {'message':{'content':'A red image.'}}
        with quota.session({'offline_pipeline':True},self.root/'cache'),patch('offline736._request',side_effect=request),patch('vision_analyzer._describe_batch_gemini',side_effect=AssertionError('cloud')):
            for i in range(2):self.assertEqual(analyze_clips_with_vision(src,[clip],self.llm,self.root/'frames'),{1:'2.000s A red image.'})
        self.assertEqual(len(calls),1);self.assertEqual(len(calls[0]['messages'][0]['images']),1)
        self.assertTrue(base64.b64decode(calls[0]['messages'][0]['images'][0]).startswith(b'\xff\xd8'))
    def test_whisper_local_files_only(self):
        import script_generator as sg
        factory=Mock(return_value=object())
        with quota.session({'offline_pipeline':True},self.root),patch.object(sg,'_ASR731_ENGINE',None),patch.object(sg,'_ASR731_KEY',None):
            sg._subtitle_whisper_engine(factory,'medium','cpu','balanced')
            self.assertIs(factory.call_args.kwargs['local_files_only'],True)

if __name__=='__main__':unittest.main()
