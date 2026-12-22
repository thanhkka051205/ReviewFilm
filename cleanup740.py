"""Source-clock cleanup for a derived review. Never overwrite the original film/SRT."""
from __future__ import annotations
import json, math, re, unicodedata, subprocess
from pathlib import Path
from dataclasses import replace
from config import run_cancellable_subprocess, RenderCancelledError
from subtitle_workbench739 import Workbench, DOCUMENT, subtitle_text, _atomic_text

TAIL = re.compile(r'^(?:next (?:episode|time)(?: preview)?|preview of next episode|(?:giới thiệu|xem trước|đón xem) tập (?:sau|tiếp theo)|次回予告|次回[ :：]|下[一集期話话回]+预告|下集預告|예고편)',re.I)
LABEL = re.compile(r'^(?:(?:opening|ending)(?: (?:theme|credits?|song))?|end credits?|credits?|staff roll|trailer|teaser|preview|recap|previously on|op|ed|tóm tắt tập trước|nhạc (?:mở đầu|kết thúc|đầu phim|cuối phim)|オープニング|エンディング|前回のあらすじ|片[头頭尾]曲|前情提要|上集回顾|主題歌)(?:\s*[:：\-].*)?$',re.I)
MUSIC = re.compile(r'^(?:[♪♫♬🎵🎶]+.*|.*[♪♫♬🎵🎶]+$|music|instrumental|singing|nhạc(?: nền| không lời)?|tiếng nhạc|音楽|音乐|音樂|bgm|歌声|歌唱|歌曲)$',re.I)
CREDIT = re.compile(r'^(?:vietsub(?:\s*\(v\d+\)|\s+(?:by|bởi))?|việt\s*sắp|encode by|subteam|biên dịch\s*[:：]|dịch bởi|phụ đề bởi|xem phim(?: mới)?(?: tại)?|hoathinh3d(?:\.com)?|t[âa]n tu c[ôo] [đd][ộo]c(?: 3d)?|tập phim đã khép lại|字幕组|原作[:：]|監督[:：]|作画監督[:：]|製作[:：]|动画制作[:：]|3DCG[:：])',re.I)

def mark(text):
    return re.sub(r'<[^>]+>|\{[^}]*\}', '', unicodedata.normalize('NFKC',str(text))).strip(' \t\r\n【】()[]「」…:.!-～')

def line(c):
    return str(c.get('source') or c.get('text') or '').strip()

def overlap(a,b,zones):
    return any(a < y-.0001 and b > x+.0001 for x,y in zones)

def merge(zones):
    out=[]
    for a,b in sorted(zones):
        a,b=round(a,3),round(b,3)
        if b<=a: continue
        if out and a <= out[-1][1]+.001: out[-1][1]=max(out[-1][1],b)
        else: out.append([a,b])
    return out

def is_confirmed_intro(rows):
    # The supplied selection is a per-source edit, never a default for unrelated films.
    if len(rows)!=278: return False
    times=(12.020,14.440,15.860,16.800)
    return all(abs(float(c['start'])-t)<.085 for c,t in zip(rows,times)) and all(
        k in mark(line(c)) for c,k in zip(rows,('これで3人','よかったね','うーん')))

def repeated_preview(rows,duration):
    # Several consecutive matching dialogue lines in the main act, with similar timing.
    keys=[re.sub(r'[\W_]+','',mark(line(c)).casefold()) for c in rows]
    if duration<180 or len(rows)<14: return []
    for i in range(min(4,len(rows))):
        if rows[i]['start']>30: break
        hits=[j for j in range(i+6,len(keys)-3) if keys[i:i+4]==keys[j:j+4] and rows[j]['start']>max(95,duration*.18)]
        for j in hits[:8]:
            n=0
            while (j+n<len(rows) and i+n<j and rows[i+n]['end']<min(155,duration*.17)
                   and keys[i+n] and keys[i+n]==keys[j+n]
                   and abs(rows[i+n]['start']-rows[i]['start']-rows[j+n]['start']+rows[j]['start'])<2.5):
                n+=1
            if n>=4 and len(set(keys[i:i+n]))>=4 and sum(map(len,keys[i:i+n]))>=34 and rows[i+n-1]['end']-rows[i]['start']>=7:
                return [(0 if i==0 else rows[i]['start'],rows[i+n-1]['end'],'Trailer lặp lại thoại trong phim')]
    return []

def chapter_zones(path,stop):
    try:
        result=run_cancellable_subprocess(['ffprobe','-v','error','-show_chapters','-of','json',str(path)],cancel_event=stop,timeout=18)
        result=json.loads(result.stdout).get('chapters',[])
        out=[]
        for ch in result:
            name=mark(ch.get('tags',{}).get('title',''))
            a,b=float(ch['start_time']),float(ch['end_time'])
            if b-a<=300 and (LABEL.fullmatch(name) or TAIL.match(name) or MUSIC.fullmatch(name)):
                out.append((a,b,'Chương '+name[:80]))
        return out
    except RenderCancelledError: raise
    except (OSError,ValueError,KeyError,TypeError,RuntimeError,subprocess.SubprocessError):
        return []

def analyze(rows,duration,options,extra=()):
    """Return normalized cues and an audit of all decisions, times stay source-relative."""
    duration=float(duration)
    if not math.isfinite(duration) or duration<=0: raise ValueError('Thời lượng nguồn không hợp lệ.')
    audit={'input':len(rows),'changes':[],'warnings':[],'cuts':[],'removed':[]}
    data=[]
    for i,c in enumerate(rows,1):
        a,b=round(float(c['start']),3),round(float(c['end']),3)
        if not (math.isfinite(a) and math.isfinite(b) and 0<=a<b<=duration+.051 and a<duration):
            raise ValueError(f'Mốc SRT câu {i} ngoài phim hoặc đảo chiều. Kiểm tra đúng tập.')
        t=line(c)
        if not t:
            audit['changes'].append(f'Bỏ câu rỗng {i}');continue
        data.append(dict(start=a,end=min(b,duration),text=t,num=i))
    if any(c['start']<p['start'] for p,c in zip(data,data[1:])):
        data.sort(key=lambda c:c['start']);audit['changes'].append('Sắp xếp bản dựng theo thời gian')
    auto=options.get('clean740',True) is not False and options.get('skip','auto')=='auto'
    def add(a,b,reason):
        a,b=max(0.,round(a,3)),min(duration,round(b,3))
        if b>a: audit['cuts'].append(dict(start=a,end=b,reason=reason))
    if auto:
        for a,b,why in extra: add(a,b,why)
        n=int(options.get('head740') or 0)
        if not 0<=n<=150: raise ValueError('Chỉ định từ 0 đến 150 câu trailer đầu phim.')
        if not n and is_confirmed_intro(data): n=15
        if n:
            if n>=len(data):raise ValueError('Số câu trailer sẽ loại hết phụ đề. Hãy giảm số câu.')
            add(0,data[n-1]['end'],f'Trailer đã chọn · {n} câu đầu')
        for z in repeated_preview(data,duration):add(*z)
        last_song=None
        for c in data:
            a,b,t=c['start'],c['end'],mark(c['text'])
            edge=min(245,duration*.26)
            if a>=duration-edge and TAIL.match(t):
                # A preview marker cannot represent everything through EOF.
                # Extend only across consecutive, explicit preview labels.
                end=b
                for following in data:
                    if following['start']<b:continue
                    label=mark(following['text'])
                    if following['start']-end>2 or not (TAIL.match(label) or re.fullmatch(r'次は[.…。]*|Thông tin tập sau',label,re.I)):break
                    end=following['end']
                add(a,end,'Giới thiệu tập tiếp theo')
            elif MUSIC.fullmatch(t):
                if last_song is not None and 0<=a-last_song<5: a=last_song
                add(a,b,'Nhạc hoặc lời bài hát');last_song=b
            elif LABEL.fullmatch(t) or CREDIT.match(t):
                add(a,b,'Nhãn trailer, nhạc hoặc credit');last_song=None
            else: last_song=None
    if options.get('skip')=='manual':
        from scene_extractor import parse_exclude_ranges
        for a,b in parse_exclude_ranges(options.get('ranges',''),duration,.5):add(a,b,'Khoảng cắt thủ công')
    zones=merge((x['start'],x['end']) for x in audit['cuts'])
    audit['zones']=zones
    out=[]
    for c in data:
        idx=c.pop('num')
        if overlap(c['start'],c['end'],zones):
            # Keep speech straddling a chapter boundary if a usable part remains.
            segs=[(c['start'],c['end'])]
            for a,b in zones:
                segs=[z for x,y in segs for z in ((x,min(a,y)),(max(x,b),y)) if z[1]-z[0]>.001]
            if not segs or max(y-x for x,y in segs)<.35:
                audit['removed'].append(idx);continue
            c['start'],c['end']=max(segs,key=lambda z:z[1]-z[0])
            audit['changes'].append(f'Căn theo biên cắt câu {idx}')
        prev=out[-1] if out else None
        if prev and c['start']<prev['end']:
            if prev['text']==c['text']:
                prev['end']=max(prev['end'],c['end']);audit['changes'].append(f'Gộp bản trùng {idx}');continue
            if c['start']-prev['start']>=.25 and prev['end']-c['start']<=.20:
                prev['end']=c['start'];audit['changes'].append(f'Chỉnh chồng mốc ngắn trước câu {idx}')
            else:audit['warnings'].append(f'Câu {idx} chồng mốc, kiểm tra thoại đồng thời')
        if len(c['text'])/max(.001,c['end']-c['start'])>28:
            audit['warnings'].append(f'Câu {idx} có tốc độ đọc cao')
        out.append(c)
    audit['kept']=len(out)
    audit['excluded_seconds']=round(sum(b-a for a,b in zones),3)
    if data and not out: audit['warnings'].append('Tất cả câu bị loại, kiểm tra lại trước khi dựng.')
    return out,audit

def edited_source(host,p):
    """Prefer a saved review transcript unless the original SRT has since changed."""
    path=p/DOCUMENT
    if not path.is_file():return None
    doc=Workbench(host).load(p)
    if doc.get('stale_source') or not doc.get('cues'):return None
    raw=p/'input.srt'
    if raw.exists() and raw.stat().st_mtime_ns>path.stat().st_mtime_ns:return None
    return [{'start':c['start'],'end':c['end'],'text':c['source']} for c in doc['cues'] if c.get('source','').strip()] or None

def trim_windows(clips,zones):
    if not zones:return clips
    out=[]
    for c in clips:
        parts=[(c.start,c.end)]
        for a,b in zones:
            if b<=c.start or a>=c.end:continue
            parts=[z for x,y in parts for z in ((x,min(a,y)),(max(x,b),y)) if z[1]-z[0]>=.5]
        for a,b in parts:out.append(replace(c,index=len(out)+1,start=a,end=b))
    return out

def process(host,p,cfg,s,transcript,clips,stop,dest,cb):
    duration=host.state(p)['seconds']
    extra=[];note=''
    if s.get('clean740',True) and cfg.ad_skip_mode=='auto':
        extra=chapter_zones(cfg.input_video,stop)
        if s.get('music740',True):
            from music740 import music_regions
            extra_music,note=music_regions(cfg.input_video,duration,cfg.subtitle_audio_track,transcript,stop,p)
            extra.extend(extra_music)
    if s.get('head_owner740') and s['head_owner740']!=p.name:s=dict(s,head740=host.state(p).get('settings',{}).get('head740',0))
    clean,report=analyze(transcript,duration,s,extra)
    if '_zones741' in s:
        report['zones']=s['_zones741']
        report['excluded_seconds']=sum(b-a for a,b in report['zones'])
    report['music_scan']=note
    # Only compare a signed pair of OCR and speech tracks for this exact media.
    from subtitle732 import TRACK_FILES,digest,fingerprint,read_json,compare_tracks
    from script_generator import parse_srt_file
    for project in (dest,p):
        manifest=read_json(project/'_subtitle732'/'manifest.json',{}) or {}
        if not manifest or manifest.get('source')!=fingerprint(cfg.input_video):continue
        files={k:project/TRACK_FILES[k][0] for k in ('screen','speech')}
        meta=manifest.get('tracks',{})
        if not all(f.is_file() and digest(f)==meta.get(k,{}).get('sha256') for k,f in files.items()):continue
        scr,say=(parse_srt_file(files[k]) for k in ('screen','speech'))
        pairs=compare_tracks(scr,say)
        same=meta['screen'].get('settings',[''])[0]==meta['speech'].get('language','auto')
        from difflib import SequenceMatcher
        def norm(t):return re.sub(r'\W+','',t.casefold())[:500]
        differences=[]
        for c,item in zip(scr,pairs):
            if overlap(c['start'],c['end'],report['zones']):continue
            text=' '.join(say[idx-1]['text'] for idx in item['speech_ids'])
            if not text or (same and SequenceMatcher(None,norm(text),norm(c['text'])).ratio()<.42):
                differences.append(dict(start=c['start'],screen=c['text'],speech=text,reason='Lệch chữ' if text else 'Không khớp mốc'))
        report['alignment740']={'same_language':same,'screen_count':len(scr),'speech_count':len(say),'review':differences}
        if differences: report['warnings'].append(f'{len(differences)} mốc OCR / ASR cần nghe lại.')
        break
    report['clock']='Mốc video nguồn. Kiểm tra kỹ thuật, chưa xác minh nội dung thoại.'
    host.write_json(dest/'Kiem_tra_SRT.json',report)
    path=dest/'SRT_da_loc.srt'
    if clean:
        _atomic_text(path,subtitle_text({'cues':clean}))
    else:path.unlink(missing_ok=True)
    if transcript and not clean:raise ValueError('Bộ lọc không còn lời thoại. Xem Kiem_tra_SRT.json và giảm số câu cắt.')
    clips=trim_windows(clips,report['zones'])
    if not clips:raise ValueError('Không còn hình sau khi áp dụng khoảng cắt.')
    cb(.15,f"SRT {len(clean)}/{len(transcript)} câu · loại {report['excluded_seconds']:.1f}s · {len(report['warnings'])} cảnh báo. "+note)
    return clean,clips,report['zones']
