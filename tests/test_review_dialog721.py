"""Regression tests for the actual 55% review dialog problem (no paid API calls)."""
import unittest, os, threading
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from fastapi.testclient import TestClient
import studio_server as server
from script_generator import ScriptSegment, ReviewScript

class ReviewDialogTests(unittest.TestCase):
    def setUp(self):
        td=TemporaryDirectory(); self.addCleanup(td.cleanup)
        self.root=Path(td.name); self.pid='a'*32; self.p=self.root/self.pid; self.p.mkdir()
        self.client=TestClient(server.app,base_url='http://127.0.0.1',headers={'X-Studio':'4'})
        self.addCleanup(self.client.close)
        mock=patch.object(server,'ROOT',self.root); mock.start(); self.addCleanup(mock.stop)
        (self.p/'source.mp4').write_bytes(b'fake source')
        opts=dict(writer='gemini',model_policy='latest',genre='anime_recap',language='vi',edit_profile='lucia_story_v1',review_policy='manual',review_policy_version=29,strict=True)
        server.write_json(self.p/'state.json',dict(id=self.pid,name='Test',original='source.mp4',source='/media/'+self.pid+'/source.mp4',seconds=30,target=20,subs='',settings=opts,draft=[],files=[],combined=[],script_review_pending=True,recovery=dict(action='auto',audio=True,stage='Duyệt lời',group='g',ids=[self.pid],series=False,message='Chờ duyệt',reason='script',wait=0)))
        segs=[ScriptSegment(17,[1],'Họ bước vào đại điện.',2,editorial={'evidence':'bước vào đại điện','parts':[{'text':'cũ'}]}),ScriptSegment(41,[2],'An nhìn về phía cửa.',2,editorial={'evidence':'nhìn về phía cửa'}),ScriptSegment(53,[3],'Lan mở cửa.',2)]
        self.sc=ReviewScript('Test','vi',20,'anime_recap',segs,{'grounded':True,'edit_profile':'lucia_story_v1','audit':[dict(id=n,status='Chờ duyệt',reason='Cần sửa') for n in [17,41,53]],'checks':['Câu 17 cần duyệt · lỗi','Câu 41 cần duyệt · lỗi','Giữ kiểm tra khác']})
        server.write_json(self.p/'script.json',self.sc.to_dict())
        server.write_json(self.p/'scene_evidence.json',{str(n):dict(clip_index=n,source_in=5*n,source_out=5*n+4,time_range=f'{5*n}s',duration_sec=4,max_words=14,visual_description=txt,dialogue_context=txt) for n,txt in [(1,'bước vào đại điện'),(2,'nhìn về phía cửa'),(3,'Lan mở cửa.')]})
    def post(self,path,body): return self.client.post(f'/api/project/{self.pid}/{path}',json=body)
    def read(self): return server.read(self.p/'script.json')
    def test_stable_ids_and_review_evidence(self):
        data=self.client.get('/api/project/'+self.pid).json()
        self.assertEqual([x['sid'] for x in data['review_lines']],[17,41,53]); self.assertIn('bước vào đại điện',data['review_lines'][0]['evidence'])
    def test_approve_one_and_all_preserve_recovery(self):
        r=self.post('approve-script-line',{'sid':17,'text':'Cả nhóm bước vào đại điện.'}); self.assertEqual(r.status_code,200,r.text); self.assertEqual(r.json()['next_pending_sid'],41)
        saved=self.read(); self.assertEqual(saved['segments'][0]['narration_text'],'Cả nhóm bước vào đại điện.'); self.assertNotIn('parts',saved['segments'][0]['editorial']); self.assertEqual(saved['notes']['audit'][0]['approval'],'human'); self.assertNotIn('Câu 17 cần duyệt · lỗi',saved['notes']['checks']); self.assertIn('Câu 41 cần duyệt · lỗi',saved['notes']['checks'])
        r=self.post('approve-script-line',{'sid':41,'text':'An nhìn về phía cửa lớn.','approve_all':True}); self.assertEqual(r.status_code,200,r.text); self.assertEqual(r.json()['pending'],0)
        self.assertEqual(self.read()['segments'][1]['narration_text'],'An nhìn về phía cửa lớn.'); d=server.state(self.p); self.assertFalse(d['script_review_pending']); self.assertEqual(d['recovery']['group'],'g'); self.assertEqual(self.read()['notes']['checks'],['Giữ kiểm tra khác'])
    def test_error_does_not_modify_saved_script(self):
        original=(self.p/'script.json').read_bytes()
        for payload in ({'sid':17,'text':''},{'sid':999,'text':'x'},{'sid':True,'text':'x'}):
            self.assertGreaterEqual(self.post('approve-script-line',payload).status_code,400)
        server.locked.add(self.pid)
        try: self.assertEqual(self.post('approve-script-line',{'sid':17,'text':'x'}).status_code,409)
        finally: server.locked.discard(self.pid)
        self.assertEqual((self.p/'script.json').read_bytes(),original)
    def test_regen_calls_ai_even_with_text_and_preserves_other_lines(self):
        with patch('script_generator._call_llm_json',return_value={'reviews':[{'id':17,'ok':False,'reason':'Rõ hơn','replacement':'Cả nhóm cùng bước vào đại điện.'}]}) as ai:
            r=self.post('regen-script-line',{'sid':17,'text':'Họ bước vào đại điện.','writer_options':{'writer':'gemini','writer_key':'mock-only'}})
        self.assertEqual(r.status_code,200,r.text); ai.assert_called_once(); self.assertEqual(r.json()['text'],'Cả nhóm cùng bước vào đại điện.'); self.assertIn('An nhìn về phía cửa.',ai.call_args.args[2]); self.assertIn('14',ai.call_args.args[2]); saved=self.read(); self.assertEqual(saved['segments'][1]['narration_text'],'An nhìn về phía cửa.'); self.assertEqual(saved['notes']['audit'][0]['status'],'Chờ duyệt'); self.assertNotIn('mock-only',(self.p/'state.json').read_text())
    def test_regen_failure_preserves_script(self):
        original=(self.p/'script.json').read_bytes()
        with patch('script_generator._call_llm_json',return_value={'reviews':[{'id':17,'ok':True,'reason':'','replacement':''}]}) as ai:
            r=self.post('regen-script-line',{'sid':17,'text':'Họ bước vào đại điện.','writer_options':{'writer':'gemini','writer_key':'mock-only'}})
        self.assertEqual(r.status_code,422,r.text); self.assertEqual(ai.call_count,2); self.assertEqual((self.p/'script.json').read_bytes(),original); self.assertNotIn(self.pid,server.locked)
    def test_resume_uses_saved_approved_script_without_new_ai(self):
        r=self.post('approve-script-line',{'approve_all':True}); self.assertEqual(r.status_code,200,r.text)
        opts=dict(server.state(self.p)['settings'],resume=True,_group='g',voice_provider='edge_tts')
        with patch.object(server,'new_script') as new, patch.object(server,'layout',side_effect=RuntimeError('layout sentinel')) as layout:
            with self.assertRaisesRegex(RuntimeError,'layout sentinel'):
                server.single(self.p,opts,'auto',lambda *a:None,threading.Event())
            new.assert_not_called(); self.assertEqual([s.segment_id for s in layout.call_args.args[1].segments],[17,41,53])
    def test_reference_voice_does_not_bypass_pending_audit(self):
        opts=dict(server.state(self.p)['settings'],voice_provider='edge_tts')
        with patch.object(server,'layout') as layout:
            with self.assertRaises(server.quota.ScriptPause):
                server.single(self.p,opts,'voice',lambda *a:None,threading.Event())
            layout.assert_not_called()
    def test_script_loaded_after_dialog(self):
        html=self.client.get('/classic').text
        version=self.client.get('/api/init').json()['version'].replace('.','')
        self.assertLess(html.index('id="mrApproveOne"'),html.index('/web/studio.js?v='+version))
        self.assertLess(html.index('id="doneMrApproveOne"'),html.index('/web/studio.js?v='+version))

if __name__=='__main__': unittest.main()
