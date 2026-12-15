"""Review ceiling, bounded failover, isolated installers and repeated frame extraction."""
import tempfile, unittest, shutil, subprocess, time
from pathlib import Path
from unittest.mock import Mock, patch
from PIL import Image
from fastapi.testclient import TestClient
import config, model_access as ma, studio_quota as q, studio_models as sm, studio_server as server
from scene_extractor import HighlightClip
from vision_analyzer import extract_clip_keyframes

class Performance727(unittest.TestCase):
    def setUp(self):
        for d in (ma._cache, config._DEAD_MODELS, q._cooling, q._next):
            d.clear(); self.addCleanup(d.clear)
        self.addCleanup(setattr,q,'_GOOD_GEMINI_KEY',None)

    def test_ceiling_on_saved_models_and_all_provider_catalogs(self):
        for v in ['gemini-4-neon','models/gemini-3.7-flash','google/gemini-3.8-flash:free','gemini-flash-latest','gemini-5.1-flash']:
            self.assertFalse(config.studio_gemini_allowed(v))
        for v in ['gemini-3.6-flash','models/gemini-3.5-flash-lite','gemini-3.1-pro-preview','gemini-2.5-flash-lite']:
            self.assertTrue(config.studio_gemini_allowed(v,google_only=True))
        cfg=sm.writer({'writer':'gemini','model_policy':'manual','model':'gemini-3.8-flash','vision_model':'gemini-4-hydrogen','billing_mode':'free'})
        self.assertTrue(cfg.studio_gemini_ceiling); self.assertEqual(cfg.model,'auto'); self.assertIsNone(cfg.vision_model); self.assertEqual(cfg.billing_mode,'free')
        data={'models':[{'name':'models/'+v,'supportedGenerationMethods':['generateContent']} for v in ['gemini-3.6-flash','gemini-3.7-flash','gemini-4-hydrogen','gemini-3.5-flash-lite','gemma-4-31b-it']]}
        self.assertEqual([r['id'] for r in ma._google_rows(data)],['gemini-3.6-flash','gemini-3.5-flash-lite'])

    def test_timeout_falls_down_and_keeps_successful_route(self):
        cfg=config.LLMConfig(provider='gemini',model='auto',base_url=ma.GEMINI_URL,api_key='k727a,k727b',billing_mode='free',free_project_confirmed=True)
        r=Mock();r.json.return_value={'models':[{'name':'models/'+v,'supportedGenerationMethods':['generateContent']} for v in ['gemini-4-hydrogen','gemini-3.6-flash','gemini-3.5-flash-lite']]}
        seen=[]
        def call():
            seen.append((q.current_model(),q.current_key(),q.request_timeout(200)))
            if q.current_model()=='gemini-3.6-flash': raise TimeoutError('request timeout')
            return 'ok'
        with patch('model_access.requests.get',return_value=r), q.session({'edit_profile':'lucia_story_v1','ai_rpm':0}) as job:
            self.assertEqual(q.ai_call(cfg,'Đọc hình 1',call),'ok')
            self.assertEqual([x[0] for x in seen],['gemini-3.6-flash','gemini-3.5-flash-lite']); self.assertTrue(all(0<x[2]<=22 for x in seen))
            working=seen[-1][:2]; job.transport_accounts.clear();job.transport_lanes.clear();job.transport_counts.clear();seen.clear()
            self.assertEqual(q.ai_call(cfg,'Đọc hình 2',call),'ok');self.assertEqual([x[:2] for x in seen],[working])

    def test_installer_buttons_and_dispatch(self):
        with patch.object(server,'_pkg_version',return_value='1.0'),patch.object(server,'catalog',return_value={'piper':True}),patch('voicebox_local.status',return_value={'installed':False,'running':False,'detail':'test'}):
            rows={r['id']:r for r in server._inspect_system_deps()['items']}
        for v in ['core','ffmpeg','vieneu','piper','omnivoice','voicebox','vibevoice']:
            self.assertTrue(rows[v]['can_install']);self.assertTrue(rows[v]['can_update'])
        self.assertFalse(rows['voicebox']['installed']);self.assertFalse(rows['voicebox']['bulk_install'])
        class FakeThread:
            def __init__(self,target,**kw): self.target=target
            def start(self): self.target()
        fake=Mock();fake.stdout=iter(['ok']);fake.wait.return_value=0
        with patch.object(server,'jobs',{}),patch.object(server,'_install_jobs',{}),patch.object(server,'_windows_install_supported',return_value=True),patch.object(server,'_inspect_system_deps',return_value={'items':list(rows.values())}),patch.object(server.threading,'Thread',FakeThread),patch.object(server.subprocess,'Popen',return_value=fake) as pop,patch('voicebox_local.stop'):
            import asyncio
            class Req:
                async def json(self): return {'target':'voicebox','operation':'update'}
            res=asyncio.run(server.start_system_install(Req()));self.assertTrue(server._install_jobs[res['id']]['ok']);self.assertIn('--update',pop.call_args.args[0]);self.assertIn('--runtime-only',pop.call_args.args[0]);self.assertTrue(any(str(x).endswith('install_voicebox731.py') for x in pop.call_args.args[0]));self.assertNotIn('powershell.exe',pop.call_args.args[0])
        js=(server.BASE/'web'/'studio.js').read_text(encoding='utf-8');self.assertIn('item.installed ? item.can_update : item.can_install',js);self.assertIn('item.installed ? "Cập nhật" : "Cài đặt"',js)

    @unittest.skipUnless(shutil.which('ffmpeg'),'FFmpeg required')
    def test_frame_cache_no_upscale_and_invalid_jpeg_recovery(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);src=p/'source.mp4';subprocess.run(['ffmpeg','-y','-v','error','-f','lavfi','-i','testsrc2=s=320x180:r=30:d=2','-c:v','libx264','-threads','1','-preset','ultrafast',str(src)],check=True,capture_output=True)
            c=HighlightClip(1,0,2,1); kwargs={'shot_times':[.25,1.25]}
            paths=extract_clip_keyframes(src,c,p/'frames',**kwargs);self.assertEqual(len(paths),2)
            with Image.open(paths[0]) as im:self.assertEqual(im.size,(320,180))
            with patch('vision_analyzer.run_cancellable_subprocess',side_effect=AssertionError('cache miss')):
                self.assertEqual(extract_clip_keyframes(src,c,p/'frames',**kwargs),paths)
            paths[0].write_bytes(b'invalid');self.assertEqual(extract_clip_keyframes(src,c,p/'frames',**kwargs),paths)
            with Image.open(paths[0]) as im:im.verify()

if __name__=='__main__':unittest.main()
