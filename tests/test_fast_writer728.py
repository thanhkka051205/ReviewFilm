"""Short writer contract, optional review passes and bounded outage recovery."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from config import ReviewConfig, LLMConfig
from scene_extractor import HighlightClip
from review_prompt import writer_prompt, OUTPUT_RULES, GROUNDED_RULES, style_guidance
from reference_profile import writing_guidance
from script_generator import _write_blocks, _story_bounds
from source_context import validate_rows
from studio_scene_ids import writer_contract
from fast_writer728 import prepare
import studio_quota as q
import model_access as ma

class FastWriter728(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.cfg=ReviewConfig(input_video=self.root/'film.mp4',output_dir=self.root,grounded=True,edit_profile='lucia_story_v1',content_type='movie_review',llm=LLMConfig(provider='gemini',base_url=ma.GEMINI_URL,api_key='mock-fast728',model='auto',billing_mode='free',free_project_confirmed=True,studio_gemini_ceiling=True))
        self.rows=[dict(clip_index=i,playback_duration_sec=5.5,max_words=17,dialogue_context=f'[1.00–4.00s] An nhặt lá thư số {i}.',visual_description='2.0s An cầm lá thư.',evidence_ids=['D1','V1'],shot_ranges=[[0,2],[2,5.5]]) for i in range(1,8)]
        self.body=dict(available_clips=self.rows,first_block=True,last_block=True,last_episode=True,language='vi',content_type='movie_review',review_style='storyteller',previous_text='',story_memory={},verified_cast=[{'name':'An'}],reference_only='Chỉ đối chiếu tên An.',source_analysis={'kind':'possible_edit','instruction':'Giữ bản cắt hiện có.'},review_style_guidance=writing_guidance('movie_review'),instructions=[GROUNDED_RULES,writing_guidance('movie_review')])
        self.long=writer_prompt(self.cfg)+OUTPUT_RULES+GROUNDED_RULES+writing_guidance('movie_review')*2
    def test_compact_preserves_all_source_and_cast(self):
        body=json.dumps(self.body,ensure_ascii=False); s,b,ok=prepare(self.long,body)
        self.assertTrue(ok); self.assertLess(len(s)+len(b),.5*(len(self.long)+len(body)))
        new=json.loads(b)
        for before,after in zip(self.rows,new['available_clips']):
            self.assertEqual(before,{k:v for k,v in after.items() if k!='aim_words'}); self.assertEqual(after['aim_words'],15)
        self.assertEqual(new['verified_cast'],self.body['verified_cast']);self.assertEqual(new['reference_only'],self.body['reference_only'])
        self.assertIn('không ép 3:29',s);self.assertIn('Giữ bản cắt hiện có.',s)
        rule,schema=writer_contract(b,compact=True); row=schema['properties']['segments']['items']
        self.assertEqual(row['required'],['clip_indices','narration_text','evidence_id']);self.assertNotIn('sound',row['properties'])
        validate_rows([{'clip_indices':[1],'narration_text':'An nhặt lá thư.','evidence_id':'D1'}],self.rows)
        with self.assertRaises(ValueError): validate_rows([{'clip_indices':[1],'narration_text':'An nhặt lá thư.','evidence_id':'D9'}],self.rows)
    def test_only_block_writer_compacted(self):
        for data in ({'lines':[]},{'available_clips':self.rows,'draft_text':'An nhặt thư.'},{**self.body,'draft_text':'An nhặt thư.'}):
            body=json.dumps(data);self.assertEqual(prepare('original',body),('original',body,False))
    def test_outage_does_not_split_same_group(self):
        seen=[]
        def fail(*args):
            seen.append(json.loads(args[2]));raise TimeoutError('provider timeout')
        with q.session({'edit_profile':'lucia_story_v1','resume':True,'ai_rpm':0},self.root),patch('script_generator._call_llm_json',side_effect=fail):
            with self.assertRaisesRegex(q.ScriptPause,'Các model khả dụng'): _write_blocks(self.cfg,'',{'available_clips':self.rows},119,None)
        self.assertEqual(len(seen),1);self.assertEqual(len(seen[0]['available_clips']),7)
        self.assertFalse(list(self.root.glob('shrink6-*')))
    def test_short_source_keeps_real_opening_and_skips_preview(self):
        self.cfg.input_video.touch();self.cfg.ad_skip_mode='auto';self.cfg.ad_skip_action='cut'
        clips=[HighlightClip(1,0,6,1),HighlightClip(2,300,310,1)]
        lines=[{'start':0,'end':3,'text':'An về nhà.'},{'start':300,'end':303,'text':'Giới thiệu tập sau'}]
        with patch('script_generator.get_video_duration',return_value=311),patch('script_generator._call_llm_json',side_effect=AssertionError('unnecessary bookend AI')):
            self.assertEqual(_story_bounds(self.cfg,clips,lines,{1:'An về nhà.',2:'Chữ giới thiệu tập sau'}),[(300,311)])

if __name__=='__main__': unittest.main()
