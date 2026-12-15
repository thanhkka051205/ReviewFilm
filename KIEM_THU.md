# V7.31

Xem KIEM_THU_7_31.log và HUONG_DAN_NANG_CAP_7_31.md. 245 mục được phát hiện. Hồi quy chia nhóm do timeout, hai kỳ vọng test cũ đã sửa và kiểm thử lại. Không tuyên bố một lượt chạy toàn bộ sạch. Kiểm thử API/AI/TTS bằng dữ liệu mẫu, chưa xác minh cài Windows/APK.

# Kiểm thử 7.30

239 mục chạy toàn bộ: 235 đạt, 4 skip (3 SDK Gemini, 1 clone CPU cũ), 0 failure/error. 7 test mới đạt; FFmpeg thực trên ba nguồn tổng hợp, chọn tập 1 và 3, kiểm tra SRT/CSV, không thay lời gốc; AI/TTS giả lập. Node --check và import Python đạt. Chưa chạy Windows/UI thật hay cả mùa bằng API thật. Xem KIEM_THU_7_30.log.

# Kiểm thử 7.29

232 mục chạy toàn bộ trên mã cuối: 228 đạt, 4 skip (3 thiếu SDK Google, 1 clone CPU đời cũ), 0 failure/error. 11 test mới đạt. Python/JS syntax đạt. Log `KIEM_THU_7_29.log`. Bài thử FFmpeg thực dùng video và WAV tổng hợp; AI/TTS giả lập. Phim Frieren thật được quét hình học: 80 khoảng hình, 66 cửa sổ, 27 vùng ứng viên khi giả định đủ dữ kiện. Chưa chạy AI/TTS/ASR thật hoặc Windows.

# Kiểm thử 7.28

221 mục chạy toàn bộ: 217 đạt, 4 skip, 0 failure/error. 7 test mới đạt. Log `KIEM_THU_7_28.log`. Phép đo kích thước prompt trên 7 cảnh giả định: 29.775 → 6.269 ký tự chưa tính schema. Chưa kiểm thử API thật/Windows.

# Kiểm thử 7.27

210 test hồi quy: 206 đạt, 4 skip. 4 test mới đạt riêng. Tổng hợp 214 mục, 210 đạt, 4 skip, 0 failure/error. Python/JS syntax đạt. API và nút cài kiểm thử giả lập; chưa cài Windows hoặc chạy API thật. Benchmark ngắn 3s/2 góc 640x360, 90 frame cả hai bản, xem hướng dẫn. Log `KIEM_THU_7_27.log`.

# Kiểm thử 7.26

210 mục: 206 đạt, 4 skip, 0 failure/error. Log `KIEM_THU_7_26.log`. 7 test mới đạt, API catalog và route CIT đã bỏ kiểm tra đạt; Python và JS compile đạt. Voicebox backend và API AI giả lập, chưa chạy bộ Voicebox Windows hoặc tải model thật. Xem `HUONG_DAN_NANG_CAP_7_26.md`.

# Kiểm thử v7.25

203 mục chạy một lần trên mã cuối: 199 đạt, 4 skip (3 SDK Google chưa có, 1 clone CPU đời cũ). 13 test model mới đạt. Kiểm tra Chromium HTML/JS thực qua FastAPI bridge và catalog giả lập đạt. Không gọi API thật, chưa xác minh billing/quota, chưa thử Windows. Xem KIEM_THU_7_25.log và KIEM_THU_BROWSER_7_25.log.

# Kiểm thử v7.24

190 mục tổng hợp từ các lượt chạy: 186 đạt, 4 skip. Lượt chạy toàn bộ bị timeout; 13 test mới chạy lại trên mã cuối đều đạt. Xem KIEM_THU_7_24.log và HUONG_DAN_NANG_CAP_7_24.md. API, TTS, ASR thật chưa được xác nhận.
