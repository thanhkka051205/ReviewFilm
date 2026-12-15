"""Regression tests for model selection diagnostics and grounded sentence repairs."""
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import config
import studio_quota as quota
from studio_scene_ids import writer_contract
from script_generator import _write_blocks


class Recovery720(unittest.TestCase):
    def test_repair_keeps_exact_limit_and_validated_prefix(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            cfg = config.ReviewConfig(input_video=root/'x.mp4', output_dir=root, grounded=True,
                                      llm=config.LLMConfig(provider='gemini', model='auto', api_key='repair720'))
            clips = [dict(clip_index=8, playback_duration_sec=5.5, max_words=17,
                          dialogue_context='[1.00–4.00s] Frieren nhặt chiếc nhẫn.')]
            sent=[]
            def send(c,p,raw):
                sent.append(json.loads(raw))
                text='Frieren nhặt chiếc nhẫn rồi cô quyết định tiếp tục bước đi cùng với mọi người trên đường dài phía trước.' if len(sent)==1 else 'Frieren nhặt chiếc nhẫn.'
                return {'segments':[dict(clip_indices=[8], narration_text=text, evidence_id='D1')]}
            opts={'grounded':True,'ai_rpm':0}
            with quota.session(opts,root), patch('script_generator._send_json',side_effect=send):
                rows=_write_blocks(cfg,'',dict(available_clips=clips),17,None)
            self.assertEqual(len(sent),2)
            self.assertIn('tối đa 17 tiếng',sent[1]['repair'])
            self.assertIn('Lỗi cần sửa',sent[1]['repair'])
            self.assertEqual(rows[0]['narration_text'],'Frieren nhặt chiếc nhẫn.')
            rule,_=writer_contract(json.dumps(sent[1]))
            self.assertIn('"8": 17',rule)
            self.assertIn('Lỗi cần sửa',rule)
            with quota.session(dict(opts,resume=True),root),patch('script_generator._send_json',side_effect=AssertionError('must reuse valid result')):
                self.assertEqual(_write_blocks(cfg,'',dict(available_clips=clips),17,None),rows)

    def test_auto_logs_blocked_new_model_without_exposing_key(self):
        key='private-regression-key-720'
        cfg=config.LLMConfig(provider='gemini',model='auto',api_key=key,fallback_openai_key=None)
        messages=[]; seen=[]
        with patch.object(config,'_DEAD_MODELS',{}),patch('config.discover_gemini_models',return_value=['gemini-3.5-flash-lite','gemini-4-neon']):
            config.mark_gemini_model_dead(key,'gemini-4-neon','daily')
            with quota.session({'ai_rpm':0},notify=messages.append):
                quota.ai_call(cfg,'Kịch bản',lambda: seen.append(quota.current_model()) or {'ok':True})
                quota.ai_call(cfg,'Kịch bản',lambda: {'ok':True})
                quota.ai_call(cfg,'Kịch bản',lambda: {'ok':True})
        self.assertEqual(seen,['gemini-3.5-flash-lite'])
        text='\n'.join(messages)
        self.assertIn('Bỏ qua gemini-4-neon',text)
        self.assertIn('daily',text)
        self.assertNotIn(key,text)
        # One initial route and one changed sticky route; no per-call repetition.
        self.assertEqual(sum('Thứ tự ứng viên' in x for x in messages),2)
        self.assertEqual(sum('giữ model vừa thành công' in x for x in messages),1)

    def test_speed_is_locked_at_source_rate(self):
        from pydantic import ValidationError
        with self.assertRaises(ValidationError):
            config.VideoOutputConfig(speed_factor=1.12)
        self.assertEqual(config.VideoOutputConfig().speed_factor,1.0)
