"""Regression for overlong grounded rows, safe continuation and 3.6 ceiling."""
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import config
import model_access as ma
import studio_quota as q
from script_generator import _write_blocks

class Repair728(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.cfg=config.ReviewConfig(input_video=self.root/'film.mp4',output_dir=self.root,grounded=True,edit_profile='lucia_story_v1',llm=config.LLMConfig(provider='gemini',base_url=ma.GEMINI_URL,api_key='key728-a,key728-b',model='auto',billing_mode='free',free_project_confirmed=True,studio_gemini_ceiling=True))
        self.opts={'edit_profile':'lucia_story_v1','grounded':True,'ai_rpm':0,'resume':True}
        self.catalog=[ma._row(v,'dual',True) for v in ['gemini-4-hydrogen','gemini-3.8-flash','gemini-3.7-flash','gemini-3.6-flash','gemini-3.5-flash-lite','gemini-3.1-flash-lite']]
        patcher=patch('model_access.catalog',return_value=self.catalog);patcher.start();self.addCleanup(patcher.stop)
        for d in (q._cooling,q._next,config._DEAD_MODELS):
            d.clear();self.addCleanup(d.clear)
        self.addCleanup(setattr,q,'_GOOD_GEMINI_KEY',None)
        self.clips=[dict(clip_index=i,playback_duration_sec=5.5,max_words=17,dialogue_context=f'[1.00–4.00s] Frieren nhặt chiếc nhẫn ở cảnh {i}.') for i in range(8,15)]
        self.long='Frieren nhặt chiếc nhẫn rồi cô quyết định tiếp tục bước đi cùng với mọi người trên đường dài phía trước.'
    def response(self, group):
        return {'segments':[dict(clip_indices=[c['clip_index']],narration_text=self.long if c['clip_index']==11 else 'Frieren nhặt chiếc nhẫn.',evidence_id='D1') for c in group]}
    def test_only_bad_row_rewritten_then_resume_no_calls(self):
        seen=[]
        def send(cfg,p,raw):
            body=json.loads(raw);group=body['available_clips'];seen.append((q.current_model(),q.current_key(),body,q.request_timeout(200)))
            if 'draft_text' not in body:return self.response(group)
            return {'segments':[{'narration_text':self.long if len(seen)==2 else 'Frieren nhặt chiếc nhẫn.','evidence_id':'D1'}]}
        with q.session(self.opts,self.root),patch('script_generator._send_json',side_effect=send):
            rows=_write_blocks(self.cfg,'',{'available_clips':self.clips},119,None)
        self.assertEqual([len(x[2]['available_clips']) for x in seen],[7,1,1])
        self.assertEqual([x[0] for x in seen],['gemini-3.6-flash','gemini-3.6-flash','gemini-3.5-flash-lite'])
        self.assertEqual(seen[0][1],seen[1][1]);self.assertEqual(seen[1][2]['target_total_words'],15);self.assertLessEqual(seen[1][3],16)
        self.assertEqual([r['clip_indices'] for r in rows],[[i] for i in range(8,15)])
        self.assertTrue(all(r['narration_text']=='Frieren nhặt chiếc nhẫn.' for r in rows))
        with q.session(self.opts,self.root),patch('script_generator._send_json',side_effect=AssertionError('cached validated group must be reused')):
            self.assertEqual(_write_blocks(self.cfg,'',{'available_clips':self.clips},119,None),rows)
    def test_foreign_evidence_rejected_and_resume_only_compact(self):
        calls=[]
        def bad(cfg,p,raw):
            body=json.loads(raw);calls.append(body)
            if 'draft_text' not in body:return self.response(body['available_clips'])
            return {'segments':[{'narration_text':'Frieren nhặt chiếc nhẫn.','evidence':'Vương Lâm phá trận.'}]}
        with q.session(self.opts,self.root),patch('script_generator._send_json',side_effect=bad):
            with self.assertRaisesRegex(q.ScriptPause,'Cảnh 11 chưa rút'): _write_blocks(self.cfg,'',{'available_clips':self.clips},119,None)
        self.assertEqual(len(calls),3)
        def good(cfg,p,raw):
            body=json.loads(raw);self.assertIn('draft_text',body);self.assertEqual(body['available_clips'][0]['clip_index'],11)
            return {'segments':[{'narration_text':'Frieren nhặt chiếc nhẫn.','evidence_id':'D1'}]}
        with q.session(self.opts,self.root),patch('script_generator._send_json',side_effect=good) as sender:
            self.assertEqual(len(_write_blocks(self.cfg,'',{'available_clips':self.clips},119,None)),7)
            self.assertEqual(sender.call_count,1)
    def test_cached_catalog_ceiling_and_stable_key_label(self):
        rows=ma.combined('gemini',ma.GEMINI_URL,{'k':self.catalog})
        self.assertEqual([r['id'] for r in rows],['gemini-3.6-flash','gemini-3.5-flash-lite','gemini-3.1-flash-lite'])
        result=ma.routes(self.cfg.llm,'auto','Kịch bản',True,lambda keys,var: list(reversed(keys)))
        self.assertEqual(result[0][4:],('key728-b',False,'khóa 2'))
        self.assertEqual(result[1][4:],('key728-a',False,'khóa 1'))
        self.assertTrue(all(config.studio_gemini_allowed(x[3],google_only=True) for x in result))

if __name__=='__main__':unittest.main()
