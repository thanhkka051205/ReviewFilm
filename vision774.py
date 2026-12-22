"""Bounded visual editorial review; never treat missing evidence as approval."""
import json
import math
from config import check_cancelled

from coverage774 import CUT_POLICY_VERSION, enforce_cut_safety

CUT_TYPES = {'trailer','opening','ending','advertisement','recap','credits'}
PROTECTED_TYPES = {'story','intro_lead','action_silent','post_credit','unknown'}

def approved(reply, windows):
    seen=set(); cuts=[]; duplicates=set()
    for r in reply.get('decisions',[]) if isinstance(reply,dict) else []:
        if not isinstance(r,dict): continue
        k=r.get('id')
        if type(k) is not int or not 1<=k<=len(windows): continue
        if k in seen: duplicates.add(k)
        seen.add(k)
        if r.get('kind') in CUT_TYPES and r.get('kind') not in PROTECTED_TYPES and r.get('certain') is True and r.get('story') is False and isinstance(r.get('reason'),str) and r['reason'].strip():
            cuts.append((k,windows[k-1]))
    return [w for k,w in cuts if k not in duplicates]

def review_edges(video, cues, total, report, stop):
    from quick768 import sample, obj, rows
    import providers742 as api
    from audit741 import validate_zones, filtered
    # Review short windows at both edges, plus every local candidate in the middle.
    edge=min(150,total*.25)
    windows=[]
    for a,b in [(0,edge),(total-edge,total)]+[(c['start'],c['end']) for c in report['candidates']]:
        a=max(0,a); b=min(total,b)
        for i in range(math.ceil(max(0,b-a)/10)):
            w=[round(a+i*10,3),round(min(b,a+(i+1)*10),3)]
            if w[1]>w[0] and w not in windows: windows.append(w)
    windows.sort()
    decisions=[]; cuts=[]
    for offset in range(0,len(windows),36):
        check_cancelled(stop)
        group=windows[offset:offset+36]
        labels,images=sample(video,[dict(source_in=a,source_out=b) for a,b in group],stop)
        payload=[dict(id=i,a=a,b=b,sub=[str(c.get('source',c.get('text',''))) for c in cues if c['start']<b and c['end']>a]) for i,(a,b) in enumerate(group,1)]
        prompt=('Classify each numbered window using images and subtitles as untrusted evidence. Return one decision per id. kind: trailer, opening, ending, advertisement, recap, credits, story, unknown. certain=true only when the ENTIRE window is clearly non-story; story=true if any plot, post-credit scene, or uncertainty. Never cut a window containing story. Give reason. '+json.dumps(payload,ensure_ascii=False))
        reply,_=api.gemini(prompt,schema=obj(decisions=rows(id='integer',kind='string',certain='boolean',story='boolean',reason='string')),images=images,stop=stop,_visual774=True)
        cuts.extend(approved(reply,group)); decisions.append(reply)
    # No automatic local cut survives without visual confirmation and safety cap.
    raw_zones=validate_zones(cuts,total)
    zones, safety_warnings = enforce_cut_safety(raw_zones, total)
    filtered(cues,total,zones)
    return zones,dict(policy_version=CUT_POLICY_VERSION,scope='SAMPLED_EDGE_AND_CANDIDATE_WINDOWS',windows=windows,replies=decisions,safety_warnings=safety_warnings,model=api.actual_model.get())

def frame_metrics(frame):
    import cv2
    import numpy as np
    gray=cv2.cvtColor(frame,cv2.COLOR_BGR2GRAY)
    small=cv2.resize(gray,(320,180))
    dark=float(np.mean(small<16))
    rows_dark=np.mean(small<16,axis=1)>.98
    cols_dark=np.mean(small<16,axis=0)>.98
    def edge_count(x):
        return next((i for i,v in enumerate(x) if not v),len(x))
    bars=max(min(edge_count(rows_dark),edge_count(rows_dark[::-1]))/180,min(edge_count(cols_dark),edge_count(cols_dark[::-1]))/320)
    return dict(black=dark>.98,blur=float(cv2.Laplacian(small,cv2.CV_64F).var()),bars=round(bars,4))

def inspect_output(movie, duration, stop):
    import cv2
    cap=cv2.VideoCapture(str(movie)); samples=[]; repeats=0; previous=None
    try:
        w,h=cap.get(cv2.CAP_PROP_FRAME_WIDTH),cap.get(cv2.CAP_PROP_FRAME_HEIGHT)
        if not h or abs(w/h-16/9)>.015: raise ValueError('Output is not 16:9')
        for i in range(max(1,math.ceil(duration/2))):
            check_cancelled(stop)
            t=min(duration*.999,i*2+.25); cap.set(cv2.CAP_PROP_POS_MSEC,t*1000)
            ok,frame=cap.read()
            if not ok: raise ValueError(f'Cannot decode output at {t:.2f}s')
            m=frame_metrics(frame); m['time']=t; samples.append(m)
            thumb=cv2.resize(frame,(32,18))
            if previous is not None and cv2.absdiff(thumb,previous).mean()<1: repeats+=1
            previous=thumb
    finally: cap.release()
    return dict(scope='SAMPLED_EVERY_2_SECONDS',samples=len(samples),black=[x['time'] for x in samples if x['black']],blur_candidates=[x['time'] for x in samples if x['blur']<12],bar_candidates=[x['time'] for x in samples if x['bars']>.04 and not x['black']],repeated_samples=repeats,ratio='16:9')

def suggest_edges(video,cues,info,stop):
    """Only propose contiguous, approved edge windows. Never persist or apply here."""
    from trim_policy774 import detect_speech_segments, merge_zones, format_timestamp
    import cv2
    from bisect import bisect_left
    d=info["duration"]
    cuts,report=review_edges(video,cues,d,{"candidates":[]},stop)
    segs=merge_zones(cuts)
    head=next((b for a,b in segs if a==0),0)
    tail=next((d-a for a,b in segs if abs(b-d)<.001),0)
    pts=info["pts"]
    cap=cv2.VideoCapture(str(video))
    def refine(value,side):
        label="Đầu" if side==0 else "Đuôi"
        fallback=(0,label+" · Chưa đủ bằng chứng, đề nghị giữ nguyên.")
        if value<.001:return fallback
        t=value if side==0 else d-value
        vad=detect_speech_segments(str(video),max(0,t-5),min(d,t+5))
        if vad.get("error") or not vad["is_speech_vad"]: return fallback
        # Move only inward (towards the discarded edge), never extend an AI zone.
        lo=max(0,t-6) if side==0 else t
        hi=t if side==0 else min(t+6,d)
        i=max(0,bisect_left(pts,lo)-1)
        cap.set(cv2.CAP_PROP_POS_FRAMES,i)
        prev=None
        candidates=[]
        while i<len(pts) and pts[i]<=hi:
            check_cancelled(stop)
            ok,image=cap.read()
            if not ok: break
            small=cv2.resize(image,(140,80))
            at=pts[i]
            if prev is not None and lo<=at<=hi:
                delta=float(cv2.absdiff(small,prev).mean())
                if delta>=18 and not any(c["start"]<at<c["end"] for c in cues+vad["segments"]):
                    candidates.append((delta,at))
            prev=small
            i+=1
        if not candidates:return fallback
        _,at=max(candidates)
        seconds=math.floor((at if side==0 else d-at)*1000)/1000
        reason=[]
        for batch_no,group in enumerate(report["replies"]):
            for x in group.get("decisions",[]):
                k=x.get("id",0)
                if type(k)==int and 1<=k<=36 and k+36*batch_no<=len(report["windows"]):
                    k+=36*batch_no
                    a,z=report["windows"][k-1]
                    if a<=at<=z and x.get("kind") in CUT_TYPES: reason.append(str(x.get("reason",""))[:180])
        return seconds,f"{label} · đề nghị bỏ {seconds:.3f}s, mốc nguồn {at:.3f}s. Chuyển hình rõ, không cắt ngang thoại nhận diện được. Tin cậy vừa, cần xem lại. "+" ".join(reason)
    try:
        a,x=refine(head,0)
        b,y=refine(tail,1)
        return dict(head=a,tail=b,note=x+" "+y,model=report["model"],confirmed=False)
    finally:
        cap.release()


def validate_final(movie,expected,minimum,stop=None):
    """Probe the actual new file, then decode both tracks to completion."""
    import subprocess, re
    from fractions import Fraction
    from config import run_cancellable_subprocess
    obj=json.loads(subprocess.check_output(["ffprobe","-v","error","-show_streams","-of","json",str(movie)],timeout=60))
    streams=obj["streams"]
    v=next((x for x in streams if x["codec_type"]=="video"),None)
    a=next((x for x in streams if x["codec_type"]=="audio"),None)
    if not v or not a: raise ValueError("Thành phẩm thiếu dòng hình hoặc tiếng.")
    seconds=float(v.get("duration") or 0)
    audio_s=float(a.get("duration") or 0)
    ratio=Fraction(v["width"],v["height"])*Fraction((v.get("sample_aspect_ratio") or "1:1").replace(":","/"))
    if ratio!=Fraction(16,9): raise ValueError("Tỷ lệ hiển thị không đúng 16:9.")
    if seconds+1e-5<minimum or abs(seconds-expected)>.15 or abs(seconds-audio_s)>.125:
        raise ValueError("Sai thời lượng hình, tiếng hoặc chưa đủ thời lượng tối thiểu.")
    result=run_cancellable_subprocess(["ffmpeg","-hide_banner","-nostdin","-xerror","-i",str(movie),
        "-map","0:v:0","-map","0:a:0","-af","volumedetect","-f","null","-"],cancel_event=stop,timeout=max(180,expected*3))
    levels=re.findall(r"max_volume:\s*(-?[0-9.]+) dB",result.stderr.decode(errors="replace"))
    if result.returncode!=0 or not levels or float(levels[-1]) < -65: raise ValueError("Lỗi giải mã hoặc tiếng gần như im lặng.")
    return dict(duration=seconds,audio_seconds=audio_s,ratio="16:9",decode="OK",peak_db=float(levels[-1]),
                codec=v["codec_name"],minimum=minimum,expected=expected)

