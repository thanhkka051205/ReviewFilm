from __future__ import annotations

from dataclasses import asdict
import json
import re
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from review_prompt import PROMPT_VERSION
from story_outputs import existing_documents, series_documents, deliver_documents
from review_timeline import _fingerprint
from scene_extractor import get_video_duration
from script_generator import parse_srt_file
from subtitle_engine import write_srt, SubtitleCue
from video_assembler import _concat_parts, _probe_streams

from pathlib import Path

import gradio as gr

from review_timeline import (
    Timeline,
    clip_for_cut,
    export_timeline,
    output_spans,
    prepare_timeline,
    change_sentence,
    verify_narration,
    preview_cut,
    suggested_cut,
    validate_project,
    _source_signature,
)
from scene_extractor import HighlightClip, extract_highlights
from script_generator import ReviewScript, generate_review_script
from vision_analyzer import analyze_clips_with_vision


def _read_json(path: Path, fallback):
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else fallback


def _read_clips(folder: Path) -> list[HighlightClip]:
    clips = _read_json(folder / "clips.json", [])
    return [
        HighlightClip(
            int(row["index"]),
            float(row["start"]),
            float(row["end"]),
            float(row["score"]),
            row.get("reason", "highlight"),
        )
        for row in clips
    ]


def _format_time(seconds: float) -> str:
    minutes, rest = divmod(seconds, 60)
    return f"{int(minutes):02d}:{rest:06.3f}"


def _summary(cfg, project: Timeline) -> str:
    auto = sum(cut.match.startswith("AI ·") for cut in project.cuts)
    approved = sum(cut.approved for cut in project.cuts)
    pending = len(project.cuts) - auto - approved
    n_lines = len({s.editorial.get("sentence_code", s.segment_id) for s in project.script.segments})
    return f"**{n_lines} câu · {len(project.cuts)} đoạn hình** · {approved} đã duyệt · {auto} gợi ý AI · {pending} cần duyệt · Đầu ra **{_format_time(output_spans(cfg, project)[-1][1] + (cfg.video.outro_duration_sec if cfg.video.outro_cta_card else 0))}**"


def _table(cfg, project: Timeline) -> list[list]:
    return [
        [
            cut.sentence_id,
            _format_time(start),
            _format_time(end),
            _format_time(cut.source_in),
            _format_time(cut.source_out),
            seg.narration_text,
            cut.match,
            seg.editorial.get("sentence_code", str(cut.sentence_id)),
            seg.editorial.get("pivot", ""),
        ]
        for cut, seg, (start, end) in zip(project.cuts, project.script.segments, output_spans(cfg, project))
    ]


class TimelinePanel:
    def __init__(self) -> None:
        with gr.Tab("Timeline", id="tab_timeline"):
            with gr.Row(elem_classes="timeline-toolbar"):
                with gr.Column(scale=3):
                    gr.Markdown(
                        "## Timeline lời dẫn\nTạo kịch bản ở tab Dựng video, sau đó tạo timeline để xem từng câu cạnh cảnh gốc."
                    )
                with gr.Column(scale=1, min_width=190):
                    self.prepare = gr.Button("Tạo hoặc cập nhật timeline", variant="primary")
                    self.export = gr.Button("Xuất MP4 + SRT")
            self.status = gr.Markdown()
            self.summary = gr.Markdown()
            self.sentence = gr.Dropdown(label="Chọn câu", choices=[], interactive=True)
            with gr.Row(elem_classes="timeline-workspace"):
                with gr.Column(scale=3, min_width=280):
                    self.video = gr.Video(label="Xem hình và lời đọc", interactive=False, height=340)
                    self.voice = gr.Audio(label="Nghe riêng lời đọc", interactive=False)
                with gr.Column(scale=2, min_width=265, elem_classes="timeline-inspector"):
                    self.text = gr.Textbox(
                        label="Lời dẫn · sửa tại đây rồi bấm Đọc lại câu", lines=3, interactive=True
                    )
                    self.revoice = gr.Button("Đọc lại câu đã sửa")
                    self.scene = gr.Dropdown(label="Đổi sang cảnh gợi ý", choices=[], interactive=True)
                    with gr.Row():
                        self.start = gr.Number(label="Điểm vào gốc (giây)", precision=3, minimum=0)
                        self.end = gr.Number(label="Điểm ra gốc (giây)", precision=3, minimum=0)
                    self.match = gr.Markdown()
                    with gr.Row():
                        self.preview = gr.Button("Xem thử")
                        self.save = gr.Button("Lưu điểm cắt")
                    self.render = gr.Button("Lưu & render riêng đoạn", variant="primary")
            self.rows = gr.Dataframe(
                headers=[
                    "Dòng",
                    "Video từ",
                    "Video đến",
                    "Phim từ",
                    "Phim đến",
                    "Lời dẫn",
                    "Cảnh",
                    "Mã câu",
                    "Từ khóa",
                ],
                type="array",
                datatype=["number", "str", "str", "str", "str", "str", "str", "str", "str"],
                interactive=False,
                elem_classes="sentence-table",
            )
            self.outputs = gr.File(
                label="MP4, SRT, lời đọc, bảng dựng và phiếu kiểm tra", file_count="multiple", interactive=False
            )

            with gr.Accordion("Đối chiếu giọng đọc và kịch bản", open=False):
                gr.Markdown(
                    "Whisper nghe lại từng câu để tìm từ có thể bị thiếu hoặc đọc sai. Nên nghe lại các tên riêng. Kết quả nhận dạng có thể nhầm."
                )
                self.check_audio = gr.Button("Kiểm tra lời đã đọc bằng Whisper")
                self.differences = gr.Dataframe(
                    headers=["Câu", "Kịch bản", "Whisper nghe được", "Từ cần nghe lại"], interactive=False
                )
        with gr.Tab("Hàng đợi", id="tab_batch"):
            gr.Markdown(
                "## Hàng đợi phim\nDùng chung cấu hình model và giọng đọc. Có thể nạp SRT cùng tên phim từ thư mục trên máy chạy app."
            )
            with gr.Row():
                self.batch_mode = gr.Radio(
                    [("Phim riêng", "single"), ("Ghép thành một bộ", "series")], value="single", label="Cách xuất"
                )
                self.workers = gr.Slider(
                    1,
                    20,
                    step=1,
                    value=2,
                    label="Số phim chạy cùng lúc",
                    info="Khuyên dùng 1–3. Phim bộ xử lý lần lượt để giữ mạch truyện.",
                )
            self.batch_uploads = gr.File(
                label="Tối đa 20 video · phim bộ xếp theo tên, ví dụ Tập 2 trước Tập 10",
                file_types=["video"],
                file_count="multiple",
            )
            self.batch_subtitles = gr.File(
                label="SRT gốc cùng tên từng phim (tùy chọn)", file_types=[".srt"], file_count="multiple"
            )
            self.batch_paths = gr.Textbox(label="Đường dẫn trên máy chạy app, mỗi dòng một phim", lines=3)
            self.batch_folder = gr.Textbox(label="Thư mục dự án đầu ra", value=str(Path("output_batch").resolve()))
            self.batch_export = gr.Checkbox(label="Xuất MP4 và SRT riêng sau khi tạo timeline", value=True)
            self.allow_draft = gr.Checkbox(label="Cho xuất bản nháp khi còn cảnh cần duyệt", value=True)
            self.batch_run = gr.Button("Chạy hàng đợi", variant="primary")
            self.batch_status = gr.Markdown()
            self.batch_rows = gr.Dataframe(headers=["Phim", "Trạng thái", "Chi tiết"], interactive=False)
            self.batch_pick = gr.Dropdown(label="Dự án đã chuẩn bị", choices=[], interactive=True)
            self.batch_open = gr.Button("Mở dự án trong Timeline")
            self.batch_results = gr.File(
                label="Tệp đã xuất · MP4, SRT, TXT, CSV", file_count="multiple", interactive=False
            )

    def bind(self, stage, editor, common, build_cfg, main_tabs, local_path, source_srt, movie_title) -> None:
        def context(folder: str, script_text: str, args, require_timeline: bool = True):
            if not folder or not script_text:
                raise gr.Error("Hãy tạo kịch bản và cảnh gốc trước.")
            folder_path = Path(folder)
            cfg = build_cfg(folder_path, *args)
            if _read_json(folder_path / "project.json", {}).get("series"):
                cfg.video.intro_title_card = cfg.video.outro_cta_card = False
            original = ReviewScript.from_dict(json.loads(script_text))
            path = folder_path / "timeline.json"
            project = None
            if require_timeline:
                if not path.exists():
                    raise gr.Error("Hãy bấm Tạo hoặc cập nhật timeline.")
                project = Timeline.load(path)
                validate_project(cfg, project, original)
            return cfg, original, path, project

        def prepare(folder, script_text, *args, progress=gr.Progress()):
            cfg, original, path, _ = context(folder, script_text, args, False)
            clips = _read_clips(path.parent)
            if not clips:
                raise gr.Error("Không tìm thấy cảnh gốc của dự án. Hãy chạy bước phân tích cảnh.")
            source_marker = _read_json(path.parent / "source_manifest.json", {})
            if source_marker and source_marker.get("source") != _source_signature(cfg.input_video):
                raise gr.Error("Phim đã đổi sau bước tạo kịch bản. Hãy phân tích lại phim mới.")
            project = prepare_timeline(
                cfg,
                original,
                clips,
                _read_json(path.parent / "scene_evidence.json", {}),
                path,
                lambda fraction, message: progress(fraction, desc=message),
            )
            choices = [
                (f"{row.sentence_id:03d} · {seg.narration_text[:70]}", row.sentence_id)
                for row, seg in zip(project.cuts, project.script.segments)
            ]
            return (
                _table(cfg, project),
                gr.update(choices=choices, value=choices[0][1]),
                _summary(cfg, project),
                "Timeline đã sẵn sàng.",
                None,
            )

        def revoice(sentence_id, line, folder, script_text, *args, progress=gr.Progress()):
            if not sentence_id:
                raise gr.Error("Chọn câu trong timeline.")
            cfg, original, path, project = context(folder, script_text, args)
            changed = change_sentence(original, project, int(sentence_id), line)
            script_text = json.dumps(changed.to_dict(), ensure_ascii=False, indent=2)
            rows, _, summary, _, _ = prepare(folder, script_text, *args, progress=progress)
            (path.parent / "script.json").write_text(script_text, encoding="utf-8")
            refreshed = Timeline.load(path)
            choices = [
                (f"{c.sentence_id:03d} · {s.narration_text[:70]}", c.sentence_id)
                for c, s in zip(refreshed.cuts, refreshed.script.segments)
            ]
            selected = min(int(sentence_id), len(choices))
            return (
                script_text,
                rows,
                gr.update(choices=choices, value=selected),
                summary,
                "Đã cập nhật lời đọc. Kiểm tra lại điểm cắt.",
                None,
                refreshed.script.segments[selected - 1].audio_path,
            )

        revoice_job = self.revoice.click(
            revoice,
            [self.sentence, self.text, stage, editor] + common,
            [editor, self.rows, self.sentence, self.summary, self.status, self.outputs, self.voice],
            concurrency_id="review-jobs",
        )

        def audit(folder, script_text, *args, progress=gr.Progress()):
            cfg, _, _, project = context(folder, script_text, args)
            diffs = verify_narration(cfg, project, lambda f, m: progress(f, desc=m))
            return (
                diffs,
                f"Whisper đánh dấu {len(diffs)}/{len(project.cuts)} câu cần nghe lại. Kịch bản và SRT giữ nguyên.",
            )

        self.check_audio.click(
            audit, [stage, editor] + common, [self.differences, self.status], concurrency_id="review-jobs"
        )

        def select(sentence_id, folder, script_text, *args):
            if sentence_id is None:
                return "", gr.update(choices=[], value=None), None, None, "", None, None
            cfg, _, _, project = context(folder, script_text, args)
            idx = project.position(int(sentence_id))
            cut = project.cuts[idx]
            seg = project.script.segments[idx]
            choices = [
                (f"Clip {c.index} · {_format_time(c.start)}–{_format_time(c.end)}", c.index)
                for c in project.candidates
            ]
            start, end = output_spans(cfg, project)[idx]
            match_text = cut.match.replace("<", "&lt;").replace(">", "&gt;")
            return (
                seg.narration_text,
                gr.update(choices=choices, value=cut.clip_id),
                cut.source_in,
                cut.source_out,
                f"**{end - start:.2f}s lời đọc** · {match_text}",
                seg.audio_path,
                None,
            )

        def choose_scene(clip_id, sentence_id, folder, script_text, *args):
            if clip_id is None or sentence_id is None:
                return gr.skip(), gr.skip()
            cfg, _, _, project = context(folder, script_text, args)
            idx = project.position(int(sentence_id))
            scene = next(c for c in project.candidates if c.index == int(clip_id))
            cut = suggested_cut(project.script.segments[idx], scene, cfg, project.cuts[idx].parent_id)
            return cut.source_in, cut.source_out

        def edit(action, sentence_id, start, end, folder, script_text, *args):
            if sentence_id is None or start is None or end is None:
                raise gr.Error("Hãy chọn câu và điền đủ điểm vào, điểm ra.")
            cfg, _, path, project = context(folder, script_text, args)
            idx = project.position(int(sentence_id))
            try:
                changed = clip_for_cut(cfg, project, idx, start, end)
                preview = str(preview_cut(cfg, project, idx, changed)) if action != "save" else None
                if action != "preview":
                    project.cuts[idx] = changed
                    project.save(path)
                message = {
                    "preview": "Đây là bản xem thử. Bấm Lưu điểm cắt để áp dụng.",
                    "save": "Đã lưu điểm cắt.",
                    "render": "Đã lưu và render đoạn đang chọn.",
                }[action]
                return _table(cfg, project), _summary(cfg, project), message, preview
            except ValueError as exc:
                raise gr.Error(str(exc)) from exc

        def export(folder, script_text, *args, progress=gr.Progress()):
            cfg, _, _, project = context(folder, script_text, args)
            output, subtitles = export_timeline(cfg, project, lambda fraction, msg: progress(fraction, desc=msg))
            paths = [str(output), *existing_documents(output)] + [
                str(path) for lang, path in subtitles.items() if not lang.startswith("_")
            ]
            message = f"Đã xuất video dài **{_format_time(get_video_duration(output))}** và phụ đề SRT."
            if "_warnings" in subtitles:
                paths.append(str(subtitles["_warnings"]))
                message += " Có bản dịch phụ đề chưa tạo được."
            return paths, message

        self.prepare.click(
            prepare,
            [stage, editor] + common,
            [self.rows, self.sentence, self.summary, self.status, self.outputs],
            concurrency_id="review-jobs",
        )
        revoice_job.success(
            select,
            [self.sentence, stage, editor] + common,
            [self.text, self.scene, self.start, self.end, self.match, self.voice, self.video],
            concurrency_id="review-jobs",
        )
        self.sentence.change(
            select,
            [self.sentence, stage, editor] + common,
            [self.text, self.scene, self.start, self.end, self.match, self.voice, self.video],
            concurrency_id="review-jobs",
        )

        def pick_row(rows, evt: gr.SelectData):
            if not rows or not isinstance(evt.index, (tuple, list)):
                return gr.skip()
            idx = evt.index[0]
            return int(rows[idx][0]) if 0 <= idx < len(rows) else gr.skip()

        self.rows.select(pick_row, [self.rows], [self.sentence], queue=False)
        self.scene.input(
            choose_scene,
            [self.scene, self.sentence, stage, editor] + common,
            [self.start, self.end],
            concurrency_id="review-jobs",
        )
        for button, action in [(self.preview, "preview"), (self.save, "save"), (self.render, "render")]:
            button.click(
                lambda *args, task=action: edit(task, *args),
                [self.sentence, self.start, self.end, stage, editor] + common,
                [self.rows, self.summary, self.status, self.video],
                concurrency_id="review-jobs",
            )
        self.export.click(export, [stage, editor] + common, [self.outputs, self.status], concurrency_id="review-jobs")

        def run_batch(uploads, paths, root, auto, mode, workers, srts, allow, *args):
            yield from _batch_jobs(uploads, paths, root, auto, args, build_cfg, mode, int(workers), srts, allow)

        self.batch_run.click(
            run_batch,
            [
                self.batch_uploads,
                self.batch_paths,
                self.batch_folder,
                self.batch_export,
                self.batch_mode,
                self.workers,
                self.batch_subtitles,
                self.allow_draft,
            ]
            + common,
            [self.batch_rows, self.batch_pick, self.batch_results, self.batch_status],
            concurrency_id="review-jobs",
        )

        def open_project(folder):
            if not folder:
                raise gr.Error("Chọn một dự án đã chuẩn bị.")
            project = Path(folder)
            metadata = _read_json(project / "project.json", {})
            script = (project / "script.json").read_text(encoding="utf-8")
            return (
                str(project),
                script,
                metadata["video"],
                metadata.get("srt"),
                metadata["title"],
                gr.update(selected="tab_timeline"),
            )

        self.batch_open.click(
            open_project,
            [self.batch_pick],
            [stage, editor, local_path, source_srt, movie_title, main_tabs],
            concurrency_id="review-jobs",
        ).then(
            prepare,
            [stage, editor] + common,
            [self.rows, self.sentence, self.summary, self.status, self.outputs],
            concurrency_id="review-jobs",
        )


def _episode_key(p):
    return [int(x) if x.isdigit() else x.casefold() for x in re.split(r"(\d+)", p.stem)]


def join_series(episodes, root, lang="vi", draft=False):
    """Build one sidecar and one film. Use measured video times for all episode offsets."""
    durations, cues, paths, lines = [], [], [], []
    cursor = 0.0
    profile = None
    for movie, srt in episodes:
        info = {row["codec_type"]: row for row in _probe_streams(movie, None)}
        video, audio = info["video"], info["audio"]
        identity = tuple(video.get(k) for k in ("codec_name", "width", "height", "pix_fmt", "r_frame_rate"))
        if profile and profile != identity:
            raise ValueError("Các tập phải có cùng kích thước hình và tốc độ khung hình.")
        profile = identity
        duration = float(video["duration"])
        if abs(float(audio["duration"]) - duration) > 0.11:
            raise ValueError(f"Hình và tiếng lệch ở {movie.name}.")
        paths.append(movie)
        durations.append(duration)
        entries = parse_srt_file(srt)
        if not entries or entries[-1]["end"] > duration + 0.12:
            raise ValueError(f"Cần kiểm tra SRT của {movie.name}.")
        clean_path = movie.with_suffix(".txt")
        words = " ".join(t["text"] for t in entries)
        if clean_path.is_file():
            actual = clean_path.read_text(encoding="utf-8")
            if actual.split() != words.split():
                raise ValueError(f"Lời đọc và SRT của {movie.name} khác nhau.")
            words = actual
        lines.append(words)
        for entry in entries:
            begin = round(cursor + entry["start"], 3)
            end = round(cursor + min(entry["end"], duration), 3)
            if end <= begin or (cues and begin < cues[-1].end):
                raise ValueError(f"Mốc SRT bị chồng ở {movie.name}.")
            cues.append(SubtitleCue(len(cues) + 1, begin, end, entry["text"]))
        cursor += duration
    stem = "Tron_bo_nhap" if draft else "Tron_bo"
    root.mkdir(parents=True, exist_ok=True)
    partial = root / (stem + ".pending.mp4")
    output = root / (stem + ".mp4")
    try:
        _concat_parts(paths, durations, partial, None)
        tracks = {
            r["codec_type"]: float(r["duration"])
            for r in _probe_streams(partial, None)
            if r["codec_type"] in ("video", "audio")
        }
        if any(abs(tracks.get(t, 0) - cursor) > 0.12 for t in ("video", "audio")):
            raise ValueError("Thời lượng ghép lệch. Đã giữ lại các tập riêng để kiểm tra.")
        partial.replace(output)
    finally:
        partial.unlink(missing_ok=True)
    sidecar = write_srt(cues, output.with_suffix(".srt"))
    script = output.with_suffix(".txt")
    script.write_text("\n\n".join(lines), encoding="utf-8")
    return [str(output), str(sidecar), str(script), *series_documents(output, episodes, durations)]


def _batch_jobs(
    uploads, paths, root, auto_export, args, build_cfg, mode="single", workers=2, srts=None, allow_draft=False
):
    files = [Path(p).expanduser().resolve() for p in (uploads or [])]
    files.extend(
        Path(line.strip().strip('"')).expanduser().resolve() for line in (paths or "").splitlines() if line.strip()
    )
    files = list(dict.fromkeys(files))
    if not files or not root.strip():
        raise gr.Error("Thêm video và chọn thư mục đầu ra.")
    if len(files) > 20:
        raise gr.Error("Tối đa 20 video mỗi lượt. Hãy tách thành hai lượt.")
    series = mode == "series"
    if series:
        files.sort(key=_episode_key)
    subtitles = {Path(x).stem.casefold(): Path(x).resolve() for x in srts or []}
    if any(sum(p.stem.casefold() == k for p in files) > 1 for k in subtitles):
        raise gr.Error("Nhiều video cùng tên nên không ghép được SRT. Hãy đổi tên từng tập.")
    if len(subtitles) != len(srts or []) or set(subtitles) - {p.stem.casefold() for p in files}:
        raise gr.Error("SRT bị trùng tên hoặc không có video cùng tên.")
    root_path = Path(root).expanduser().resolve()
    if series:
        root_path /= "Bo_" + _fingerprint([str(p) for p in files])[:10]
    root_path.mkdir(parents=True, exist_ok=True)
    rows = [[f.name, "Đang chờ", ""] for f in files]
    analysis_slots = threading.Semaphore(3)
    completed = {}
    memory = {"cast": {}, "tail": ""}

    def process(i):
        video = files[i]
        if not video.is_file():
            raise FileNotFoundError("Không tìm thấy video.")
        slug = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in video.stem)[:64] or "phim"
        source_key = _source_signature(video)
        folder = root_path / f"{slug}_{source_key[:8]}"
        folder.mkdir(exist_ok=True)
        srt = subtitles.get(video.stem.casefold(), video.with_suffix(".srt"))
        project_args = [None, str(video), str(srt) if srt.is_file() else None, args[3], video.stem, *args[5:]]
        cfg = build_cfg(folder, *project_args)
        roster = _read_json(video.with_suffix(".characters.json"), cfg.character_roster if series else [])
        if not isinstance(roster, list) or any(
            not isinstance(row, dict) or not str(row.get("name", "")).strip() for row in roster
        ):
            raise ValueError("Danh sách .characters.json phải chứa các mục có name và role.")
        cfg.character_roster = [
            {"name": str(row["name"]).strip(), "role": str(row.get("role", "")).strip()} for row in roster
        ]
        if series:
            cfg.series_context = json.dumps(
                {
                    "episode": i + 1,
                    "total": len(files),
                    "previous": memory,
                    "rule": "Nối từ cuối tập trước. Không lặp giới thiệu, kể lại phần tóm tắt hay chào khán giả. Chỉ khép câu chuyện ở tập cuối nếu phim xác nhận.",
                },
                ensure_ascii=False,
            )
            cfg.video.intro_title_card = False
            cfg.video.outro_cta_card = False
        manifest = {
            "video": str(video),
            "srt": str(srt) if srt.is_file() else None,
            "title": cfg.movie_title,
            "series": series,
        }
        (folder / "project.json").write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
        (folder / "source_manifest.json").write_text(json.dumps({"source": source_key}), encoding="utf-8")
        # Never persist API keys. Audio and picture caches have independent fingerprints.
        param = cfg.model_dump(mode="json", exclude={"omnivoice", "llm", "video", "subtitles"})
        signature = _fingerprint(
            [
                PROMPT_VERSION,
                source_key,
                _source_signature(srt) if srt.is_file() else None,
                param,
                cfg.llm.model_dump(mode="json", exclude={"api_key", "base_url"}),
                cfg.llm.base_url or "",
                cfg.omnivoice.mode,
                cfg.omnivoice.speed,
                cfg.video.speed_factor,
            ]
        )
        script_path = folder / "script.json"
        state = folder / "story_key.json"
        clips = _read_clips(folder)
        if clips and script_path.is_file() and _read_json(state, None) == signature:
            script = ReviewScript.from_dict(_read_json(script_path, {}))
        else:
            state.unlink(missing_ok=True)
            with analysis_slots:
                clips = extract_highlights(
                    video,
                    cfg.target_duration_sec,
                    cfg.clips,
                    cfg.ad_skip_mode,
                    cfg.ad_skip_ranges,
                    cfg.ad_skip_action,
                )
            (folder / "clips.json").write_text(json.dumps([asdict(c) for c in clips]), encoding="utf-8")
            visual = analyze_clips_with_vision(video, clips, cfg.llm, folder / "keyframes", cfg.script_language)
            script = generate_review_script(cfg, clips, visual_descriptions=visual)
            script_path.write_text(json.dumps(script.to_dict(), ensure_ascii=False), encoding="utf-8")
            state.write_text(json.dumps(signature), encoding="utf-8")
        draft = prepare_timeline(
            cfg, script, clips, _read_json(folder / "scene_evidence.json", {}), folder / "timeline.json"
        )
        missing = sum(not cut.approved and not cut.match.startswith("AI ·") for cut in draft.cuts)
        if series:
            for person in _read_json(folder / "cast.json", []) + cfg.character_roster:
                memory["cast"][person["name"]] = person.get("role", "")
            memory.update(
                {
                    k: script.notes[k]
                    for k in ("open_threads", "question", "last_clip", "episode")
                    if k in script.notes
                }
            )
            for person in script.notes.get("cast", []):
                memory.setdefault("profiles", {})[person["name"]] = person
            memory["tail"] = " ".join(s.narration_text for s in script.segments[-4:])[-1600:]
        result = {
            "project": (video.name, str(folder)),
            "files": deliver_documents(
                folder / "Loi_doc_du_kien.txt", script, _read_json(folder / "scene_evidence.json", {})
            ),
            "missing": missing,
            "episode": None,
            "lang": cfg.subtitles.primary_lang,
        }
        if auto_export and (allow_draft or not missing):
            try:
                mp4, tracks = export_timeline(cfg, draft, allow_draft=allow_draft)
                result["files"] = [
                    str(mp4),
                    *(str(p) for k, p in tracks.items() if not k.startswith("_")),
                    *existing_documents(mp4),
                ]
                result["episode"] = (mp4, tracks[cfg.subtitles.primary_lang])
                rows[i] = [
                    video.name,
                    "Đã xuất nháp" if missing else "Đã xuất",
                    f"{_format_time(get_video_duration(mp4))} · {missing} cần duyệt",
                ]
            except Exception as exc:
                rows[i] = [video.name, "Mở Timeline", str(exc)[:250]]
        else:
            rows[i] = [video.name, "Bản nháp", f"{len(draft.cuts)} câu · {missing} cảnh cần duyệt"]
        return result

    def report(n, extra="", combined=None):
        ordered = [completed[i] for i in sorted(completed)]
        results = list(combined or []) + [x for entry in ordered for x in entry["files"]]
        return (
            [list(row) for row in rows],
            gr.update(choices=[entry["project"] for entry in ordered]),
            results,
            f"Đã xử lý **{n}/{len(files)}** phim. {extra}",
        )

    yield report(0)
    count = 0
    with ThreadPoolExecutor(max_workers=1 if series else max(1, min(20, len(files), int(workers)))) as pool:
        jobs = {pool.submit(process, i): i for i in range(len(files))}
        for future in as_completed(jobs):
            i = jobs[future]
            count += 1
            try:
                completed[i] = future.result()
            except Exception as exc:
                rows[i] = [files[i].name, "Cần xử lý", str(exc)[:220]]
            yield report(count)
    if series and auto_export:
        if len(completed) != len(files) or not all(r["episode"] for r in completed.values()):
            yield report(count, "Chưa ghép trọn bộ vì còn tập thiếu. Sửa các tập được báo và chạy lại cùng thư mục.")
        else:
            try:
                merged = join_series(
                    [completed[i]["episode"] for i in range(len(files))],
                    root_path,
                    completed[0]["lang"],
                    any(r["missing"] for r in completed.values()),
                )
                yield report(count, "Đã ghép trọn bộ kèm SRT liên tục và TXT.", merged)
            except Exception as exc:
                yield report(count, f"Chưa ghép được phim bộ · {exc}")
