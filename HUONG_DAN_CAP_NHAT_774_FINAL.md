# HƯỚNG DẪN CẬP NHẬT — AUTO REVIEW STUDIO 7.74 FINAL R8

1. Tắt hoàn toàn Auto Review Studio nếu đang chạy.
2. Giải nén **`AutoReviewStudio_774_FINAL_R8_FIX.zip`** đè vào `D:\auto_movie_review` (hoặc cài sạch bằng **`AutoReviewStudio_774_FINAL_R8_FULL.zip`**).
3. Khởi động bằng `CHAY_STUDIO.bat` (môi trường `.venv`).
4. (Khuyến nghị trên Windows để dùng VAD lời thoại thật thay cho `ffmpeg_silencedetect`): cài `webrtcvad` hoặc `silero-vad` vào `.venv`.
5. Kiểm thử nhanh trên máy Windows bằng công cụ đã nối hàm sản xuất:
   `.venv\Scripts\python.exe tools\kiem_thu_tru_tien_windows.py "D:\duong_dan\Tru Tiên Tập 102 Vietsub.mp4" --run-pipeline`
