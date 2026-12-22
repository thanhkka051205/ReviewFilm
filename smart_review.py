"""V7.24: bounded editorial analysis, actual shot anchors, and output QA.

A shot boundary is a visual-change candidate, not semantic proof. Only locally
observed, timestamped evidence can authorize a non-contiguous multi-shot plan.
"""
from __future__ import annotations
import json
import math
import re
from pathlib import Path
from config import check_cancelled, RenderCancelledError


def shot_ranges(start, end, boundaries):
    points = [float(start)] + sorted({float(x) for x in boundaries if start + .18 < x < end - .18}) + [float(end)]
    # Suppress flash/double detections less than 0.35s apart. Never change source timebase.
    clean = [points[0]]
    for x in points[1:-1]:
        if x-clean[-1] >= .35 and end-x >= .35:
            clean.append(x)
    clean.append(points[-1])
    return [[round(a,3),round(b,3)] for a,b in zip(clean,clean[1:])]


def sample_times(start,end,boundaries):
    """Sample distinct shots, retaining coverage of the first and last angle."""
    shots=shot_ranges(start,end,boundaries)
    if len(shots)==1:
        return [round(start+(end-start)*f,3) for f in (.12,.48,.85)]
    if len(shots)>4:
        # Preserve first and last, choose two longest interior shots.
        shots=[shots[0], *sorted(sorted(shots[1:-1],key=lambda s:s[1]-s[0],reverse=True)[:2]),shots[-1]]
    return [round(a+(b-a)*.5,3) for a,b in shots]


def refine_motion_boundaries(path, boundaries, length, rect=None, stop=None):
    """Conservative motion compensation on candidate cuts; preserve uncertain cuts.

    Only suppress an abrupt score when optical flow maps the prior picture to
    the following picture with extremely low residual and near-identical color.
    Cap the extra work for long movies; unexamined candidates remain untouched.
    """
    import cv2
    import numpy as np
    cap=cv2.VideoCapture(str(path)); rejected=[]; checked=0
    try:
        if not cap.isOpened():return list(boundaries),{'checked':0,'motion_merges':[]}
        picks=set(np.linspace(0,len(boundaries)-1,min(96,len(boundaries))).round().astype(int)) if boundaries else set()
        def frame(t):
            cap.set(cv2.CAP_PROP_POS_MSEC,max(0,min(length-.05,t))*1000)
            ok,f=cap.read()
            if not ok:return None
            if rect:
                w,h,x,y=rect;f=f[y:y+h,x:x+w]
            if not f.size:return None
            return cv2.resize(f,(160,90),interpolation=cv2.INTER_AREA)
        for i,t in enumerate(boundaries):
            if i not in picks:continue
            check_cancelled(stop)
            a,b=frame(t-.12),frame(t+.12)
            if a is None or b is None:continue
            checked+=1
            ga,gb=(cv2.cvtColor(f,cv2.COLOR_BGR2GRAY) for f in (a,b))
            if min(float(ga.std()),float(gb.std()))<12:continue
            # Scene cuts can have similar brightness; insist on histogram and spatial consistency.
            ha=cv2.calcHist([a],[0,1,2],None,[8,8,8],[0,256]*3);hb=cv2.calcHist([b],[0,1,2],None,[8,8,8],[0,256]*3)
            cv2.normalize(ha,ha);cv2.normalize(hb,hb)
            if cv2.compareHist(ha,hb,cv2.HISTCMP_BHATTACHARYYA)>.10:continue
            flow=cv2.calcOpticalFlowFarneback(gb,ga,None,.5,3,15,3,5,1.2,0)
            xx,yy=np.meshgrid(np.arange(160,dtype=np.float32),np.arange(90,dtype=np.float32))
            warped=cv2.remap(ga,xx+flow[:,:,0],yy+flow[:,:,1],cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE)
            delta=np.abs(warped[8:-8,8:-8].astype(np.float32)-gb[8:-8,8:-8].astype(np.float32))
            if float(delta.mean())<3.5 and float(np.quantile(delta,.90))<8:
                rejected.append(t)
    finally:cap.release()
    return [t for t in boundaries if t not in rejected],{'checked':checked,'motion_merges':rejected}


def get_shot_map(cfg, stop=None):
    from scene_extractor import detect_scene_changes, get_video_duration
    from studio_quota import cache, progress
    p=Path(cfg.input_video); st=p.stat()
    stamp=[str(p.resolve()),st.st_size,st.st_mtime_ns, list(cfg.video.content_rect or []), min(cfg.clips.scene_threshold,.15), 'shot724-v2']
    length=get_video_duration(p)
    from studio_quota import option740
    fast=bool(option740("fast740"))
    if fast:stamp.append("quick-6fps-v1")
    def scan():
        raw=detect_scene_changes(p,min(cfg.clips.scene_threshold,.15),stop,force_ffmpeg=True,content_rect=cfg.video.content_rect,sample_fps=6 if fast else 12)
        try:
            if fast:boundaries,stats=raw,{"checked":0,"motion_merges":[],"mode":"quick-6fps"}
            else:boundaries,stats=refine_motion_boundaries(p,raw,length,cfg.video.content_rect,stop)
        except RenderCancelledError:raise
        except Exception:
            boundaries,stats=raw,{'checked':0,'motion_merges':[],'warning':'Motion refinement unavailable; retain raw cut candidates.'}
        return {'boundaries':boundaries,'motion':stats,'raw_candidate_count':len(raw)}
    found=cache('shot724',stamp,scan,accept=lambda x:isinstance(x,dict) and 'boundaries' in x,reuse=True)
    ranges=shot_ranges(0,length,found['boundaries'])
    result={'source':stamp,'duration':length,'boundaries':[a for a,b in ranges[1:]],'motion':found['motion'],'raw_candidate_count':found['raw_candidate_count'],'method':'FFmpeg scene change, 6 fps' if fast else 'FFmpeg scene change, 12 fps + conservative optical flow; merge changes < 0.35s; candidates only'}
    progress(f'Góc máy: {len(ranges)} khoảng hình ứng viên; nhóm dữ liệu theo mốc chuyển thật.')
    return result


def visual_observations(text, allowed_times):
    from source_context import _frame
    bits=_frame.split(text or '')
    return [(float(t),line.strip()) for t,line in zip(bits[1::2],bits[2::2]) if line.strip() and any(abs(float(t)-float(a))<=.015 for a in allowed_times)]


def anchor_for(quote,when,item):
    from source_context import contains_quote, fold
    if not isinstance(quote,str) or not quote.strip() or len(quote)>160 or type(when) not in (int,float) or not math.isfinite(when):
        return None
    for t,line in visual_observations(item.get('visual_description',''),item.get('sample_times_sec',[])):
        if abs(t-when)<=.015 and contains_quote(fold(quote),line):
            return t
    return None


def plan_shots(proposal,item,length,fps,low,high):
    """Use 2-3 distinct actual angles with a quote for each. No borrowed shots.

    Return exact frame-sized intervals or no plan. Never force cuts if the
    speech is too short, anchors are absent, or available material is insufficient.
    """
    if length < 1.8 or not isinstance(proposal,dict) or proposal.get('unsupported'):
        return []
    anchors=proposal.get('shot_anchors')
    if not isinstance(anchors,list) or not 2<=len(anchors)<=3:
        return []
    chosen=[]
    for row in anchors:
        if not isinstance(row,dict):return []
        t=anchor_for(row.get('quote'),row.get('time'),item)
        if t is None:return []
        shot=next(((max(low,a),min(high,b)) for a,b in item.get('shot_ranges',[]) if a<=t<b),None)
        if not shot or not shot[0]<=t<shot[1] or (chosen and shot[0]<chosen[-1][1]-1e-6):return []
        chosen.append((*shot,t))
    total=round(length*fps)
    caps=[max(0,math.floor((b-a+.00001)*fps)) for a,b,t in chosen]
    minimum=max(1,round(.60*fps))
    if any(c<minimum for c in caps) or total<minimum*len(caps) or sum(caps)<total:return []
    alloc=[minimum]*len(caps)
    for _ in range(total-sum(alloc)):
        possible=[i for i in range(len(caps)) if alloc[i]<caps[i]]
        idx=min(possible,key=lambda i:(alloc[i]/max(1,caps[i]),i))
        alloc[idx]+=1
    out=[]
    for (a,b,t),n in zip(chosen,alloc):
        d=n/fps; x=max(a,min(t-d*.42,b-d)); y=x+d
        if x<low-.001 or y>high+.001 or not x-.001<=t<=y+.001:return []
        out.append([round(x,3),round(y,3)])
    return out


def source_analysis(transcript,visuals,source_kind,source_name,rect=None):
    """Conservative multi-signal source diagnosis; not a trained classifier.

    Never discard audio just from a name or a vertical container. Only label
    an ASR track as probable prior commentary on repeated explicit signals.
    """
    lines=[str(x.get('text','')).casefold() for x in transcript or []]
    review_re=re.compile(r'\b(?:bộ phim này|tập phim này|video này|review phim|tóm tắt phim|các bạn đang xem|đăng ký kênh|nhấn theo dõi|hẹn gặp lại|trong tập trước)\b',re.I)
    hit=sum(bool(review_re.search(t)) for t in lines)
    texts=[str(x).casefold() for x in (visuals or {}).values()]
    visual_hits=sum(bool(re.search(r'(?:lời dẫn cũ|phụ đề lời bình|chữ thuyết minh|review cũ|narrator captions|review captions)',x)) for x in texts)
    hard=sum(bool(re.search(r'\bsub\s*[:：]?\s+[^\s]',x,re.I)) for x in texts)
    name_hint=bool(re.search(r'(?:review|recap|tóm tắt|thuyết minh|lồng tiếng|[_ .-]nh[aá]p)',source_name,re.I))
    prior=(hit>=3 and (visual_hits>=2 or name_hint)) or (hit>=2 and visual_hits>=3)
    if 'nguồn đã lồng tiếng' in source_kind.casefold(): kind='declared_dubbed'
    elif prior and source_kind!='SRT đính kèm':kind='probable_review'
    elif prior or name_hint or rect:kind='possibly_edited'
    elif hard:kind='hard_subtitles_detected'
    else:kind='unknown_or_original'
    return {'kind':kind,'source_kind':source_kind,'narrator_phrase_count':hit,'visual_narrator_count':visual_hits,'hard_subtitle_observation_count':hard,'filename_hint':name_hint,'stable_matte':bool(rect),'certainty':'heuristic, not proof','instruction':('ASR có dấu hiệu là lời bình cũ. Không coi là lời thoại nhân vật, không gán người nói. Đối chiếu hình/chữ thoại, ghi thiếu căn cứ.' if kind in ('probable_review','declared_dubbed') else 'Nguồn có thể đã biên tập; giữ đúng bản cắt, không suy đoán tình tiết ngoài nguồn.')}


def write_json(path,data):
    path=Path(path);tmp=path.with_suffix(path.suffix+'.tmp')
    tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8');tmp.replace(path)


def final_qa(cfg,timeline,output,issues,stop=None):
    """Verify area relative to intended aspect fit, not arbitrary 100% fill."""
    import cv2
    import numpy as np
    from content_frame import infer_content_rect
    from video_assembler import _probe_streams
    streams=_probe_streams(output,stop)
    video=next(x for x in streams if x['codec_type']=='video')
    audio=next((x for x in streams if x['codec_type']=='audio'),{})
    cap=cv2.VideoCapture(str(output)); frames=[]
    try:
        n=int(cap.get(cv2.CAP_PROP_FRAME_COUNT)); w=int(cap.get(cv2.CAP_PROP_FRAME_WIDTH));h=int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        for i in np.linspace(.03,.97,24):
            check_cancelled(stop);cap.set(cv2.CAP_PROP_POS_FRAMES,min(max(0,n-1),round(i*n)));ok,f=cap.read()
            if ok:
                scale=min(1,640/max(f.shape[:2]));frames.append(cv2.resize(f,(round(f.shape[1]*scale),round(f.shape[0]*scale)),interpolation=cv2.INTER_AREA))
    finally:cap.release()
    orig=cv2.VideoCapture(str(cfg.input_video))
    try: sw=int(orig.get(cv2.CAP_PROP_FRAME_WIDTH));sh=int(orig.get(cv2.CAP_PROP_FRAME_HEIGHT))
    finally:orig.release()
    if cfg.video.content_rect:sw,sh=cfg.video.content_rect[:2]
    expected=min((sw/sh)/(w/h),(w/h)/(sw/sh)) if min(sw,sh,w,h)>0 else None
    rect=infer_content_rect(frames) if len(frames)>=8 else None
    measured=(rect[0]*rect[1]/(frames[0].shape[0]*frames[0].shape[1])) if rect else None
    # A deeply nested stable matte may be too small for conservative crop inference.
    # Also measure the active bounding box across the sample (sparse text excluded).
    if len(frames)>=8:
        masks=np.asarray([(f.max(axis=2)>25) for f in frames]); active=np.quantile(masks.mean(axis=2),.70,axis=0)>.12; active_x=np.quantile(masks.mean(axis=1),.70,axis=0)>.12
        if active.any() and active_x.any():
            yy=np.flatnonzero(active);xx=np.flatnonzero(active_x); bounding=float((yy[-1]-yy[0]+1)*(xx[-1]-xx[0]+1)/(masks.shape[1]*masks.shape[2]));measured=min(measured,bounding) if measured is not None else bounding
    expected_frames=round(sum(s.actual_audio_sec for s in timeline.script.segments)*cfg.video.fps)
    from config import review_intro_duration
    expected_frames+=round(review_intro_duration(cfg)*cfg.video.fps)
    actual_frames=int(video.get('nb_frames') or n or 0)
    failures=[]; warnings=[]
    if w!=cfg.video.width or h!=cfg.video.height:failures.append('Sai kích thước video xuất.')
    if abs(actual_frames-expected_frames)>1:failures.append('Sai số khung hình so với WAV.')
    if not audio:failures.append('File xuất thiếu luồng âm thanh.')
    try:
        av=abs(float(video['duration'])-float(audio['duration']))
        if av>max(.10,2/cfg.video.fps):failures.append('Hình và tiếng lệch thời lượng.')
    except (KeyError,ValueError,TypeError):av=None;warnings.append('Không đo được độ lệch A/V.')
    if expected is not None and measured is not None and measured<expected*.70 and measured<.55:
        if rect is not None: failures.append('Vùng hình thực tế quá nhỏ so với tỷ lệ nguồn. Có thể còn viền đen lồng nhau.')
        else: warnings.append('Vùng sáng nhỏ; có thể do cảnh tối. Chưa đủ bằng chứng viền đen ổn định để chặn xuất.')
    if measured is None:warnings.append('Chưa đo được diện tích vùng hình (khung tối/tĩnh hoặc thiếu mẫu).')
    if issues:warnings.append('Có khoảng tối/tĩnh; anime có thể cố ý dùng tranh tĩnh. Không tự thay cảnh.')
    repeated=[]
    # Sample perceptual similarity only; recurring reaction shots or static anime can be intentional.
    if len(frames)>3:
        tiny=[cv2.resize(cv2.cvtColor(f,cv2.COLOR_BGR2GRAY),(32,18),interpolation=cv2.INTER_AREA).astype(np.float32) for f in frames]
        for j in range(3,len(tiny)):
            i=min(range(j-2),key=lambda i:float(np.mean(np.abs(tiny[i]-tiny[j]))))
            if float(np.mean(np.abs(tiny[i]-tiny[j])))<2 and float(tiny[j].std())>9:
                repeated.append([i,j])
        if repeated:warnings.append('Một số khung mẫu không liền nhau rất giống nhau; có thể là góc quay lặp có chủ ý.')
    report={'sample_repeat_candidates':repeated,'opening_match':timeline.cuts[0].match if timeline.cuts else '', 'pending_visual_count':sum(not c.approved and not c.match.startswith('AI ·') for c in timeline.cuts),'status':'technical_failure' if failures else ('warning' if warnings else 'technical_pass'),'expected_area_ratio':expected,'measured_active_area_ratio':measured,'samples':len(frames),'expected_frames':expected_frames,'actual_frames':actual_frames,'av_difference_seconds':av,'source_time_order_checked':True,'semantic_alignment':'not independently proven; see sentence audit and evidence','dark_static_intervals':issues,'failures':failures,'warnings':warnings,'multi_shot_sentences':sum(bool(getattr(c,'shots',[])) for c in timeline.cuts)}
    write_json(cfg.output_dir/'video_qa724.json',report)
    return report
