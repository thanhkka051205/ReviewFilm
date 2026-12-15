"""Reference-based editorial mode. All shot targets are advisory, not measured per genre."""
import json
from pathlib import Path

PROFILE_ID = "lucia_story_v1"
REFERENCE = json.loads(Path(__file__).with_name("reference_review_profile.json").read_text(encoding="utf-8"))


def enabled(cfg):
    return getattr(cfg, "edit_profile", "legacy") == PROFILE_ID


def genre_profile(kind):
    table = REFERENCE["genre_profiles"]
    return table.get(kind, table["movie_review"])


def window_seconds(kind):
    # Evidence windows contain multiple related shots; not a forced shot length.
    return max(4.5, min(9.0, 2.6 * genre_profile(kind)["target_shot_sec_advisory"]))


def writing_guidance(kind, pause=120):
    g = genre_profile(kind)
    return (
        "CHẾ ĐỘ KỂ NỐI CẢNH — ƯU TIÊN CAO NHẤT: vào ngay biến cố có thật, một hook duy nhất. "
        "Kể hành động → đối tượng → phản ứng → lựa chọn → hệ quả; chỉ dùng quan hệ nhân quả được chứng minh. "
        "Không tả khung hình rời rạc, không lặp hook ở batch sau, không tự bịa nội tâm, tên, cảnh giới hoặc chiêu thức. "
        "Mẫu 3:29 chỉ tham chiếu nhịp dựng, tuyệt đối không phải thời lượng đích. Mở bằng sự kiện có căn cứ trong đoạn đầu: ai làm gì, với ai, vì sao quan trọng. Dùng hành động hoặc phản ứng đã thấy ở cửa sổ đầu, không nhảy tới diễn biến tương lai. Tránh tả phong cảnh nếu không có vai trò; lời đầu trong 2–3 giây phải nêu biến cố hoặc lựa chọn thật. "
        "Lời nhân vật chưa chắc là sự thật; giữ đúng thời điểm lộ thông tin và phân biệt hồi tưởng. "
        "Mỗi câu gắn đúng một cửa sổ dữ liệu, có thể chứa nhiều góc máy thật. Không mượn hình khác cửa sổ, không chia WAV bằng parts. Khi có nhiều góc liên quan, nêu rõ hành động, phản ứng và kết quả theo mốc quan sát. Bỏ cảnh thiếu căn cứ và báo checks. "
        "Tên chưa xác minh dùng mô tả ổn định; tên đã xác minh chỉ dùng đúng người. "
        "Thường 12–26 tiếng nhưng không vượt max_words; có thể ngắn hơn, không kéo dài để đạt số phút. "
        f"Nghỉ mặc định {pause}ms; nghỉ dài hơn chỉ khi có ý nghĩa, không ép 500ms. "
        f"Định hướng thể loại: {g['editorial_rule_vi']} "
        f"Nhịp hình tham khảo {g['min_shot_sec_advisory']}–{g['max_shot_sec_advisory']}s, "
        f"đích {g['target_shot_sec_advisory']}s; đây là gợi ý, không cắt đều. "
        "Bỏ lời quảng cáo, nhắc lại, chào và CTA. Chỉ trả đúng JSON hiện hành."
    )
