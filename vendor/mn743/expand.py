"""Standalone JSON stdin/stdout bridge for Movie Narrator 1.7.0. AGPL-3.0-or-later."""

import json, sys
import prompts as mn

if __name__ == "__main__":
    job = json.loads(sys.stdin.buffer.read().decode("utf8"))
    # Output contract is supplied by the caller. Keep one line per original beat.
    prompt = mn.EXPAND_PROMPT.split("Output ONLY JSON:")[0].format(
        movie=job["title"],
        duration=job["duration"],
        style=job["style"],
        narrative_principles=mn.NARRATIVE_PRINCIPLES if job["first"] else "",
        anti_ai_tone=mn.ANTI_AI_TONE,
        platform_tone=mn.build_platform_tone_hint("youtube"),
        language_hint=mn.build_language_hint("Vietnamese"),
        perspective_hint=mn.build_perspective_hint(job["perspective"], job["character"]),
        cadence_hint=mn.build_cadence_hint(job["pace"]),
        judge_feedback="",
        beats=json.dumps(job["beats"], ensure_ascii=False),
        target_count=len(job["beats"]),
        max_chars=230,
        hook_seconds=3,
        hook_hint="",
    )
    sys.stdout.buffer.write(json.dumps({"prompt": prompt}, ensure_ascii=False).encode("utf8"))
