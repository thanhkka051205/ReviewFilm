"""Global arc, cross-source IDs, non-destructive compilation and real FFmpeg mux."""
import json, shutil, subprocess, tempfile, threading, unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
import soundfile as sf
from config import ReviewConfig, LLMConfig, OmniVoiceConfig, VideoOutputConfig
from scene_extractor import HighlightClip
from script_generator import generate_review_script, parse_srt_file
import season_review730 as m
import studio_server as ui
import studio_quota as quota

class Season730(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup);self.root=Path(t.name)
        self.stop=threading.Event()
        self.cfg=ReviewConfig(input_video=self.root/'source.mp4',output_dir=self.root,content_type='anime_recap',
            edit_profile='lucia_story_v1',grounded=True,ad_skip_mode='off',
            llm=LLMConfig(provider='gemini',api_key='mock',model='auto',enable_vision=True,studio_gemini_ceiling=True),
            omnivoice=OmniVoiceConfig(mode='edge_tts',sentence_pause_ms=120),video=VideoOutputConfig(width=320,height=180,fps=30))
    def event(self,idx=1,begin=0,text='Lan mở cửa.'):
        return dict(clip_index=idx,source_in=begin,source_out=begin+4,duration_sec=4,playback_duration_sec=4,
            visual_description=f'{begin+1:.3f}s {text}',dialogue_context=f'[{begin+1:.2f}–{begin+2:.2f}s] {text}',
            event729=True,event_members=[idx],aim_words=10,max_words=16)
    def test_order_and_mode(self):
        self.assertEqual(sorted(['S02E01','S01E10','S01E02'],key=m.episode_order),['S01E02','S01E10','S02E01'])
        self.assertEqual(m.normalize_mode({'series':True}),'join')
        self.assertEqual(m.normalize_mode({'series_mode':'season'}),'season')
        with self.assertRaises(ValueError):m.normalize_mode({'series_mode':'wrong'})
    def test_catalog_only_no_writer(self):
        clips=[HighlightClip(1,0,4,1),HighlightClip(2,4,8,1)]
        with patch('script_generator._call_llm_json',side_effect=AssertionError('No episode script!')):
            cat=generate_review_script(self.cfg,clips,[{'start':1,'end':2,'text':'Lan mở cửa.'}],{1:'1.000s Lan mở cửa.',2:'5.000s An vào nhà.'},catalog_only=True)
        self.assertEqual(len(cat['events']),1)
        self.assertTrue(cat['events'][0]['event729'])
        self.assertTrue((self.root/'scene_evidence.json').is_file())
    def test_shortlist_local_proof_and_global_order(self):
        candidates=m.shortlist(self.cfg,2,{'events':[self.event()]},self.stop,lambda *_:{'candidates':[{'id':'E02:C1','summary':'Lan mở cửa','evidence_id':'D1'}]})
        self.assertEqual(candidates[0]['id'],'E02:C1')
        both=[dict(candidates[0],id='E01:C1',order=[1,0]),candidates[0]]
        for bad in (['E02:C1','E01:C1'],['E01:C1','E01:C1'],['E03:C1']):
            with self.assertRaises(ValueError):m.validate_selection({'selected':bad},both)
        plan=m.choose_arc(self.cfg,both,'season','Season 1',0,self.stop,lambda *_:{'selected':['E02:C1'],'arc':'chọn ý chính'})
        self.assertEqual(plan['selected'],['E02:C1'])
    def test_writer_uses_actual_evidence_and_continuity(self):
        seen=[];memory={}
        def reply(cfg,sys,body):
            data=json.loads(body);seen.append(data)
            return {'segments':[dict(clip_indices=[data['available_clips'][0]['clip_index']],narration_text='Lan mở cửa.',evidence_id='D1')], 'cast':[{'name':'Lan','evidence':'Lan mở cửa.'},{'name':'Sai','evidence':'Lan mở cửa.'}]}
        a,tail=m.write_selected(self.cfg,1,[self.event()],'arc','',True,False,self.stop,reply,memory)
        b,_=m.write_selected(self.cfg,2,[self.event()],'arc',tail,False,True,self.stop,reply,memory)
        self.assertIn('Lan mở cửa.',seen[1]['previous_text']);self.assertEqual(list(memory),['lan']);self.assertTrue(a[0].editorial['event729']);self.assertTrue(b[0].editorial['evidence'])
        def wrong(*_):return {'segments':[{'clip_indices':[99],'narration_text':'Lan mở cửa.','evidence_id':'D1'}]}
        with self.assertRaises(quota.ScriptPause):m.write_selected(self.cfg,2,[self.event()],'','',False,True,self.stop,wrong)
    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'FFmpeg required')
    def test_full_compilation_keeps_original_and_joins_selected_events(self):
        # Three episodes: the global plan selects 1 and 3 only; IDs C1 repeat across sources.
        ids=['a'*32,'b'*32,'c'*32];paths=[]
        for i,pid in enumerate(ids):
            p=self.root/pid;p.mkdir();paths.append(p)
            subprocess.run(['ffmpeg','-y','-v','error','-f','lavfi','-i','testsrc2=s=320x180:r=30:d=8','-c:v','libx264','-preset','ultrafast','-threads','1',str(p/'source.mp4')],check=True,capture_output=True)
            ui.write_json(p/'state.json',dict(id=pid,name=f'S01E{i+1:02d}',original='source.mp4',seconds=8,target=4,subs='',settings={'writer':'gemini'},combined=[]))
            (p/'script.json').write_text('ORIGINAL',encoding='utf8')
        def cfg(p,s,needs_voice):return self.cfg.model_copy(deep=True,update={'input_video':p/'source.mp4','output_dir':p,'movie_title':p.name})
        def collect(p,s,cfg,cb,stop,context,*,collect_dir):
            i=paths.index(p);e=self.event(text=['Lan mở cửa.','An nhìn trời.','Lan tìm thấy chìa khóa.'][i]);ui.write_json(collect_dir/'clips.json',[HighlightClip(1,0,4,1).to_dict()]);ui.write_json(collect_dir/'scene_evidence.json',{'1':e});ui.write_json(collect_dir/'skip.json',[])
            return {'events':[e],'excluded':[]}
        def reply(cfg,sys,body):
            d=json.loads(body)
            if 'events' in d:return {'candidates':[{'id':d['events'][0]['id'],'summary':'sự kiện','evidence_id':'D1'}]}
            if 'candidates' in d:return {'selected':['E01:C1','E03:C1'],'arc':'Lan tìm chìa khóa'}
            c=d['available_clips'][0];return {'segments':[{'clip_indices':[c['clip_index']],'narration_text': 'Lan mở cửa.' if d['episode']==1 else 'Lan tìm thấy chìa khóa.','evidence_id':'D1'}]}
        def synth(script,cfg,folder,**kw):
            folder.mkdir(parents=True,exist_ok=True)
            for seg in script.segments:
                n=48000; f=folder/f'{seg.segment_id}.wav';sf.write(f,.12*np.sin(np.arange(n)*.05),24000);seg.audio_path=str(f);seg.actual_audio_sec=2.;seg.sub_timings=[dict(text=seg.narration_text,start_offset=0.,end_offset=2.)]
            return script
        with patch.object(ui,'ROOT',self.root),patch.object(ui,'config',side_effect=cfg),patch.object(ui,'new_script',side_effect=collect),patch.object(ui,'require_voice'),patch.object(ui.POOL,'submit',side_effect=lambda f,*args:f(*args)),patch('script_generator._send_json',side_effect=reply),patch('studio_quota.ai_call',side_effect=lambda cfg,stage,fn,*a,**kw:fn()),patch('review_timeline.synthesize_script_audio',side_effect=synth),patch('speech_audit724.auto_audit',return_value={'status':'unavailable'}):
            jid=ui.run('auto',dict(ids=list(reversed(ids)),series_mode='season',writer='gemini',vision=True,edit_profile='lucia_story_v1',series_title='Test S1'))['id']
            j=ui.jobs.pop(jid);self.assertTrue(j['done']);self.assertTrue(all(r.get('ok') for r in j['rows']),j)
            self.assertEqual(j['ids'],ids)
            result=list((paths[0]/'tong_hop730').rglob('Tong_hop_mua_nhap.mp4'))[0];cues=parse_srt_file(result.with_suffix('.srt'))
            self.assertEqual(len(cues),2);self.assertAlmostEqual(cues[1]['start'],2.,places=2)
            table=result.with_name(result.stem+'_B_Bang_dung.csv').read_text(encoding='utf-8-sig');self.assertIn('T3.',table);self.assertNotIn('T2.',table)
            self.assertTrue(all((p/'script.json').read_text()=='ORIGINAL' for p in paths));self.assertFalse(any((p/'timeline.json').exists() for p in paths))
            self.assertTrue(ui.display_state(paths[0])['combined'])

    def test_compilation_resume_keeps_episode_state_and_reuses_catalog(self):
        ids=['a'*32,'b'*32]; paths=[]
        for i,pid in enumerate(ids):
            p=self.root/pid;p.mkdir();paths.append(p);(p/'source.mp4').write_bytes(b'mock source')
            ui.write_json(p/'state.json',dict(id=pid,name=f'Tập {i+1}',original='source.mp4',seconds=8,target=4,subs='',settings={'writer':'gemini','title':'ORIGINAL'},combined=[],recovery={'action':'voice','ids':[pid],'group':'old'}))
        def cfg(p,s,needs_voice):return self.cfg.model_copy(deep=True,update={'input_video':p/'source.mp4','output_dir':p,'movie_title':p.name})
        def collect(p,s,cfg,cb,stop,context,*,collect_dir):
            e=self.event();ui.write_json(collect_dir/'clips.json',[HighlightClip(1,0,4,1).to_dict()]);ui.write_json(collect_dir/'scene_evidence.json',{'1':e});ui.write_json(collect_dir/'skip.json',[]);return {'events':[e],'excluded':[]}
        enabled=[False];requests=[]
        def reply(cfg,sys,body):
            d=json.loads(body);requests.append(d)
            if 'events' in d:return {'candidates':[{'id':d['events'][0]['id'],'summary':'mở cửa','evidence_id':'D1'}]}
            if 'candidates' in d:
                if not enabled[0]:raise quota.ScriptPause('Lập mạch','Giả lập lỗi API')
                return {'selected':['E01:C1','E02:C1'],'arc':'mạch chung'}
            c=d['available_clips'][0];return {'segments':[{'clip_indices':[c['clip_index']],'narration_text':'Lan mở cửa.','evidence_id':'D1'}]}
        opts=dict(ids=ids,series_mode='full',writer='gemini',vision=True,edit_profile='lucia_story_v1',series_title='Full')
        with patch.object(ui,'ROOT',self.root),patch.object(ui,'config',side_effect=cfg),patch.object(ui,'new_script',side_effect=collect) as source,patch.object(ui.POOL,'submit',side_effect=lambda f,*args:f(*args)),patch('script_generator._send_json',side_effect=reply),patch('studio_quota.ai_call',side_effect=lambda cfg,stage,fn,*a,**kw:fn()),patch('review_timeline.synthesize_script_audio',side_effect=AssertionError('script-only must not create audio')):
            a=ui.jobs.pop(ui.run('script',dict(opts))['id']);self.assertFalse(a['rows'][0]['ok']);self.assertEqual(ui.state(paths[0])['recovery']['group'],'old');self.assertEqual(ui.state(paths[0])['settings']['title'],'ORIGINAL')
            self.assertEqual(ui.display_state(paths[0])['recovery']['stage'],'Tổng hợp')
            enabled[0]=True
            b=ui.jobs.pop(ui.run('script',dict(opts,resume=True))['id']);self.assertTrue(all(r.get('ok') for r in b['rows']),b)
            self.assertEqual(source.call_count,2);self.assertEqual(sum('events' in r for r in requests),2)
            self.assertEqual(a['group'],b['group']);self.assertEqual(ui.state(paths[0])['recovery']['group'],'old')
            self.assertIsNone(ui.state(paths[0])['compilation_recovery']);self.assertTrue(ui.display_state(paths[0])['combined'])
            self.assertFalse(list((paths[0]/'tong_hop730').rglob('*.mp4')))
    def test_continuity_separate_episode_outputs(self):
        from script_generator import ReviewScript,ScriptSegment
        ids=['a'*32,'b'*32];contexts=[]
        for i,pid in enumerate(ids):
            p=self.root/pid;p.mkdir();ui.write_json(p/'state.json',dict(id=pid,name=f'Tập {i+1}',seconds=8,target=4,settings={},combined=[]))
        def single(p,opts,action,cb,stop,context):
            contexts.append(json.loads(context));sc=ReviewScript('test','vi',4,segments=[ScriptSegment(1,[1],'Lan mở cửa.',1.)]);ui.write_json(p/'script.json',sc.to_dict());return {'hint':'đã xuất riêng'}
        with patch.object(ui,'ROOT',self.root),patch.object(ui,'single',side_effect=single),patch.object(ui,'join_series',side_effect=AssertionError('Do not concatenate continuity mode')),patch.object(ui.POOL,'submit',side_effect=lambda f,*args:f(*args)):
            j=ui.jobs.pop(ui.run('auto',dict(ids=ids,series_mode='continuity',writer='gemini'))['id'])
        self.assertTrue(all(r.get('ok') for r in j['rows']),j);self.assertEqual(contexts[1]['previous']['history'][0]['episode'],1)
        self.assertTrue((self.root/ids[0]/'Kich_ban_noi_tiep.txt').is_file())

if __name__=='__main__':unittest.main()
