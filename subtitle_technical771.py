"""Technical-only source subtitle validation. Never certify meaning."""
import math
from integration764 import VERSION, signature

MODE = "TECHNICAL_ONLY"
SEMANTIC = "SKIPPED_BY_USER"


def active(o):
    return o.get("mode") == "review" and (o.get("skip_sub_semantic771") is True or o.get("speed_goal768") is True or not o.get("gemini_sub770"))


def audit(raw, ready, duration):
    from viet742 import validate_vi

    origins = raw.get("cues", [])
    rows = ready.get("cues", [])
    identity = raw.get("identity")
    if not identity or ready.get("identity") != identity or not rows or len(rows) != len(origins):
        raise ValueError("Thiếu phụ đề hoặc danh sách câu không khớp nguồn hiện tại.")
    if type(duration) not in (int,float) or not math.isfinite(duration) or duration <= 0:
        raise ValueError("Không xác định được thời lượng phim để kiểm tra mốc phụ đề.")
    seen=set()
    prior=-1
    for i,(a,b) in enumerate(zip(origins,rows),1):
        cid=b.get("id")
        start,end=b.get("start"),b.get("end")
        if (type(cid) not in (str,int) or not str(cid) or str(cid) in seen or
            any(a.get(k)!=b.get(k) for k in ("id","start","end")) or
            a.get("source") != b.get("original") or
            any(type(v) not in (int,float) or not math.isfinite(v) for v in (start,end)) or
            not (0 <= start < end <= duration+.05) or start < prior):
            raise ValueError(f"Câu {i} sai mã, thứ tự hoặc mốc thời gian; không dùng để dựng.")
        text=b.get("source")
        if (not isinstance(text,str) or not text.strip() or "-->" in text or "\x00" in text or
                "\ufffd" in text or b.get("text") != text):
            raise ValueError(f"Câu {i} thiếu chữ Việt hợp lệ hoặc sai định dạng.")
        prior=start
        seen.add(str(cid))
    validate_vi(origins,[c["source"] for c in rows],ready.get("names744",[]))
    return dict(version=VERSION, status=MODE, technical_status="PASS", semantic_status=SEMANTIC,
                input_hash=signature([identity,origins,duration]),output_hash=signature(rows),
                counts={"PASS":0,"NOT_CHECKED":len(rows),"TECHNICAL_PASS":len(rows)})


def gate(raw, value, duration, current):
    """Recheck from current data; old or tampered attestations cannot satisfy this mode."""
    try:
        expected=audit(raw,value,duration)
        if raw["identity"]!=current or value.get("subtitle_gate764")!=expected:
            raise ValueError("Kết quả kiểm tra kỹ thuật không còn khớp bản nguồn/bản Việt hiện tại.")
        return dict(gate="SUBTITLE_GATE",passed=True,status=MODE,semantic_status=SEMANTIC,
                    technical_status="PASS",input_hash=expected["input_hash"],
                    output_hash=expected["output_hash"],blockers=[])
    except ValueError as exc:
        return dict(gate="SUBTITLE_GATE",passed=False,status="NOT_CHECKED",semantic_status=SEMANTIC,
                    blockers=[dict(code="REVIEW_NOT_CHECKED",message=str(getattr(exc,"detail",None) or exc))])
