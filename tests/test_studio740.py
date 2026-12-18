import unittest,tempfile,os,json,threading
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
import studio_server as host
from subtitle_workbench739 import Workbench
from cleanup740 import analyze,edited_source,trim_windows
from scene_extractor import HighlightClip
from music740 import spans
from route740 import route,chapters
from studio_models import writer
from publish740 import titles

def cue(a,b,text):return dict(start=a,end=b,text=text)

class Studio740(unittest.TestCase):
    def test_specific_15(self):
        rows=[cue(12.02,13.22,'これで3人とも'),cue(14.44,15.86,'よかったね、い'),cue(15.86,16.72,'うーん'),cue(16.8,18.82,'ね、私、取ろう')]
        rows.extend(cue(20+i*3,22+i*3,f'話第{i}回') for i in range(274))
        clean,d=analyze(rows,1200,{})
        self.assertEqual(len(clean),263)
        self.assertEqual(d['zones'],[[0,rows[14]['end']]])
        self.assertEqual(clean[0],rows[15])
        rows[0]['text']='Hôm nay chúng ta xuất phát.'
        self.assertEqual(len(analyze(rows,1200,{})[0]),278)
        self.assertEqual(len(analyze(rows,1200,{'head740':15})[0]),263)
        self.assertEqual(len(analyze(rows,1200,{'skip':'off','head740':15})[0]),278)
    def test_japanese_ending_and_music(self):
        rows=[cue(1,6,'[音楽]'),cue(6,9,'♪ Nhạc đầu phim'),cue(20,32,'Ai sẽ đi tìm công chúa?'),cue(1160,1165,'次回予告'),cue(1166,1175,'次は…')]
        self.assertEqual(analyze(rows,1200,{})[1]['zones'],[[1,9],[1160,1175]])
        self.assertEqual(len(analyze(rows,1200,{'clean740':False})[0]),5)
    def test_spoken_trailer(self):
        rows=[cue(2*i,2*i+1.75,f'Cánh cửa thứ {i} đã mở') for i in range(5)]
        rows+= [cue(22+2*i,23+2*i,'Chuyện mới '+str(i)) for i in range(10)]
        rows+= [dict(c,start=c['start']+500,end=c['end']+500) for c in rows[:5]]
        self.assertEqual(analyze(rows,1200,{})[1]['removed'],[1,2,3,4,5])
    def test_post_credit_scene(self):
        clean,info=analyze([cue(90,95,'Ending'),cue(96,98,'Anh ấy trở về.')],100,{})
        self.assertEqual(clean[0]['start'],96)
    def test_no_false_audio_removal(self):
        p=[[i,i+4,.92,.01] for i in range(0,24,4)]
        self.assertTrue(spans(p,900,[]))
        self.assertFalse(spans(p,900,[cue(8,13,'Tôi sẽ đi cùng anh.')]))
        self.assertFalse(spans([[a,b,c,.7] for a,b,c,_ in p],900,[]))
        self.assertFalse(spans([[a+500,b+500,c,d] for a,b,c,d in p],900,[]))
    def test_source_clock(self):
        clips=trim_windows([HighlightClip(1,0,14,1),HighlightClip(2,14,25,1)],[[0,2],[5,9],[17,25]])
        self.assertEqual([(c.index,c.start,c.end) for c in clips],[(1,2,5),(2,9,14),(3,14,17)])
    def test_timing_corrections(self):
        clean,rep=analyze([cue(2,3,'B'),cue(1,2.1,'A'),cue(2,3,'B'),cue(5,7,' ')],8,{})
        self.assertEqual(clean,[cue(1,2,'A'),cue(2,3,'B')])
        self.assertEqual(len(rep['changes']),4)
        with self.assertRaises(ValueError):analyze([cue(1,21,'C')],20,{})
    def test_12_long_episodes(self):
        cats=[]
        for ep in range(12):
            events=[]
            for i in range(110):
                text='Vâng' if i%3==0 else f'Lan phát hiện bí mật ở cánh cửa {ep}-{i}'
                events.append(dict(clip_index=i+1,source_in=12*i,source_out=12*i+12,duration_sec=12,aim_words=31,dialogue_context=text))
            cats.append(dict(events=events))
        for minutes in (60,90,120):
            p=route(cats,{},minutes*60)
            self.assertLess(abs(p['projected']-minutes*60),100)
            self.assertGreater(len(p['selected']),18*12)
            self.assertEqual(len(set(i.split(':')[0] for i in p['selected'])),12)
            self.assertEqual(p['selected'],[x['id'] for x in p['rows'] if x['keep']])
            self.assertFalse(any('Đối đáp ngắn' in x['why'] and x['keep'] for x in p['rows']))
    def test_title_and_marks(self):
        a,b,c,d=titles('Phim Mới',['Lan vừa biết được tin bất ngờ.'],'anime_recap',{'yt_hook740':'Sức mạnh','yt_tags740':'#Review #Review #Phim'},12)
        self.assertEqual(b,'Sức mạnh');self.assertEqual(d,'#Review #Phim')
        self.assertIn('ALL IN ONE',a[0]);self.assertTrue(all(len(x)<=98 for x in a))
        self.assertEqual(chapters([0,2],[3601.,24.])[-1],'01:00:01  Tập 3')
    def test_offline_ollama(self):
        with patch.dict(os.environ,{'GEMINI_API_KEY':'mock','OPENAI_API_KEY':'mock'}):
            cfg=writer(dict(writer='ollama',model='qwen2.5vl:3b',offline_pipeline=True,billing_mode='free',model_policy='latest'))
            self.assertIsNone(cfg.fallback_gemini_key);self.assertIsNone(cfg.fallback_openai_key)
            self.assertEqual(cfg.model,'qwen2.5vl:3b')
    def test_workbench_review(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(host,'ROOT',Path(tmp)):
            p=Path(tmp)/('a'*32);p.mkdir();(p/'source.mp4').write_bytes(b'test');(p/'input.srt').write_bytes(b'old')
            host.write_json(p/'state.json',dict(id=p.name,workflow='review',settings={},seconds=90,original='source.mp4'))
            w=Workbench(host)
            doc=w.import_rows(p,[cue(0,5,'[music]'),cue(10,11,'B'),cue(85,87,'次回予告')])
            self.assertEqual(doc['review_filter740']['kept'],1)
            doc['cues'][1]['source']='Lan đã về.'
            w.save(p,doc)
            self.assertEqual(edited_source(host,p)[1]['text'],'Lan đã về.')
            with TestClient(host.app,base_url='http://127.0.0.1',headers={'X-Studio':'4'}) as c:
                r=c.post('/api/workbench/'+p.name+'/clean740',json={})
                self.assertEqual(r.status_code,200,r.text)
                txt=c.get(r.json()['files'][0]['url']).content.decode('utf-8-sig')
                self.assertIn('Lan đã về.',txt);self.assertNotIn('music',txt)
            self.assertEqual((p/'input.srt').read_bytes(),b'old')


class Embedded740(unittest.TestCase):
    def test_chapters_with_embedded_srt(self):
        import subprocess,shutil
        from script_generator import embedded_subtitles
        from cleanup740 import chapter_zones
        if not shutil.which('ffmpeg') or not shutil.which('ffprobe'):self.skipTest('ffmpeg unavailable')
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            (p/'source.srt').write_text('1\n00:00:01,000 --> 00:00:02,000\nBài hát\n\n2\n00:00:05,000 --> 00:00:06,500\nLan mở cửa.\n',encoding='utf8')
            (p/'chapter.txt').write_text(';FFMETADATA1\n[CHAPTER]\nTIMEBASE=1/1000\nSTART=0\nEND=4000\ntitle=Opening\n',encoding='utf8')
            film=p/'film.mkv'
            subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','testsrc2=s=320x180:d=8:r=24','-i',str(p/'source.srt'),
               '-i',str(p/'chapter.txt'),'-map','0:v','-map','1:s','-metadata:s:s:0','language=vie','-map_chapters','2',
               '-c:v','libx264','-c:s','srt',str(film)],check=True)
            data=embedded_subtitles(film,p,prefer='vi')
            rows,rep=analyze(data,8,{},chapter_zones(film,None))
            self.assertEqual(len(data),2)
            self.assertEqual(len(rows),1)
            self.assertEqual(rows[0]['text'],'Lan mở cửa.')
            self.assertEqual(rep['zones'],[[0.,4.]])
if __name__=='__main__':unittest.main()
