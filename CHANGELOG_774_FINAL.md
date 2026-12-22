# CHANGELOG — AUTO REVIEW STUDIO 7.74 FINAL R8

## Tích hợp thực tế & sửa lỗi R7 -> R8 (21/12/2026)
1. **VAD thực tế (`trim_policy774.py`)**:
   - Đã thay lệnh gọi cứng `detect_non_silent_segments()` bằng hàm `detect_speech_segments()` thực sự chạy đúng backend đã chọn theo thứ tự: `silero_vad` (offline, cache model 1 lần trong `_SILERO_CACHE`) → `webrtcvad` → `ffmpeg_silencedetect`.
   - Khi fallback về `ffmpeg_silencedetect`, ghi rõ `is_speech_vad=False`, `detection_mode="audio_energy_only"` và cảnh báo chỉ phát hiện âm thanh, không phân biệt lời thoại với nhạc/hiệu ứng.
2. **Sửa API `asr773` & khôi phục khoảng thiếu ngắn (`trim_policy774.py`, `batch741.py`)**:
   - Sửa lỗi gọi sai `asr773.status().get("ok")` (`status()` trả `str`) và `asr773.invoke(str(wav), ...)` (thực tế nhận mảng PCM float32 và trả tuple `(rows, lang, gpu)`).
   - Giảm `min_gap_s` mặc định từ `45.0s` xuống `8.0s` ở cả `trim_policy774.recover_all_subtitle_gaps()` và `batch741.py`.
   - Phân biệt rõ 6 trạng thái: `ok`, `no_speech`, `whisper_not_installed`, `gpu_error`, `ffmpeg_error`, `whisper_error`; lưu lỗi vào `row["subtitle_gap_errors774"]`, không trả mảng rỗng rồi kết luận không có lời thoại.
3. **Kết nối cache TTS thực vào pipeline (`coverage774.py`, `batch741.py`)**:
   - `batch741.voices()` gọi trực tiếp `coverage774.synthesize_with_content_cache()` cho từng câu, dùng chung khóa SHA-256 gồm nội dung, `voice`, `engine`, `speed/rate`, `pitch`, `model_version` và hash file giọng tham chiếu (`ref`).
   - Kiểm tra file âm thanh hợp lệ thực sự bằng `_is_valid_audio_file()` (`soundfile.info()` / `wave.open()`, kiểm tra `frames > 0`, `samplerate > 0`, `duration > 0`).
4. **Kết nối kiểm tra tình tiết chính vào Bước 4 & Bước 6 (`coverage774.py`, `batch741.py`)**:
   - Thêm `build_key_events_from_cues_and_scenes()` tạo danh sách tình tiết (ID, timestamp nguồn, nhân vật, hành động, nguyên nhân, kết quả, bằng chứng hình ảnh, mức độ quan trọng).
   - Nâng cấp `evaluate_key_events_coverage()` kiểm tra nội dung lời kể thực tế (không chỉ dựa vào giao nhau timestamp). Gọi trong `batch741.write()` và `_timeline_with_auto_expand()`.
5. **Tự tiếp tục checkpoint Bước 6 (`batch741.py`)**:
   - Khi gặp 429/503/timeout/connection error trong vòng mở rộng, giữ toàn bộ câu đã đạt, lưu `expand_checkpoint774` với `status="WAITING_FOR_MODEL"`, cooldown ngắn và thử lại có giới hạn (không vô hạn, không chạy lại từ đầu).
6. **Công cụ kiểm thử Windows (`tools/kiem_thu_tru_tien_windows.py`)**:
   - Gọi trực tiếp `batch741.settings()`, `batch741.STAGES`, `asr773.status()`, `trim_policy774.recover_all_subtitle_gaps(..., min_gap_s=8.0)` và `coverage774.evaluate_key_events_coverage()`.
7. **Sửa lỗi nóng Bước 2 (`batch741.py`, `output741.py`)**:
   - Giữ đầy đủ bản vá `issues=[]`, `cur_cues` chống `UnboundLocalError`, và `.get("issues") or []` phòng thủ cho cache cũ.
