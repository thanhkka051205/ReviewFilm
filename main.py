from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

import typer
from dotenv import load_dotenv
from rich.console import Console
from rich.table import Table

from config import (
    ClipRuleConfig,
    LLMConfig,
    OmniVoiceConfig,
    ReviewConfig,
    SubtitleConfig,
    VideoOutputConfig,
    VoiceProfile,
)
from metadata_generator import generate_seo_metadata, generate_thumbnail
from scene_extractor import (
    compute_auto_target_duration,
    HighlightClip,
    extract_highlights,
    get_video_duration,
    validate_clip_rules,
)
from script_generator import ReviewScript, generate_review_script
from vision_analyzer import analyze_clips_with_vision

load_dotenv()
app = typer.Typer(help="Auto Review Studio Pro (<=14s clips, >=8s gap, Vision AI + Multi-Voice OmniVoice + FFmpeg)")
console = Console()


@app.command()
def run(
    input_video: Path = typer.Option(..., "--input", "-i", help="Source video path"),
    title: str = typer.Option(..., "--title", "-t", help="Video / Movie / Product title"),
    content_type: str = typer.Option(
        "movie_review",
        "--type",
        help="movie_review | anime_recap | drama | action | wuxia | romance | mystery | short_drama | documentary",
    ),
    output_dir: Path = typer.Option(Path("output_review"), "--output-dir", "-o"),
    duration: Optional[int] = typer.Option(
        None, "--duration", "-d", min=10, max=86400, help="Manual duration, by default follows the actual narration"
    ),
    lang: str = typer.Option("vi", "--lang", help="Primary narration language"),
    sub_langs: str = typer.Option("vi", "--sub-langs", help="Comma-separated subtitle languages"),
    bilingual_burn_in: bool = typer.Option(False, "--bilingual", help="Burn dual-language subtitles"),
    no_burn_in: bool = typer.Option(True, "--no-burn-in/--burn-in", help="Disable burned-in subtitles"),
    source_srt: Optional[Path] = typer.Option(None, "--srt", help="Optional source .srt"),
    bgm: Optional[Path] = typer.Option(None, "--bgm", help="Optional background music"),
    ref_audio: Optional[Path] = typer.Option(None, "--ref-audio", help="Primary OmniVoice clone WAV (3-10s)"),
    ref_text: Optional[str] = typer.Option(None, "--ref-text", help="Transcript of primary ref-audio"),
    ref_audio_2: Optional[Path] = typer.Option(None, "--ref-audio-2", help="Secondary MC OmniVoice clone WAV"),
    ref_text_2: Optional[str] = typer.Option(None, "--ref-text-2", help="Transcript of secondary ref-audio"),
    instruct: Optional[str] = typer.Option(None, "--instruct", help="OmniVoice Voice Design prompt"),
    pause_ms: int = typer.Option(220, "--pause-ms", help="Breathing pause between sentences (ms)"),
    no_vision: bool = typer.Option(False, "--no-vision", help="Disable Vision AI keyframe analysis"),
    blur_hardsub: bool = typer.Option(False, "--blur-hardsub", help="Blur bottom hardsub region"),
    delogo: Optional[str] = typer.Option(None, "--delogo", help="FFmpeg delogo rect e.g. x=20:y=20:w=160:h=60"),
    ken_burns: bool = typer.Option(False, "--ken-burns", help="Enable subtle Ken Burns zoom/pan"),
    speed_factor: float = typer.Option(1.0, "--speed", help="Playback speed factor (e.g. 1.03)"),
    pitch_shift: float = typer.Option(1.0, "--pitch", help="Orig audio pitch shift (e.g. 1.02)"),
    xfade: float = typer.Option(0.0, "--xfade", help="Crossfade seconds between clips (e.g. 0.35)"),
    no_intro: bool = typer.Option(True, "--no-intro/--intro", help="Disable 3s Intro Title Card"),
    no_outro: bool = typer.Option(True, "--no-outro/--outro", help="Disable 4s Outro CTA Card"),
    anti_cid: bool = typer.Option(False, "--anti-cid", help="Enable subtle 4% center crop"),
    script_only: bool = typer.Option(False, "--script-only", help="Stop after script.json"),
    from_script: Optional[Path] = typer.Option(None, "--from-script", help="Resume from script.json"),
) -> None:
    """Run the end-to-end automated review pipeline."""
    if not input_video.exists():
        console.print(f"[red]Input video not found:[/red] {input_video}")
        raise typer.Exit(code=1)

    extra_langs = [x.strip() for x in sub_langs.split(",") if x.strip()]
    ov_defaults = OmniVoiceConfig()
    primary_ref = str(ref_audio) if ref_audio else ov_defaults.ref_audio
    primary_text = ref_text or ov_defaults.ref_text

    voices = {
        "default": VoiceProfile(
            voice_id="default",
            ref_audio=primary_ref,
            ref_text=primary_text,
            prompt_cache=ov_defaults.voice_prompt_cache,
            instruct=instruct or ov_defaults.instruct,
            speed=ov_defaults.speed,
        )
    }
    multi_voice = False
    if ref_audio_2 and ref_audio_2.exists():
        voices["mc_2"] = VoiceProfile(
            voice_id="mc_2",
            ref_audio=str(ref_audio_2),
            ref_text=ref_text_2,
            speed=ov_defaults.speed,
        )
        multi_voice = True

    cfg = ReviewConfig(
        input_video=input_video,
        output_dir=output_dir,
        movie_title=title,
        content_type=content_type,  # type: ignore[arg-type]
        multi_voice_dialogue=multi_voice,
        duration_mode="manual" if duration else "auto",
        target_duration_sec=duration or compute_auto_target_duration(get_video_duration(input_video)),
        script_language=lang,
        source_srt=source_srt,
        clips=ClipRuleConfig(),
        omnivoice=OmniVoiceConfig(
            ref_audio=primary_ref,
            ref_text=primary_text,
            instruct=instruct or ov_defaults.instruct,
            sentence_pause_ms=pause_ms,
            voices=voices,
        ),
        llm=LLMConfig(enable_vision=not no_vision),
        subtitles=SubtitleConfig(
            primary_lang=lang,
            extra_langs=[l for l in extra_langs if l != lang],
            burn_in=not no_burn_in,
            bilingual_burn_in=bilingual_burn_in,
        ),
        video=VideoOutputConfig(
            bgm_path=str(bgm) if bgm else None,
            blur_hardsub=blur_hardsub,
            delogo_rect=delogo,
            anti_cid_slight_crop=anti_cid,
            ken_burns=ken_burns,
            speed_factor=speed_factor,
            audio_pitch_shift=pitch_shift,
            xfade_sec=xfade,
            intro_title_card=not no_intro,
            outro_cta_card=not no_outro,
        ),
    )

    output_dir.mkdir(parents=True, exist_ok=True)
    clips_json = output_dir / "clips.json"
    script_json = output_dir / "script.json"

    if from_script and clips_json.exists():
        console.print("[cyan]1/6 Loading existing compliant clips...[/cyan]")
        raw_clips = json.loads(clips_json.read_text(encoding="utf-8"))
        clips = [
            HighlightClip(
                index=c["index"],
                start=c["start"],
                end=c["end"],
                score=c["score"],
                reason=c.get("reason", "highlight"),
            )
            for c in raw_clips
        ]
        validate_clip_rules(clips, max_clip_sec=14.0, min_gap_sec=8.0)
    else:
        console.print("[cyan]1/6 Detecting scenes & extracting compliant highlights (<=14s, >=8s)...[/cyan]")
        clips = extract_highlights(cfg.input_video, cfg.target_duration_sec, cfg.clips)
        clips_json.write_text(
            json.dumps([c.to_dict() for c in clips], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    table = Table(title=f"Selected Highlight Clips ({len(clips)} clips)")
    table.add_column("#", justify="right")
    table.add_column("Start (s)", justify="right")
    table.add_column("End (s)", justify="right")
    table.add_column("Dur (s)", justify="right")
    for c in clips[:8]:
        table.add_row(str(c.index), f"{c.start:.2f}", f"{c.end:.2f}", f"{c.duration:.2f}")
    console.print(table)

    if from_script and from_script.exists():
        console.print(f"[cyan]2/6 Loading script from {from_script}...[/cyan]")
        script = ReviewScript.from_dict(json.loads(from_script.read_text(encoding="utf-8")))
    else:
        visual_desc = {}
        if cfg.llm.enable_vision:
            console.print("[cyan]2/6 Analyzing clip keyframes with Vision AI...[/cyan]")
            visual_desc = analyze_clips_with_vision(
                cfg.input_video, clips, cfg.llm, output_dir / "keyframes", cfg.script_language
            )
        console.print(f"[cyan]2/6 Generating smooth {cfg.content_type} script...[/cyan]")
        script = generate_review_script(cfg, clips, visual_descriptions=visual_desc)
        script_json.write_text(
            json.dumps(script.to_dict(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    if script_only:
        from story_outputs import deliver_documents

        evidence = output_dir / "scene_evidence.json"
        docs = deliver_documents(
            output_dir / "Loi_doc_du_kien.txt",
            script,
            json.loads(evidence.read_text(encoding="utf-8")) if evidence.is_file() else {},
            source=cfg.input_video.name,
        )
        console.print(*docs)
        console.print("[yellow]--script-only enabled. Edit script.json and re-run with --from-script.[/yellow]")
        raise typer.Exit(code=0)

    console.print("[cyan]3/6 Synthesizing narration and measuring segment durations...[/cyan]")
    from review_timeline import prepare_timeline, export_timeline

    evidence = output_dir / "scene_evidence.json"
    timeline = prepare_timeline(
        cfg,
        script,
        clips,
        json.loads(evidence.read_text(encoding="utf-8")) if evidence.exists() else {},
        output_dir / "timeline.json",
    )
    final_mp4, sub_paths = export_timeline(cfg, timeline, allow_draft=True)
    script = timeline.script
    console.print("SRT", sub_paths[lang])
    if cfg.generate_metadata:
        console.print("[cyan]6/6 Generating SEO metadata.txt & thumbnail.jpg...[/cyan]")
        generate_seo_metadata(cfg, script, output_dir)
        generate_thumbnail(cfg.input_video, clips, cfg.movie_title, output_dir / "thumbnail.jpg")

    console.print(f"[bold green]Done![/bold green] {final_mp4} · {get_video_duration(final_mp4):.1f}s")


if __name__ == "__main__":
    app()
