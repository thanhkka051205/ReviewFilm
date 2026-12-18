"""Optional local AudioSet classification. No model downloads at runtime."""
import json, threading
from pathlib import Path
import numpy as np
from config import check_cancelled, run_cancellable_subprocess, RenderCancelledError

ROOT=Path(__file__).resolve().parent/'vendor'/'music740'
MODEL='model.int8.onnx'
LABELS='class_labels_indices.csv'
LOCK=threading.Lock()
_engine=None

def ready():
    import importlib.util
    return all((ROOT/x).is_file() for x in (MODEL,LABELS)) and importlib.util.find_spec('sherpa_onnx') is not None

def engine(folder):
    import sherpa_onnx as so
    cfg=so.AudioTaggingConfig()
    cfg.model.zipformer.model=str(folder/MODEL)
    cfg.model.num_threads=2
    cfg.labels=str(folder/LABELS)
    cfg.top_k=20
    return so.AudioTagging(cfg)

def classify(model,samples):
    stream=model.create_stream()
    stream.accept_waveform(16000,samples)
    scores={v.index:float(v.prob) for v in model.compute(stream)}
    # AudioSet class 137 = Music, 0 = Speech, 1–5 = speech subtypes.
    return round(scores.get(137,0),4),round(max(scores.get(i,0) for i in range(6)),4)

def spans(predictions,duration,rows):
    from cleanup740 import line,mark,MUSIC,LABEL,overlap,merge
    speech=merge((float(c['start']),float(c['end'])) for c in rows
                 if line(c) and not (MUSIC.fullmatch(mark(line(c))) or LABEL.fullmatch(mark(line(c)))))
    runs=merge((a,b) for a,b,m,s in predictions if m>=.72 and s<.12 and not overlap(a,b,speech))
    edge=min(245,duration*.25)
    return [(a,b,'Nhạc đầu/cuối · Sherpa ONNX') for a,b in runs
            if b-a>=16 and (b<=edge or a>=duration-edge)]

def music_regions(video,duration,track,rows,stop,cache):
    global _engine
    if duration<80:return [],'Video ngắn, chỉ dò nhãn nhạc và chương.'
    if not ready():return [],'Chỉ dùng nhãn nhạc và chương. Cài thêm CAI_NHAC_740.bat để nghe nhạc đầu/cuối.'
    st=video.stat()
    sig=[str(video.name),st.st_size,st.st_mtime_ns,track,(ROOT/MODEL).stat().st_mtime_ns,'v1']
    path=cache/'audio_tags740.json'
    try:
        saved=json.loads(path.read_text(encoding='utf8')) if path.exists() else {}
        if saved.get('id')==sig:
            return spans(saved['tags'],duration,rows),'Dùng lại kết quả phân loại nhạc.'
        edge=min(245,duration*.25)
        tags=[]
        for offset in (0.,duration-edge):
            raw=run_cancellable_subprocess(['ffmpeg','-v','error','-nostdin','-ss',str(offset),'-i',str(video),
                '-map',f'0:a:{track}','-t',str(edge),'-ac','1','-ar','16000','-f','s16le','-'],cancel_event=stop,timeout=90)
            samples=np.frombuffer(raw.stdout,dtype='<i2').astype(np.float32)/32768
            for pos in range(0,len(samples),64000):
                check_cancelled(stop)
                block=samples[pos:pos+64000]
                if len(block)<32000:break
                with LOCK:
                    if _engine is None:_engine=engine(ROOT)
                    m,s=classify(_engine,block)
                t=offset+pos/16000
                tags.append([round(t,3),round(t+len(block)/16000,3),m,s])
        if not tags:raise ValueError('Không đọc được tiếng.')
        from subtitle732 import atomic_json
        atomic_json(path,{'id':sig,'tags':tags})
        return spans(tags,duration,rows),'Đã phân loại âm thanh hai đầu bằng Sherpa ONNX.'
    except RenderCancelledError:raise
    except Exception as exc:
        return [],f'Chưa phân loại được âm thanh ({type(exc).__name__}), chỉ lọc theo chương và phụ đề.'
