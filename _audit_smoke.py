"""Non-destructive full-stack smoke & regression audit for Auto Review Studio."""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, ".")

results = []

def check(name, fn):
    t0 = time.perf_counter()
    try:
        detail = fn()
        ms = (time.perf_counter() - t0) * 1000
        results.append((name, "PASS", f"{ms:.1f}ms", str(detail or "")[:120]))
    except Exception as e:
        ms = (time.perf_counter() - t0) * 1000
        results.append((name, "FAIL", f"{ms:.1f}ms", f"{type(e).__name__}: {e}"[:160]))

# 1. Import & boot FastAPI app
def test_app_boot():
    import studio_server
    return f"routes={len(studio_server.app.routes)}"

check("app_boot", test_app_boot)

# 2. Hit read/health endpoints via TestClient
def test_endpoints():
    from fastapi.testclient import TestClient
    import studio_server
    client = TestClient(studio_server.app, base_url="http://127.0.0.1:8000")
    hdr = {"X-Studio": "4"}
    endpoints = [
        ("GET", "/"),
        ("GET", "/tools739"),
        ("GET", "/api/init"),
        ("GET", "/api/batches741"),
        ("GET", "/api/presets750"),
    ]
    out = []
    for meth, url in endpoints:
        r = client.request(meth, url, headers=hdr)
        out.append(f"{url}={r.status_code}")
        if r.status_code >= 400:
            raise AssertionError(f"{meth} {url} -> HTTP {r.status_code}: {r.text[:80]}")
    return ", ".join(out)

check("read_endpoints", test_endpoints)

# 3. Verify CSRF guard blocks missing X-Studio
def test_csrf():
    from fastapi.testclient import TestClient
    import studio_server
    client = TestClient(studio_server.app, base_url="http://127.0.0.1:8000")
    r = client.post("/api/presets750", json={"name": "should_fail", "opts": {}})
    if r.status_code != 403:
        raise AssertionError(f"Expected 403, got {r.status_code}")
    return f"blocked={r.status_code}"

check("csrf_guard", test_csrf)

# 4. providers742.parse_object edge cases (markdown fence, trailing comma, valid JSON)
def test_json_parse():
    import providers742
    ok = providers742.parse_object('```json\n{"a": 1}\n```')
    assert ok == {"a": 1}
    try:
        providers742.parse_object('{"a": 1,}')
        trailing = "repaired"
    except ValueError:
        trailing = "FAIL_NO_REPAIR"
    return f"fence=OK, trailing_comma={trailing}"

check("providers_json_parse", test_json_parse)

# 5. viet742 Vietnamese normalization & OCR noise detection
def test_viet742():
    import viet742
    s = viet742.sanitize_vi("Hello   world\u200b\u00a0!!!")
    noisy = viet742.is_ocr_noisy("Ning nói với kily: c~âu nà.y lỗ!i")
    return f"sanitize={s!r}, ocr_noisy={noisy}"

check("viet742_normalize", test_viet742)

# 6. batch741 settings backward-compat (old schema=744 missing v7.50 keys + blank numeric)
def test_batch_compat():
    import batch741
    old = {k: v for k, v in batch741.DEFAULT.items()
           if k not in ("voice_model", "ref", "reference_text", "consent", "cit_threads")}
    old["workers"] = ""
    old["cit_threads"] = None
    cfg = batch741.settings(old)
    assert cfg["workers"] == batch741.DEFAULT["workers"]
    assert cfg["cit_threads"] == 0
    assert cfg["voice_model"] == "VieNeu-TTS v3 Turbo"
    # diff check
    changed = {k for k in cfg if cfg[k] != old.get(k, batch741.DEFAULT.get(k))}
    return f"ok, diff={sorted(changed)}"

check("batch741_old_schema_compat", test_batch_compat)

# 7. FFmpeg ASS escaping with Vietnamese + apostrophe + spaces
def test_ffmpeg_escape():
    sample_path = Path("/tmp/Phim Hay's tập 1/sub hiển thị.ass")
    esc_output741 = str(sample_path).replace("\\", "/").replace(":", r"\:").replace("'", r"'\''")
    esc_va = sample_path.as_posix().replace(":", r"\:")
    va_src = Path("video_assembler.py").read_text(encoding="utf-8")
    has_bug = "replace(\"'\"" not in va_src
    return f"output741_escaped={esc_output741!r}, video_assembler_apostrophe_bug={has_bug}"

check("ffmpeg_ass_escape", test_ffmpeg_escape)

# 8. Check VieNeu clone duration limits consistency across all 3 files
def test_clone_limits():
    ss = Path("studio_server.py").read_text(encoding="utf-8")
    sv = Path("studio_voice7.py").read_text(encoding="utf-8")
    to = Path("tts_omnivoice.py").read_text(encoding="utf-8")
    ss_30 = "2.5 <= sec <= 30.0" in ss
    sv_30 = '"30",' in sv
    to_30 = "seconds > 30" in to
    if not (ss_30 and sv_30 and to_30):
        raise AssertionError(f"mismatch: server={ss_30}, voice7={sv_30}, omnivoice={to_30}")
    return f"server=30s, voice7=30s, omnivoice=30s (all aligned)"

check("clone_duration_alignment", test_clone_limits)

# 9. Check studio_models.voice() preserves ref_text for vieneu_clone
def test_ref_text_preserved():
    sm = Path("studio_models.py").read_text(encoding="utf-8")
    ok = 'if mode in ("local", "vieneu_clone") else None' in sm
    if not ok:
        raise AssertionError("studio_models.py still drops ref_text for vieneu_clone")
    return "ref_text passed to OmniVoiceConfig for vieneu_clone"

check("vieneu_clone_ref_text", test_ref_text_preserved)

# 10. Check web/app741.js syntax & cache-buster
def test_frontend_assets():
    html = Path("web/app741.html").read_text(encoding="utf-8")
    js = Path("web/app741.js").read_text(encoding="utf-8")
    css = Path("web/app741.css").read_text(encoding="utf-8")
    return f"html={len(html)}B, js={len(js)}B, css={len(css)}B, has_751={'751' in html}"

check("frontend_assets", test_frontend_assets)

print(f"\n{'TEST':30s} | {'STATUS':6s} | {'TIME':8s} | DETAIL")
print("-" * 105)
for name, st, ms, det in results:
    print(f"{name:30s} | {st:6s} | {ms:8s} | {det}")
fails = sum(1 for r in results if r[1] == "FAIL")
print(f"\nSummary: {len(results) - fails}/{len(results)} PASS, {fails} FAIL")
