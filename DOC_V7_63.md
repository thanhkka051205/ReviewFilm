# Auto Review Studio v7.63

Bản nâng cấp từ đúng gói Google Drive v7.62 (SHA-256:
`9f2673057347c5b359e2c5b7b047c8e40455e4ba5c86ad9591c9bb3b524de64f`).
Không đổi phiên bản prompt viết kịch bản.

## Cài thử an toàn trên Windows

- Full: giải nén vào một thư mục thử **riêng**, rồi mở `run_ui.bat` như thường lệ.
  Không đè lên thư mục đang làm phim. Gói không chứa `.env`, `.venv` hoặc `backend/`.
  Không có tám bài kiểm thử PitchMind đã được nêu trong bàn giao.
- Patch: dành cho **bản sao sạch của v7.62**. Chép các tệp trong ZIP vào thư mục gốc
  của bản sao với đúng cấu trúc. Không xóa thư mục dự án, phụ đề, giọng hoặc model cũ.
- Nút **Cân âm lượng bản xuất** ở mục Hình và phụ đề, mặc định tắt.
  Khi bật, FFmpeg đo bản pha cuối, cân âm hai lượt ở ngưỡng mục tiêu −14 LUFS,
  rồi kiểm lại AAC sau mã hóa. Nếu đo được mà bản xuất không đạt −14 ± 1,5 LUFS
  hoặc vượt −1,0 dBTP, giữ trạng thái lỗi thay vì báo đạt. Im lặng: `NOT_CHECKED`.

## Những thay đổi

- SRT thành phẩm và chữ gắn vào video ưu tiên ngắt tối đa hai dòng cân bằng,
  không chia giữa từ, không sửa timestamp và giữ các lượt nói đã đánh dấu.
  Với câu không vừa hoặc đọc quá nhanh, vẫn giữ lời đầy đủ và cảnh báo cần xem.
- Gộp mảnh OCR chỉ khi liền kề; tránh gộp nhầm thoại giống nhau cách xa
  hoặc câu có dấu hiệu đảo nghĩa phủ định. Đây không phải xác nhận từ vựng đúng 100%.
- Chuẩn hóa phụ đề dùng lựa chọn Gemini đang lưu và tôn trọng tùy chọn gửi cloud;
  không ghi đè bản gốc hoặc các ID chưa xác nhận. Giao diện hiện số câu còn lại.
- QC lấy SRT theo mốc bản dựng, không lấy nhầm SRT nguồn, và chạy trong thư mục
  tạm trước khi đóng gói/xuất. Nếu chế độ chặn gặp FAIL, giữ báo cáo lỗi
  `*_qc_failed.json` trong thư mục làm việc, không công bố ZIP thành phẩm.
  Báo `NOT_CHECKED` khi chưa đủ phép kiểm và không chấm 100 cho phép đo thiếu.
  SafeVision nếu có chỉ đề xuất làm mờ, không sửa video.
- Gói full không mang theo log phiên làm việc `logs/studio.log` của bản đầu vào.

## Xác minh

- 22 kiểm thử mục tiêu đạt trên Linux Python 3.12, bao gồm 8 bài mới,
  cộng các nhóm deep757, deep758, deep759. Đã kiểm tra cú pháp JS/Python.
- Đã chạy FFmpeg và giải mã AAC thử: −14,06 LUFS / −9,91 dBTP với một tín hiệu thử.
  Một phép thử độc lập trên tín hiệu tổng hợp khác: −14,06 LUFS / −13,23 dBTP.
- Chưa chạy toàn bộ FastAPI trên Windows Python 3.14, chưa gọi Gemini thật,
  chưa render cả tập anime 23 phút. Chưa xác nhận tốc độ hay kết quả từ vựng trên phim thật.
  Lượt xác minh tiếp theo nên dùng một tập ngắn có SRT nguồn chuẩn, đối chiếu Step 4
  (ID thiếu, 429 và giữ cảnh hợp lệ), Step 6 (mốc hình–tiếng) và Step 7–8
  (QC trước xuất, mở MP4 đã lưu) trước khi chạy cả lô.
