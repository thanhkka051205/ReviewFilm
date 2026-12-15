"""Event-based narration tests: no paid APIs or voice models required."""
import json, shutil, subprocess, tempfile, unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
import numpy as np
import soundfile as sf
from config import ReviewConfig, LLMConfig, OmniVoiceConfig, VideoOutputConfig
from scene_extractor import HighlightClip
from script_generator import ScriptSegment, ReviewScript, generate_review_script, _write_blocks, parse_srt_file
from story_engine729 import group_windows, word_budget, align_event_cues, acoustic_report
from source_context import validate_rows, references
from studio_scene_ids import writer_contract
from story_outputs import units
from review_timeline import prepare_timeline, validate_reference_cuts, export_timeline
import studio_server as server
import studio_quota as quota


class Event729(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name)
        self.cfg=ReviewConfig(input_video=self.root/'source.mp4',output_dir=self.root,content_type='anime_recap',
            edit_profile='lucia_story_v1',grounded=True,ai_audit=False,
            llm=LLMConfig(provider='gemini',api_key='mock-only',model='auto',studio_gemini_ceiling=True,enable_vision=True),
            omnivoice=OmniVoiceConfig(mode='edge_tts',sentence_pause_ms=120),
            video=VideoOutputConfig(width=320,height=180,fps=30))
    def windows(self):
        return [HighlightClip(i+1,a,b,1.) for i,(a,b) in enumerate([(0,4),(4,8),(8,12),(12,16),(18,22),(22,26)])]
    def item(self,cid=1,limit=32):
        return dict(clip_index=cid,playback_duration_sec=10,event729=True,event_members=[cid],aim_words=20,max_words=limit,
            dialogue_context='[1.00–3.00s] Lan mở cửa rồi An chạy vào.',visual_description='1.000s Lan mở cửa. 4.000s An chạy vào.',source_in=0.,source_out=10.)
    def test_group_keeps_source_gaps_and_conflicts(self):
        clips=self.windows();v={i:'Lan mở cửa.' for i in range(1,7)};v[4]='[CONFLICT]'
        grouped,vis,member=group_windows(clips,v,[],14)
        self.assertEqual([(c.start,c.end) for c in grouped],[(0,12),(12,16),(18,26)])
        self.assertEqual([x['id'] for x in member[1]],[1,2,3]);self.assertEqual(vis[4],'[CONFLICT]')
        self.assertEqual(sum(c.duration for c in clips),sum(c.duration for c in grouped))
        self.assertEqual([c.index for c in clips],[1,2,3,4,5,6])
    def test_missing_data_never_bridged(self):
        clips=self.windows()[:3];out,_,_=group_windows(clips,{1:'Lan mở cửa',3:'An chạy vào'},[],14)
        self.assertEqual(len(out),3)
    def test_paragraph_grounded_support_and_invalid_anchor(self):
        clip=self.item();row=dict(clip_indices=[1],narration_text='Lan mở cửa. An lập tức chạy vào.',evidence_id='D1',support_ids=['V1'],angle_ids=['V1','V2'])
        validate_rows([row],[clip]);self.assertTrue(row['_event729']);self.assertEqual(row['support_ids'],['V1'])
        with self.assertRaises(ValueError):validate_rows([dict(row,support_ids=['D88'])],[clip])
        bad=dict(row,angle_ids=['V88']);validate_rows([bad],[clip]);self.assertEqual(bad['angle_ids'],[]);self.assertTrue(bad['_angle_warning'])
        old=dict(clip,event729=False)
        with self.assertRaises(ValueError):validate_rows([dict(row)],[old])
        aim,cap=word_budget(12,1);self.assertLess(aim,cap);self.assertGreater(cap,26)
    def test_contract_and_group_repair(self):
        clips=[self.item(i,16) for i in (1,4,7)];seen=[]
        line='Lan mở cửa. An chạy vào.'
        too_long=' '.join(['Lan mở cửa rồi An chạy vào']*4)+'.'
        def call(cfg,system,body):
            d=json.loads(body);seen.append(d)
            return {'segments':[dict(clip_indices=[c['clip_index']],narration_text=(too_long if len(seen)==1 and c['clip_index']!=4 else line),evidence_id='D1',support_ids=['V1']) for c in d['available_clips']]}
        with quota.session({'edit_profile':'lucia_story_v1','grounded':True},self.root),patch('script_generator._call_llm_json',side_effect=call):
            rows=_write_blocks(self.cfg,'unused',{'available_clips':clips,'language':'vi'},60,None)
        self.assertEqual([len(d['available_clips']) for d in seen],[3,2]);self.assertEqual([r['clip_indices'] for r in rows],[[1],[4],[7]])
        self.assertTrue(all(r['narration_text']==line for r in rows));self.assertTrue(all(r['_event729'] for r in rows))
        rule,schema=writer_contract(json.dumps(seen[1]));seg=schema['properties']['segments']['items']
        self.assertIn('support_ids',seg['properties']);self.assertIn('clip_indices',seg['required']);self.assertNotIn('Mỗi cảnh chỉ một câu',rule)
    def test_one_event_one_utterance(self):
        from tts_omnivoice import OmniVoiceSynthesizer
        text='Lan mở cửa. An chạy vào.';parent=ScriptSegment(1,[1],text,3,editorial={'event729':True,'original':text})
        self.assertEqual(len(list(units(parent,'vi'))),1)
        calls=[]
        def speak(t,*a,**kw):
            calls.append(t);return np.ones(24000,dtype=np.float32)*.08,1.0
        syn=OmniVoiceSynthesizer(self.cfg.omnivoice,cache_dir=self.root/'cache')
        with patch.object(syn,'_synth_single_utterance',side_effect=speak),patch('studio_quota.voice_call',side_effect=lambda cfg,fn,stop:fn()):
            length,cues=syn.synthesize_segment_with_timings(text,'default','neutral',120,self.root/'voice.wav')
        self.assertEqual(calls,[text]);self.assertEqual(length,1.0);self.assertEqual(' '.join(c['text'] for c in cues),text)
    def test_native_event_continuous_vs_legacy(self):
        from tts_omnivoice import OmniVoiceSynthesizer
        text='Lan mở cửa. An chạy vào.'; calls=[]
        def speak(t,*a,**kw):
            calls.append(t); return np.ones(24000,dtype=np.float32)*.08,1.0
        voice=self.cfg.omnivoice.model_copy(update={'mode':'vieneu_clone'})
        syn=OmniVoiceSynthesizer(voice,cache_dir=self.root/'cache')
        with patch.object(syn,'_synth_single_utterance',side_effect=speak),patch('studio_quota.voice_call',side_effect=lambda cfg,fn,stop:fn()):
            syn.synthesize_segment_with_timings(text,'default','neutral',120,self.root/'legacy.wav')
            self.assertEqual(len(calls),2); calls.clear()
            syn.synthesize_segment_with_timings(text,'default','neutral',120,self.root/'event.wav',continuous=True)
            self.assertEqual(calls,[text])
    def test_exact_asr_alignment_only(self):
        text='Lan mở cửa. An bước vào.';tokens=text.split();words=[(w,i*.3,i*.3+.24) for i,w in enumerate(tokens)]
        cues=align_event_cues(text,words,2.0)
        self.assertEqual(len(cues),2);self.assertEqual(cues[0]['end_offset'],.84);self.assertEqual(' '.join(c['text'] for c in cues),text)
        self.assertEqual(align_event_cues(text,[('Sai',0,.2),*words[1:]],2.),[])
        self.assertEqual(align_event_cues(text,words,.3),[])
    def test_acoustic_flags_not_fake_asr(self):
        f=self.root/'v.wav';a=np.r_[np.ones(12000)*.1,np.zeros(12000),np.ones(12000)*.1];sf.write(f,a,24000)
        seg=ScriptSegment(1,[1],'Lan mở cửa.',1.5,actual_audio_sec=1.5,audio_path=str(f));report=acoustic_report(SimpleNamespace(script=SimpleNamespace(segments=[seg])))
        self.assertEqual(report['segments'][0]['low_energy'][0]['kind'],'internal');self.assertAlmostEqual(report['segments'][0]['low_energy'][0]['duration'],.5,places=2)
    def test_old_manual_policy_migrated_but_explicit_29_respected(self):
        self.assertFalse(server.review_strict(dict(strict=True,review_policy='manual',review_policy_version=23),self.cfg))
        self.assertTrue(server.review_strict(dict(strict=True,review_policy='manual',review_policy_version=29),self.cfg))
    def test_event_audit_neutral_description_allowed(self):
        from script_quality import audit
        line='Người đàn ông mở cửa.';seg=ScriptSegment(1,[1],line,2,editorial={'event729':True,'evidence':'Lan mở cửa'})
        notes={}
        with quota.session({'edit_profile':'lucia_story_v1'},self.root):
            audit(self.cfg,[seg],{1:self.item()},notes,None,lambda *a:{'reviews':[{'id':1,'ok':True,'reason':'Có căn cứ','replacement':''}]})
        self.assertEqual(notes['audit'][0]['status'],'Đạt');self.assertEqual(seg.narration_text,line)
    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'FFmpeg required')
    def test_full_event_render_no_second_ai_matching(self):
        source=self.cfg.input_video
        subprocess.run(['ffmpeg','-y','-v','error','-f','lavfi','-i','testsrc2=s=320x180:r=30:d=16','-c:v','libx264','-preset','ultrafast','-threads','1',str(source)],check=True,capture_output=True)
        clips=self.windows()[:4];visuals={c.index:f'{c.start+1:.3f}s Lan mở cửa.' for c in clips}
        self.cfg.ad_skip_mode='off'
        lines=[{'start':1,'end':3,'text':'Lan mở cửa.'},{'start':13,'end':15,'text':'An chạy vào.'}]
        def call(cfg,system,body):
            d=json.loads(body);return {'segments':[dict(clip_indices=[c['clip_index']],narration_text=('Lan mở cửa. Cô đứng chờ An.' if c['clip_index']==1 else 'An chạy vào.'),evidence_id='D1' if c['dialogue_context'] else 'V1') for c in d['available_clips']]}
        def synth(script,cfg,folder,**kw):
            folder.mkdir(exist_ok=True,parents=True)
            for seg in script.segments:
                n=48000;path=folder/f'{seg.segment_id}.wav';sf.write(path,.12*np.sin(np.arange(n)*.05),24000)
                seg.audio_path=str(path);seg.actual_audio_sec=n/24000;seg.sub_timings=[dict(text=seg.narration_text,start_offset=0.,end_offset=2.)]
            return script
        with quota.session({'edit_profile':'lucia_story_v1','grounded':True},self.root),patch('script_generator._call_llm_json',side_effect=call) as writer:
            sc=generate_review_script(self.cfg,clips,lines,visuals)
            self.assertTrue(sc.notes['story_engine729']);self.assertEqual(len(clips),2);self.assertEqual(len(sc.segments),2);self.assertEqual(writer.call_count,1)
        e=json.loads((self.root/'scene_evidence.json').read_text(encoding='utf-8'))
        with patch('review_timeline.synthesize_script_audio',side_effect=synth),patch('review_timeline._match_sentences',side_effect=AssertionError('second matching must not run')):
            tl=prepare_timeline(self.cfg,sc,clips,e,self.root/'timeline.json')
        self.assertEqual(len(tl.script.segments),2);self.assertFalse(any(c.approved or c.match.startswith('AI ·') for c in tl.cuts));validate_reference_cuts(self.cfg,tl)
        movie,tracks=export_timeline(self.cfg,tl,allow_draft=True)
        self.assertTrue(movie.is_file());self.assertEqual(len(parse_srt_file(tracks['vi'])),2)
        self.assertIn('_nhap',movie.name)

if __name__=='__main__':unittest.main()
