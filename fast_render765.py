"""Single-generation H.264 render for review timelines, followed by a lossless video remux."""
from uuid import uuid4
from contextlib import nullcontext
import math
import os
import subprocess
import time
import hashlib

from config import check_cancelled, run_cancellable_subprocess
from subtitle732 import fingerprint, atomic_json, read_json
from batch741 import base, digest


def file_hash(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


class FastRenderError(ValueError):
    pass


def groups(parts, streams, height):
    """Constrain simultaneous input decoders, Windows command size and memory."""
    import cpu738
    memory = cpu738.available_gib() or 2
    pixels = max([height * height] + [x.get('width',1)*x.get('height',1)
                 for rows in streams.values() for x in rows if x.get("codec_type") == 'video'])
    limit = 8 if memory >= 6 and pixels < 2600000 else 4
    if pixels >= 7000000 or memory < 3:
        limit = 2
    for start in range(0, len(parts), limit):
        yield parts[start:start+limit]


def check_clock(file, expected, fps, stop):
    """No re-decode. Check the timestamp and count of every video packet (B frames disabled)."""
    check_cancelled(stop)
    result = run_cancellable_subprocess(
        ["ffprobe", "-v","error","-select_streams","v:0","-show_entries","packet=pts_time",
         "-of","csv=p=0",str(file)], cancel_event=stop, text=True, timeout=90)
    count = 0
    for line in result.stdout.splitlines():
        if not line.strip():
            continue
        t = float(line.split(",")[0])
        if not math.isfinite(t) or abs(t - count/fps) > .001:
            raise FastRenderError(f"Lệch mốc hình số {count+1}.")
        count += 1
    if count != expected:
        raise FastRenderError(f"Thiếu hoặc thừa hình ({count}/{expected}).")


def build(b, paths, source, streams, parts, w, h, vf, assfile, enc, total, folder, stop, cb, *, tuning_root=None, tuning_stats=None):
    from output741 import command, FPS
    from video_assembler import _probe_streams
    from editing742 import visual
    from tts_omnivoice import _ffmpeg_atempo_chain
    import cpu738, studio_quota
    o = b["opts"]
    track = o["subtitle_audio_track"]
    with_sound = o["original"] > 0
    cache = base(b, paths[0]) / "groups765"
    cache.mkdir(exist_ok=True)
    ids = {p:fingerprint(file) for p,file in source.items()}
    clock = reused = 0
    width = max(1, min(8, cpu738.cores() // max(1,min(o.get("workers",1),len(b["rows"])))))
    chain = []
    import cpu_render768 as tuner
    videos = [v for rows in streams.values() for v in rows if v.get("codec_type") == "video"]
    largest = max([w*h] + [int(v.get("width") or 0) * int(v.get("height") or 0) for v in videos])
    h264_input = bool(videos) and all(v.get("codec_name") == "h264" for v in videos)
    base_policy, alternate = tuner.candidates(min(4, width), width, cpu738.available_gib() or 0, largest, h264=h264_input)
    hardware = enc[1] != "libx264"
    if not hardware:
        enc = ["-c:v","libx264","-pix_fmt","yuv420p","-crf","18","-preset","veryfast","-threads",str(width)]
    can_tune = not hardware and tuning_root is not None and tuner.automatic() and total >= tuner.MIN_SECONDS and len(parts) >= 8
    stamp = tuner.executable_stamp() if can_tune else None
    profiles = {}
    measured = False
    timed_frames = timed_groups = 0
    timed_seconds = 0.0
    if abs(sum(r["frames"] for p,ep,r in parts)/FPS - total) > .0005:
        raise FastRenderError("Tổng số khung hình không khớp timeline.")
    # All groups depend on stylesheet settings; only affected groups depend on a changed cue.
    from ass_cache767 import dependencies, group_key
    track_ass = dependencies(assfile) if o.get("burn_sub", True) else None
    for group in groups(parts, streams, max(w,h)):
        check_cancelled(stop)
        inputs, graphs, facts = [], [], []
        frames = 0
        for i,(p,ep,r) in enumerate(group):
            dur = r["b"]-r["a"]
            cnt = r["frames"]
            if dur <= 0 or cnt <= 0:
                raise FastRenderError("Cảnh quá ngắn.")
            length = cnt/FPS
            speed = length/dur
            seek,limit=r["a"],dur
            padding=length
            if o.get("mode")=="review":
                from trim_policy774 import decode_bounds
                seek,limit=decode_bounds(source[p],r["a"],r["b"])
                if length>dur+1/FPS+.0001:raise FastRenderError("Thiếu hình cho câu kể.")
                padding=1/FPS
            inputs += ["-ss",seek,"-t",limit,"-threads","1","-i",source[p]]
            effect = visual({**o,**r},w,h)
            # Each filter branch must have unique labels in a shared graph.
            effect = effect.replace("747]",f"747_{i}]")
            facts.append([p.name,ids[p],r["a"],r["b"],cnt,effect,seek,limit])
            filters = (f"[{i}:v:0]setpts=(PTS-STARTPTS)*{speed:.9f},fps={FPS},"
                       f"{effect},tpad=stop_mode=clone:stop_duration={padding},trim=end_frame={cnt},"
                       f"format=yuv420p,settb=1/{FPS},setpts=N")
            if o["transition"] == "fade" and length>.5:
                filters += f",fade=in:0:3,fade=out:{cnt-3}:3"
            graphs.append(filters+f"[v{i}]")
            if with_sound:
                count = sum(s["codec_type"]=="audio" for s in streams[p])
                if (count and track>=count) or not .25<=speed<=4:
                    raise FastRenderError("Rãnh âm hoặc tốc độ không phù hợp.")
                af = (f"[{i}:a:{track}]"+_ffmpeg_atempo_chain(1/speed)+",aresample=48000,"
                      "aformat=sample_fmts=s16:channel_layouts=stereo,apad" if count
                      else "anullsrc=r=48000:cl=stereo")
                graphs.append(f"{af},atrim=end_sample={cnt*(48000//FPS)},asetpts=N/SR/TB[a{i}]")
            frames += cnt
        n = len(group)
        # ASS events are in absolute time, even when the current group starts late.
        graphs.append("".join(f"[v{i}]" for i in range(n))+
                      f"concat=n={n}:v=1:a=0,settb=1/{FPS},setpts=N+{clock},{vf},setpts=N[outv]")
        if with_sound:
            graphs.append("".join(f"[a{i}]" for i in range(n))+f"concat=n={n}:v=0:a=1[outa]")
        overlay = [o["mask"], group_key(track_ass, clock, frames, FPS) if track_ass else None]
        name = digest("groups767-1", facts, overlay, clock, w, h, track, with_sound,
                      enc, o["transition"], FPS, b.get("generation",{}).get(paths[0].name,{}).get("8"))
        dest = cache / (name+".mov")
        proof = cache / (name+".json")
        prior = read_json(proof,{}) or {}
        valid = (isinstance(prior, dict) and dest.is_file() and prior.get("codec") and
                 prior.get("sha256") and prior["sha256"] == file_hash(dest))
        if not valid:
            temp = cache / (name+"_"+uuid4().hex[:8]+".partial.mov")
            sound = ["-map","[outa]","-ar","48000","-ac","2","-c:a","pcm_s16le"] if with_sound else ["-an"]
            args = [*inputs,"-filter_complex_threads",str(min(4,width)),"-filter_complex",";".join(graphs),
                    "-map","[outv]",*sound,*enc,"-bf","0","-r",str(FPS),"-video_track_timescale",
                    str(FPS*1000),"-t",frames/FPS,temp]
            if os.name=="nt" and len(subprocess.list2cmdline(list(map(str,args)))) > 30000:
                raise FastRenderError("Lệnh FFmpeg quá dài.")
            try:
                session = studio_quota.session(dict(gpu740=True),paths[0]/"_ai_cache",stop,lambda m:None) if hardware else nullcontext()
                def verify_group():
                    tracks = _probe_streams(temp,stop)
                    v = next((s for s in tracks if s["codec_type"]=="video"),{})
                    if (v.get("codec_name")!="h264" or v.get("pix_fmt")!="yuv420p"
                        or v.get("width")!=w or v.get("height")!=h or int(v.get("nb_frames",-1))!=frames
                        or v.get("has_b_frames")!=0 or not v.get("extradata_hash")
                        or abs(float(v.get("duration",-1))-frames/FPS)>.001):
                        raise FastRenderError("Thông số nhóm cảnh không khớp bản dựng.")
                    if chain and v["extradata_hash"] != chain[0][2]:
                        raise FastRenderError("Cấu hình bộ mã hóa thay đổi giữa các nhóm.")
                    if with_sound:
                        audio = next((s for s in tracks if s["codec_type"]=="audio"),{})
                        if abs(float(audio.get("duration",-1))-frames/FPS)>.001:
                            raise FastRenderError("Âm gốc không đủ số mẫu.")
                    return v
                with session:
                    chosen, profile, tuning = base_policy, None, None
                    if stamp and base_policy != alternate and frames >= FPS:
                        input_types = sorted({(str(v.get("codec_name")), int(v.get("width") or 0), int(v.get("height") or 0))
                                              for p, _, _ in group for v in streams[p] if v.get("codec_type") == "video"})
                        # Profile only this machine, FFmpeg, encoder/thread budget and workload class.
                        key = digest("profile768-1", stamp, enc, width, w, h, min(n, 4), input_types,
                                     sorted({str(r.get("framing", o.get("framing", "fit"))) for _,_,r in group}),
                                     sorted({str(r.get("look", o.get("look", "neutral"))) for _,_,r in group}),
                                     o["mask"], o.get("burn_sub", True), o["transition"], with_sound)
                        profile = tuning_root / (key + ".json")
                        if key in profiles:
                            chosen, tuning = profiles[key], "run"
                        elif not measured:
                            measured = True
                            chosen, tuning = tuner.choose(
                                profile, args, len(inputs), base_policy, alternate, command, stop, frames/FPS,
                                lambda: cb(.72*clock/(total*FPS), "Đang đo cấu hình CPU trên một đoạn ngắn"))
                            profiles[key] = chosen
                        # Limit calibration overhead to one candidate pair per output.
                    render_start = time.monotonic()
                    try:
                        command(tuner.input_args(args, chosen, len(inputs)) if chosen != base_policy else args, stop)
                        v = verify_group()
                    except tuner.KNOWN_ERRORS:
                        check_cancelled(stop)
                        if chosen == base_policy:
                            raise
                        temp.unlink(missing_ok=True)
                        tuner.forget(profile, base_policy)
                        profiles[key] = base_policy
                        chosen, tuning = base_policy, "fallback"
                        command(args, stop)
                        v = verify_group()
                    took = time.monotonic() - render_start
                    if tuning != "fallback" and took > 0:
                        timed_frames += frames
                        timed_seconds += took
                        timed_groups += 1
                    elif tuning == "fallback":
                        timed_frames = frames
                        timed_seconds = took
                        timed_groups = 1
                    if tuning_stats is not None and tuning:
                        tuning_stats.update(filter_threads=chosen[0], decoder_threads=chosen[1])
                        # Keep the actual calibration or fallback verdict in export diagnostics.
                        if tuning != "run" or "selection" not in tuning_stats:
                            tuning_stats["selection"] = tuning
                prior = dict(sha256=file_hash(temp), codec=v["extradata_hash"])
                check_cancelled(stop)
                temp.replace(dest)
                atomic_json(proof,prior)
            finally:
                temp.unlink(missing_ok=True)
        else:
            reused += n
        if chain and prior.get("codec") != chain[0][2]:
            raise FastRenderError("Cấu hình bộ mã hóa thay đổi giữa các nhóm.")
        chain.append((dest,frames,prior.get("codec")))
        clock += frames
        count = round(total*FPS)
        msg = f"Dựng nhanh · {clock}/{count} hình"
        if reused:
            msg += f" · đã dùng lại {reused} cảnh"
        if not reused and timed_groups >= 2 and timed_seconds >= 2 and 0 < clock < count:
            estimate = round(timed_seconds * (count - clock) / timed_frames)
            mins, secs = divmod(max(1,estimate),60)
            msg += f" · dựng hình còn khoảng {mins}p {secs:02d}s (chưa gồm kiểm tra)"
        cb(.72*clock/(total*FPS), msg)
    listing = cache / ("join_"+uuid4().hex[:12]+".ffconcat")
    listing.write_text("ffconcat version 1.0\n"+"".join(
        f"file '{f.name}'\nduration {n/FPS:.9f}\n" for f,n,_ in chain),encoding="utf-8")
    return listing, reused, len(chain), enc[1]
