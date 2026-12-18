# Auto Review Studio v7.45 — Báo cáo nâng cấp & Hướng dẫn

## 1. Những lỗi nghiêm trọng đã sửa từ v7.44
- **Viết kịch bản toàn tập (`writers743.py`)**:
  - Mặc định chuyển sang **`auto_full` (Auto thông minh · ưu tiên gửi toàn tập 1 lượt gọi)**. Tự chia nhóm chỉ khi vượt giới hạn `MAX_TOKENS`.
  - Hỗ trợ đầy đủ 6 chế độ gửi kịch bản: `auto_full`, `gemini_full`, `gemini_chunk`, `ollama_full`, `ollama_safe`, `hybrid_gemini_ollama`.
  - **Sửa lỗi "lưu 0 cảnh"**: tách rõ số lượng `đã viết`, `đã lưu`, `dùng lại`, `còn thiếu`.
  - **Sửa lỗi mất nguyên nhóm vì 1 mã cảnh sai**: `normalize()` giữ lại toàn bộ cảnh hợp lệ, chỉ thử lại riêng các cảnh thiếu/lỗi.
  - **Chặn tự lấy sub nguồn làm lời kể**: mặc định `draft743 = False`.
  - **Chống lặp thông báo lỗi**: gộp trùng lặp cảnh báo (`Mã cảnh thiếu, lặp hoặc lạ`).
- **API Gemini & Chống lỗi HTTP 429 (`providers742.py`)**:
  - Mặc định model chuyển từ `3.5 Flash Lite` cứng sang **`auto` (tự chọn & tự đổi model khi 429/404/500/503)**.
  - **Xoay vòng nhiều khóa API** (`GEMINI_API_KEY` phân tách bằng dấu phẩy/xuống dòng).
  - **Khóa cooldown theo từng `(model, key)`** thay vì khóa toàn bộ hệ thống khi 1 model dính 429.
  - Tăng `maxOutputTokens` mặc định lên `16384` (lên tới `32768` cho tập dài) + bộ tự sửa JSON lỗi (`repair_json_text`).
- **Giọng đọc VieNeu & Giọng Clone (`studio_voice7.py`)**:
  - **Đã gỡ bỏ `Piper CPU` và `Voicebox trên PC`** khỏi danh sách chọn giọng trong giao diện Bàn dựng 7.45 (giữ migration tự động cho lô cũ để không crash).
  - **Khôi phục `VieNeu Clone`** kèm lọc âm **chống tiếng ồm ồm**:
    - Tiền xử lý mẫu giọng sạch (`highpass=75Hz, lowpass=12kHz, loudnorm=-16 LUFS`).
    - Giữ nguyên sắc thái giọng gốc (`denoise=False` mặc định khi mã hóa mẫu giọng).
    - Hậu xử lý EQ rõ tiếng (`highpass=70Hz`, giảm dải đục `300Hz -2dB`, tăng độ rõ `3.2kHz +2dB`, `loudnorm -16 LUFS`).
  - **Sửa lỗi `vieneu_tts · câu 4 · âm thanh quá ngắn/quá dài/trống`**: chuẩn hóa từ viết tắt (`NHK` -> `đài truyền hình Nhật Bản`, `TV` -> `ti vi`), nới ngưỡng thời lượng hợp lý, tự thử lại 3 lần với nhiệt độ thích ứng.
- **Sửa nút "Google AI Mode ↗" (`movie742.py`)**:
  - Thay bằng **`Tìm tự động (Miễn phí)`** gọi trực tiếp API công khai miễn phí không cần khóa: **AniList GraphQL** → **Jikan (MyAnimeList)** → **Wikipedia (VI/EN)** và tự điền hồ sơ phim vào biểu mẫu.
- **Đồng bộ điều hướng 3 giao diện**:
  - Bàn dựng 7.45 (`/`), Công cụ nâng cao (`/tools739`), và Classic (`/classic`) đều có thanh điều hướng chuyển qua lại trực tiếp trong cùng 1 tab.
- **Lô gần đây — Thêm nút `Sửa` & `Log lỗi` (Copy 1 chạm)**:
  - Mở hộp thoại xem log siêu chi tiết (thời gian, bước, model, HTTP status, lỗi API/TTS/script, trạng thái từng tập) và bấm **Copy toàn bộ log** gửi sửa lỗi nhanh.
- **Tự động thiết lập chuẩn (`aligner745.py`)**:
  - Nút **`⭐ Tự động thiết lập chuẩn`** tự nhận diện phim/anime/VietSub/thuyết minh/số tập và áp dụng cấu hình tối ưu nhất.

## 2. Đánh giá các nguồn miễn phí bạn hỏi
- **NotebookLM**: Hiện **không có API công khai miễn phí chính thức** để tích hợp tự động vào tool desktop chạy nền. Chỉ nên dùng thủ công trên web để tổng hợp bối cảnh/glossary cho bộ phim dài nhiều tập; không đưa nút giả vào tool.
- **`readbeyond/aeneas` vs `MahmoudAshraf97/ctc-forced-aligner`**:
  - `aeneas`: cũ (2017, Python 2.7/3.5, AGPLv3, khó build trên Windows Python 3.14). **Không khuyên dùng.**
  - `ctc-forced-aligner`: hiện đại (BSD-2-Clause, PyTorch/HuggingFace MMS-300M, hỗ trợ tiếng Việt `vie`). Đã tích hợp mềm trong **`aligner745.py`** (nếu chưa cài PyTorch sẽ tự dùng bộ đo WAV thực tế + cắt khoảng lặng an toàn).
- **Xử lý sạch sub cứng gốc (`subtitle_clean745.py`)**:
  - Mặc định dùng FFmpeg `boxblur` mịn gọn (hoặc `crop` nhẹ đáy / `mask`) để không dính sub chữ gốc.
  - Hỗ trợ cầu nối tùy chọn sang **`YaoFANGUK/video-subtitle-remover`** (STTN/LaMA, miễn phí 100%, chạy cục bộ) nếu bạn cài đặt sau.
