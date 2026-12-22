# BÁO CÁO KIỂM THỬ — AUTO REVIEW STUDIO 7.74 FINAL R8

Ngày kiểm thử: 2026-12-21

## 1. Bộ test mới R1–R8
- Chạy: `test_final774`, `test_r3_774`, `test_r4_774`, `test_r5_774`, `test_r6_774`, `test_r7_774`, `test_r8_774`
- Kết quả: **69 / 69 PASS (6.383s)**
- Các kiểm thử tích hợp thực tế mới trong `tests/test_r8_774.py`:
  - `test_vad_dispatch_honest_labeling_and_short_gap_recovery`: chạy FFmpeg MP4 30s thật, xác nhận nhãn `audio_energy_only`, phát hiện khoảng thiếu 12s (`min_gap_s=8.0`), báo lỗi `gpu_error` rõ ràng.
  - `test_default_whisper_vulkan_segment_uses_real_asr773_api`: xác nhận gọi đúng API `asr773.settings()` / `asr773.status()`.
  - `test_tts_cache_validates_wav_integrity_and_handles_middle_insert`: xác nhận file hỏng bị loại & tạo lại, chèn câu mới vào giữa chỉ tạo lại 1/3 câu, đổi `model_version` làm mới cache.
  - `test_key_events_coverage_requires_actual_text_not_just_timestamp_overlap`: xác nhận trùng timestamp nhưng lời kể không nhắc tình tiết -> `0.0%`.
  - `test_windows_tool_smoke_executes_real_modules_on_mp4`: chạy `run_8_step_smoke()` trên MP4 thật.

## 2. Phân loại chi tiết 37 test kế thừa v7.68 (90 tests: 53 PASS, 28 FAIL, 9 ERROR)
Không xóa test để làm đẹp số liệu. Toàn bộ 37 trường hợp chia làm 4 nhóm nguyên nhân từ yêu cầu kiến trúc mới (R1–R8):
1. **4 FAIL (`test_ollama_bounded_if_no_progress` × 4 lớp kế thừa)**: kỳ vọng thông báo `"Ollama"` của v7.68; từ R1–R8 đã loại bỏ hoàn toàn Ollama và trả `"Gemini required in 7.74"`.
2. **12 FAIL/ERROR (`Khong doc duoc anh cua tat ca canh da chon` & `IndexError` × 4 lớp kế thừa)**: fixture cũ của `test_bundle768.py` gọi `quick768.sample()` trên video giả lập thiếu khung hình hợp lệ.
3. **16 FAIL (`test_explicit_selection`, `test_images_and_stage_permission`, `test_invalid_response`, `test_excess_copy_no_fallback`, `test_http_no_retry_bad_request`, `test_timeout_and_server_busy_respect_long_pause`)**: kỳ vọng số lần retry/120s pause/URL cũ của v7.68, khác với cơ chế `max_model_tries774 = 4` và `free_ai_router774` hiện tại.
4. **5 FAIL/ERROR (`test_one_post_then_cached_and_recompute_on_source_change`)**: phụ thuộc fixture ảnh giả lập giống nhóm 2.

## 3. Giới hạn kiểm thử trong sandbox (trung thực)
- Không có tệp phim thật `Tru Tiên Tập 102 Vietsub.mp4` hoặc video `Screen Recording 2026-12-21 130356.mp4` trong sandbox.
- Không có Windows, GPU AMD Radeon RX 6550M, Whisper.cpp Vulkan, FFmpeg AMD AMF, Silero/WebRTC VAD cài sẵn hoặc Gemini API key thật để chạy full pipeline 23–28 phút và đo tốc độ 10–15 phút.
- Các mock trong unit test chỉ dùng để kiểm tra logic rẽ nhánh (lỗi `gpu_error`, chèn câu TTS), không tuyên bố là Whisper/TTS thật đã chạy.
