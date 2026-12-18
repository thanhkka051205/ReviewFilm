"""Full 54-cut resume/render smoke test with generated noncopyrighted motion and tone WAVs."""
from pathlib import Path
import sys,os,subprocess,json,threading,time
from unittest.mock import patch
root=Path(__file__).resolve().parents[1];os.chdir(root);sys.path.insert(0,str(root));sys.path.insert(0,str(root/'tests'))
from test_auto_review722 import AutoReview722
from script_generator import parse_srt_file
from studio_recording import digest
import studio_server as server
from review_timeline import Timeline
x=AutoReview722();x.setUp()
try:
    subprocess.run(['ffmpeg','-y','-v','error','-f','lavfi','-i','testsrc2=s=320x180:r=30:d=54','-c:v','libx264','-preset','ultrafast',str(x.source)],check=True,capture_output=True)
    cfg=x.make(54,seconds=.6,window=1.0);before=(x.p/'script.json').read_bytes();audio_hashes={str(s.segment_id):digest(s.audio_path) for s in x.tl.script.segments};start=time.monotonic()
    with patch.object(server,'new_script',side_effect=AssertionError('must reuse script')),patch('review_timeline.synthesize_script_audio',side_effect=AssertionError('must reuse WAV')):
        ans=server.single(x.p,dict(x.opts),'auto',lambda p,m:print(f'{p:.3f} {m}',flush=True),threading.Event())
    assert ans['draft'] and ans['pending_count']==54 and ans['automatic_review'],ans
    assert before==(x.p/'script.json').read_bytes()
    out=x.p/ans['film'];srt=parse_srt_file(x.p/ans['srt']);assert len(srt)==54,len(srt)
    tl=Timeline.load(x.p/'timeline.json');assert not any(c.approved for c in tl.cuts);assert audio_hashes=={str(s.segment_id):digest(s.audio_path) for s in tl.script.segments}
    data=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-of','json',str(out)]));video=next(s for s in data['streams'] if s['codec_type']=='video');audio=next(s for s in data['streams'] if s['codec_type']=='audio');assert int(video['nb_frames'])==972,video
    assert abs(float(video['duration'])-32.4)<.04 and abs(float(audio['duration'])-32.4)<.05
    print('PASS 54 cuts, 54 SRT cues, 972 frames, video/audio 32.4s, original script and 54 WAV hashes unchanged, 0 fabricated approvals, elapsed %.2fs'%(time.monotonic()-start))
finally:x.doCleanups()
