"""V7.23 regressions: content mattes, retry circuit, old pending policies."""
import unittest, subprocess, shutil, threading
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import numpy as np
from PIL import Image
import config
import studio_quota as q
import studio_server as server
from content_frame import infer_content_rect, resolve_content_rect
from scene_extractor import HighlightClip
from video_assembler import _cut_normalized_clip
from vision_analyzer import extract_clip_keyframes

class Anime723(unittest.TestCase):
    def setUp(self):
        td=TemporaryDirectory(); self.addCleanup(td.cleanup); self.p=Path(td.name)
        self.addCleanup(config._DEAD_MODELS.clear)
        self.addCleanup(q._next.clear)
        self.addCleanup(q._cooling.clear)
        config._DEAD_MODELS.clear()

    def test_stable_matte_with_title(self):
        frames=[]
        for i in range(12):
            a=np.zeros((1024,576,3),np.uint8)
            a[350:674,:,:]=90+i
            a[200:210,180:390,:]=240
            frames.append(a)
        self.assertEqual(infer_content_rect(frames),(576,324,0,350))
        self.assertIsNone(infer_content_rect([*frames[:-1],np.full_like(frames[-1],100)]))
        self.assertIsNone(infer_content_rect([np.full_like(frames[-1],90)]*12))

    def test_dark_scene_does_not_choose_single_frame(self):
        frames=[np.full((360,640,3),85,np.uint8) for _ in range(12)]
        frames[0][:120]=0
        self.assertIsNone(infer_content_rect(frames))

    def test_old_review_policy_migrates_but_new_explicit_manual_works(self):
        cfg=config.ReviewConfig(input_video=self.p/'source.mp4',edit_profile='lucia_story_v1')
        self.assertFalse(server.review_strict({'strict':True,'review_policy':'manual'},cfg))
        self.assertFalse(server.review_strict({'strict':True},cfg))
        self.assertTrue(server.review_strict({'strict':True,'review_policy':'manual','review_policy_version':29},cfg))
        self.assertTrue(server.review_strict({'strict':True},config.ReviewConfig(input_video=self.p/'source.mp4')))
        self.assertEqual(cfg.duration_mode,'auto')

    def test_server_error_circuit_keeps_working_model_after_recovery(self):
        seen=[]
        keys=['test723-a','test723-b','test723-c','test723-d']
        models=['gemini-4-hydrogen','gemini-3.8-flash','gemini-3.5-flash-lite']
        cfg=config.LLMConfig(provider='gemini',model='auto',api_key=','.join(keys),fallback_openai_key=None)
        fail=True
        def fake():
            m=q.current_model();seen.append(m)
            if fail and m==models[0]:raise RuntimeError('503 Service unavailable')
            self.assertLessEqual(q.request_timeout(150),45)
            return {'model':m}
        with patch('config.discover_gemini_models',return_value=models),q.session({'ai_rpm':0,'edit_profile':'lucia_story_v1'},self.p) as job:
            self.assertEqual(q.ai_call(cfg,'Kịch bản',fake)['model'],models[1]); self.assertEqual(seen,[models[0],models[0],models[1]])
            seen.clear();q.ai_call(cfg,'Kịch bản',fake);self.assertEqual(seen,[models[1]])
            fail=False;job.transport_lanes.clear();job.transport_accounts.clear();seen.clear()
            self.assertEqual(q.ai_call(cfg,'Kịch bản',fake)['model'],models[1]);self.assertEqual(seen,[models[1]])

    def test_timeout_falls_back_without_splitting(self):
        seen=[]; models=['gemini-3.8-flash','gemini-3.5-flash-lite']
        cfg=config.LLMConfig(provider='gemini',model='auto',api_key='test723-t1,test723-t2',fallback_openai_key=None)
        def fake():
            m=q.current_model();seen.append(m)
            if m==models[0]:raise TimeoutError('request timed out')
            return {'ok':True}
        with patch('config.discover_gemini_models',return_value=models),q.session({'ai_rpm':0,'edit_profile':'lucia_story_v1'},self.p):
            self.assertTrue(q.ai_call(cfg,'Kịch bản',fake)['ok']);self.assertEqual(seen,models)
            seen.clear();self.assertTrue(q.ai_call(cfg,'Kịch bản',fake)['ok']);self.assertEqual(seen,[models[1]])

    def test_bookend_scan_does_not_consume_all_keys(self):
        seen=[]; models=['gemini-4-hydrogen','gemini-3.8-flash','gemini-3.5-flash-lite']
        cfg=config.LLMConfig(provider='gemini',model='auto',api_key='test723-opt1,test723-opt2,test723-opt3',fallback_openai_key=None)
        def fake():
            seen.append(q.current_model()); self.assertLessEqual(q.request_timeout(150),18);raise RuntimeError('503 unavailable')
        with patch('config.discover_gemini_models',return_value=models),q.session({'ai_rpm':0,'edit_profile':'lucia_story_v1'},self.p):
            with self.assertRaises(TimeoutError):q.ai_call(cfg,'Lọc đầu và cuối phim',fake)
        self.assertEqual(seen,[models[0],models[0]])

    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'FFmpeg required')
    def test_real_crop_render_and_vision_keep_same_timebase(self):
        source=self.p/'source.mp4';out=self.p/'out.mp4'
        subprocess.run(['ffmpeg','-y','-v','error','-f','lavfi','-i','testsrc2=s=320x180:r=30:d=4','-vf','pad=320:568:0:194:black','-c:v','libx264','-preset','ultrafast',str(source)],check=True,capture_output=True)
        cfg=config.ReviewConfig(input_video=source,output_dir=self.p,edit_profile='lucia_story_v1',video=config.VideoOutputConfig(width=640,height=360))
        rect=resolve_content_rect(cfg);self.assertEqual(rect,(320,180,0,194))
        clip=HighlightClip(1,0,2,1)
        paths=extract_clip_keyframes(source,clip,self.p/'frames',content_rect=rect)
        self.assertEqual(len(paths),4)
        with Image.open(paths[0]) as im:self.assertAlmostEqual(im.width/im.height,16/9,delta=.02)
        with Image.open(paths[-1]) as im:self.assertLess(im.width/im.height,1)
        _cut_normalized_clip(source,clip,2,out,cfg,1,None,False)
        from video_assembler import _probe_streams
        video=next(x for x in _probe_streams(out,None) if x['codec_type']=='video')
        self.assertEqual((video['width'],video['height'],int(video['nb_frames'])),(640,360,60))
        raw=subprocess.check_output(['ffmpeg','-v','error','-i',str(out),'-frames:v','1','-f','rawvideo','-pix_fmt','gray','pipe:1'])
        im=np.frombuffer(raw,np.uint8).reshape(360,640)
        self.assertGreater(np.mean(im[:10]>25),.6);self.assertGreater(np.mean(im[-10:]>25),.6)

if __name__=='__main__':unittest.main()
