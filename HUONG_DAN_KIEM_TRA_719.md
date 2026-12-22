# Kiểm tra đúng gói Auto Review Studio v7.19 CIT

## Cách dùng

1. Tắt Studio. Giải nén bốn tệp trong ZIP bổ trợ vào thư mục đang chạy `D:\auto_movie_review` (cùng cấp với `studio_server.py` và `.venv`).
2. Mở `KIEM_TRA_719.bat`. Công cụ đối chiếu SHA-256 của các file mã nguồn, cấu hình tĩnh, giao diện và bốn module test được đóng trong ZIP v7.19. So sánh văn bản đã chuẩn hóa xuống dòng CRLF/LF. Không kiểm tra `.env`, phim, dữ liệu dự án, giọng mẫu hoặc thư viện đã cài.
3. Nếu file đúng bản, chạy chính xác 51 test của v7.19. Kết quả PASS chỉ nói về bộ test đó. Nếu có file thiếu/khác, công cụ dừng (exit code 2) và báo tên file để bạn đối chiếu.
4. Chỉ kiểm tra phiên bản file, không chạy test: `KIEM_TRA_719.bat --check-only`.
5. Muốn kiểm tra cả module cũ/custom, dùng `test_studio.bat` như trước. Công cụ bổ trợ không xóa, di chuyển hoặc thay đổi chúng. Các lỗi test cũ vẫn cần mã nguồn test để đánh giá khả năng tương thích.

## Kết luận từ log Windows bạn gửi

- Cài đặt đã kết thúc bằng `Review Studio 7.19 OK`.
- 148 test được chạy, báo 8 failures (gồm 3 subtest màu thuộc cùng một test) và 2 errors. Cảnh báo ngay đầu xác nhận 11 module ngoài gói. Cả 51 test thuộc bốn module trong ZIP v7.19 đều có kết quả `ok` trong log.
- `test_clone61`: import hàm `fit_clone_rows` không tồn tại trong mã hiện tại; chưa xác nhận tính năng clone thực tế bị lỗi.
- `test_review_duration`: `speed_factor=1.12` không hợp lệ với giới hạn hiện tại; prompt đã thay đổi. Cần kiểm tra hợp đồng chức năng cũ nếu bạn vẫn dùng nó.
- `test_clip_rules`: style phụ đề ASS khác kỳ vọng cũ.
- `test_studio4`: danh mục giọng hiện có 14 thay vì 12.
- `test_studio5`: ba subtest yêu cầu model `gemini-3.8-flash`, nhưng chế độ Auto đang ưu tiên model mới; một test khác mong `vision_model` cố định thay vì để trống (Auto). Test gián đoạn Edge TTS cũng khác chính sách fallback hiện có.

Không sửa ứng dụng chỉ để làm các assertion cũ thành PASS. Nếu cần bảo đảm tính năng cũ, sao lưu rồi gửi cả thư mục `tests` (đặc biệt các file có lỗi), không gửi `.env` hay API key.

## Lưu ý

Công cụ bổ trợ giữ nguyên mã chức năng, model, preset review và dữ liệu. Bộ test chính dùng dữ liệu giả lập và đặt thư mục dự án kiểm thử tạm thời; log kiểm thử có thể được ghi vào thư mục logs theo cơ chế sẵn có. Không thay cho kiểm tra API thật, render thực tế, clone giọng hay giao diện trên Windows. SHA-256 là đối chiếu với bản ZIP đã giao, không phải chứng thực toàn bộ môi trường Python hoặc các file ngoài danh sách.
