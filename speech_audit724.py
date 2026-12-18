"""ASR audit of actual final WAVs, never substitute ASR text for approved words.
Generated-only retakes are bounded, use the selected voice, and are accepted
only if the second recognition improves and the exact original clock is kept.
"""
from __future__ import annotations
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import copy, json, re, unicodedata
from uuid import uuid4
from config import check_cancelled, RenderCancelledError
from smart_review import write_json


def error_rate(expected,heard):
    from difflib import SequenceMatcher
    norm=lambda text:re.findall(r'[^\W_]+',unicodedata.normalize('NFC',text).casefold())
    a,b=norm(expected),norm(heard)
    edits=sum(max(j-i,l-k) for tag,i,j,k,l in SequenceMatcher(None,a,b,autojunk=False).get_opcodes() if tag!='equal')
    return edits/max(1,len(a)),edits


def auto_audit(cfg,tl,progress=None,stop=None,*,allow_retake=False):
    from studio_recording import digest
    from review_timeline import verify_narration, synthesize_script_audio, retime_segment_audio
    from studio_quota import warn
    import soundfile as sf
    import numpy as np
    out=cfg.output_dir/'speech_audit724.json'
    lines=tl.script.segments
    event=bool(tl.script.notes.get('story_engine729'))
    def signature():
        return [cfg.whisper_model,tl.script.language,[[s.segment_id,s.narration_text,digest(s.audio_path)] for s in tl.script.segments]] + (['align729'] if event else [])
    check_cancelled(stop)
    sig=signature()
    try:
        cached=json.loads(out.read_text(encoding='utf-8'))
        if cached.get('signature')==sig and cached.get('status')!='unavailable':return cached
    except (OSError,ValueError):pass
    report={'signature':sig,'status':'unavailable','retaken':[],'differences':[],'note':'ASR là đối chiếu âm thanh, không chứng minh tên/cốt truyện. Không thay lời đã duyệt.'}
    try:
        from faster_whisper import WhisperModel
        # Never initiate an unexpected multi-GB model download during export.
        from cpu738 import enabled
        # In CPU Studio, verify_narration acquires the shared ASR engine under its lock.
        engine=None if enabled() else WhisperModel(cfg.whisper_model,device='cpu',compute_type='int8',local_files_only=True)
        if progress:progress(0,'Nghe lại WAV bằng Whisper cục bộ')
        rows=verify_narration(cfg,tl,progress,cancel_event=stop,local_files_only=True,engine=engine,**({"align_words":True} if event else {}))
        report.update(status='checked',differences=rows)
    except RenderCancelledError:raise
    except Exception as exc:
        report['reason']=type(exc).__name__+' · Whisper cục bộ chưa sẵn sàng hoặc không đọc được WAV.'
        warn(report['reason']);write_json(out,report);return report
    # Do not modify a saved/external take, nor chase ASR spelling errors on a short name.
    if allow_retake and cfg.omnivoice.mode!='external' and not tl.script.notes.get('imported'):
        remaining={r[0]:r for r in rows}; count=0
        for i,old in enumerate(list(tl.script.segments)):
            check_cancelled(stop)
            row=remaining.get(old.segment_id)
            if not row or old.editorial.get('uploaded') or count>=6:continue
            before,edits=error_rate(row[1],row[2])
            if before<.30 or edits<2 or len(row[1].split())<4:continue
            count+=1
            try:
                with TemporaryDirectory(dir=cfg.output_dir) as td:
                    temp=Path(td)
                    new=replace(old,audio_path=None,actual_audio_sec=None,sub_timings=[],editorial=copy.deepcopy(old.editorial))
                    single=replace(tl.script,segments=[new])
                    trial_cfg=cfg.model_copy(update={'duration_mode':'auto','output_dir':temp})
                    synthesize_script_audio(single,cfg.omnivoice,temp,review_cfg=trial_cfg,cancel_event=stop,output_name_prefix='audit_'+uuid4().hex+'_')
                    target=old.actual_audio_sec
                    if not new.actual_audio_sec or not .83<=new.actual_audio_sec/target<=1.20:continue
                    retime_segment_audio(new,target,out_wav=temp/'fit.wav',cancel_event=stop)
                    wav,sr=sf.read(new.audio_path,dtype='float32')
                    n=round(target*sr)
                    if sr!=24000 or wav.ndim!=1 or abs(len(wav)-n)>sr*.035:continue
                    # Never truncate audible speech: only remove near-silent tail, or pad short end.
                    if len(wav)>n and np.max(np.abs(wav[n:]),initial=0)>.025:continue
                    fixed=temp/'exact.wav';sf.write(fixed,np.pad(wav[:n],(0,max(0,n-len(wav)))),sr)
                    new.audio_path=str(fixed);new.actual_audio_sec=n/sr
                    new.sub_timings=[{**x,'end_offset':min(new.actual_audio_sec,x['end_offset'])} for x in new.sub_timings if x['start_offset']<new.actual_audio_sec]
                    after_rows=verify_narration(trial_cfg,SimpleNamespace(script=single),cancel_event=stop,local_files_only=True,engine=engine,**({"align_words":True} if event else {}))
                    after_row=after_rows[0] if after_rows else None
                    after=error_rate(after_row[1],after_row[2])[0] if after_row else 0
                    if after>=before or before-after<.15:continue
                    dest=cfg.output_dir/'timeline_audio'/('audit724_'+uuid4().hex+'.wav');dest.parent.mkdir(exist_ok=True)
                    fixed.replace(dest);new.audio_path=str(dest)
                    tl.script.segments[i]=new;tl.recording[str(old.segment_id)]=digest(dest)
                    report['retaken'].append({'id':old.segment_id,'before_error':before,'after_error':after,'original_wav_retained':True})
                    if after_row:remaining[old.segment_id]=after_row
                    else:remaining.pop(old.segment_id,None)
            except RenderCancelledError:raise
            except Exception as exc:warn('Không đọc lại được câu '+str(old.segment_id)+'; giữ nguyên WAV.')
        report['differences']=list(remaining.values())
    if event:report['aligned_ids']=[s.segment_id for s in tl.script.segments if s.editorial.get('timing_basis')=='asr_exact_lexical_match']
    report['signature']=signature()
    report['status']='differences' if report['differences'] else 'checked_no_differences'
    report['suspect_count']=len(report['differences'])
    write_json(out,report)
    return report
