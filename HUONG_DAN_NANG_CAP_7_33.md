# Auto Review Studio 7.33 - Media Source Check

## Lỗi được xử lý

- Log 7.31 của Kyoufu Collector tập 10: FFmpeg trích ảnh thoát mã 69. Chưa có stderr nên không thể biết lỗi encoder, giải mã, tệp, dung lượng hay quyền ghi.
- Log 7.32 xác nhận đã chạy phiên bản mới. VSE chưa cài; không có phụ đề nhúng hợp lệ; FFmpeg không tách được rãnh âm thanh 1 (thoát mã 1) trước khi Whisper chạy. Không phải lỗi Gemini.
- Bản 7.33 kiểm tra metadata bằng ffprobe, phân biệt rãnh không tồn tại và rãnh tồn tại nhưng không giải mã được. Dùng đúng index rãnh đã chọn, không tự đổi sang bản lồng tiếng/ngôn ngữ khác.
- Lưu stderr, codec, số rãnh, thời lượng giải mã và lỗi theo từng nguồn. Khi OCR và ASR đều thất bại, hiển thị cả hai nguyên nhân, không che lỗi OCR bằng lỗi ASR cuối cùng. Tệp `subtitle_report732.json` vẫn dùng tên cũ để tương thích giao diện và cache.
- Trích ảnh FFmpeg thử thêm bộ mã hóa MJPEG một luồng với cùng vùng crop và mật độ lấy mẫu khi lệnh đầu thất bại. Tách PCM thử bộ lọc tương thích không high-pass nhưng vẫn căn timestamp. Chỉ nhận lệnh giải mã thành công, từ chối dữ liệu thiếu rõ ràng; không tự lờ lỗi giải mã. Không sửa phim gốc.
- Nút **Kiểm tra nguồn / rãnh tiếng** ở phần lấy phụ đề: đọc metadata của tập đang mở, hiện số rãnh và trạng thái OCR, xuất `media_check733.json`. Metadata không chứng minh toàn bộ video lành lặn.

## Cài bản vá

1. Tắt Studio, sao lưu thư mục dự án, giải nén PATCH vào thư mục Studio 7.32 (ví dụ `D:\auto_movie_review`) và ghi đè. Giữ `.env`, `du_an`, `.venv`, `.venv_vse`, model, cache cũ. FULL dành cho cài mới.
2. Mở lại Studio, Ctrl+F5, xác nhận log `Studio 7.33`.
3. Chọn tập 10. Bấm **Kiểm tra nguồn / rãnh tiếng**. Nếu có rãnh âm thanh, chọn đúng số và ngôn ngữ ở phần phụ đề/chép tiếng gốc. Nếu không có tiếng, chỉ lấy chữ trên màn hình hoặc nhập SRT đúng tập. Nếu ffprobe báo không đọc được, kiểm tra tệp gốc và nhập lại từ bản tải đầy đủ.
4. Cài VSE một lần qua Phụ thuộc > VSE Offline > Cài đặt hoặc `setup_subtitles_offline.bat`. Cần Python 3.12 x64, Git for Windows, Internet lần đầu và dung lượng trống. Bộ cài sử dụng môi trường riêng. Hướng dẫn đầy đủ ở `HUONG_DAN_NANG_CAP_7_32.md`. Bản vá không chứa model VSE và không tự cài lên PC.
5. Chọn Auto Offline hoặc VSE; với VietSub chữ tiếng Việt, chọn đúng ngôn ngữ màn hình. Chạy lại tập chưa đủ nguồn. Không bật lấy lại toàn bộ tập đã có SRT nếu không cần.

## Kiểm tra sâu nếu tập 10 vẫn lỗi

Kéo tệp video cần kiểm tra vào `KIEM_TRA_NGUON_733.bat` (hoặc chạy rồi nhập đường dẫn). Chương trình kiểm tra metadata và giải mã 10 giây đầu mỗi rãnh, không xuất hoặc sửa phim. Báo cáo nằm trong thư mục Studio: `kiem_tra_nguon_733.json`.

Muốn kiểm tra toàn bộ file, mở CMD trong Studio, chạy:

```bat
.venv\Scripts\python.exe media733.py "D:\duong_dan\tap10.mp4" --full
```

`--full` giải mã tất cả rãnh video/âm thanh đến đầu ra null, có thể lâu với phim dài. Nếu metadata không nhận được rãnh, hoặc giải mã thật vẫn thất bại, cần xem stderr hoặc thay file. Một file hỏng không thể được bảo đảm khôi phục bằng cách đổi model AI hay bỏ qua lỗi.

Gửi lại `kiem_tra_nguon_733.json` hoặc `subtitle_report732.json` nếu cần xác định nguyên nhân chính xác; báo cáo không chứa API key. Có thể kiểm tra phim gốc đã tải và bản sao trong dự án để phân biệt nguồn hỏng và lỗi khi sao chép. Không xóa dự án trước khi sao lưu.

## Kiểm thử và giới hạn

- 10/10 test mới đạt: hai rãnh tiếng với tín hiệu khác tần số, tệp không tiếng, tệp MP4 giả hỏng, retry lọc PCM và JPEG, bỏ dữ liệu dở, hủy, từ chối PCM thiếu, lưu báo cáo, endpoint kiểm tra.
- 65/65 test hồi quy liên quan đạt, gồm subtitle732 (12), batch731 (6), studio72 (17), season730 (7), performance727 (4), api_models (19).
- FFmpeg chạy thật trên video tự tạo. Lỗi encoder/giải mã trong một số test được giả lập. Chưa có video Kyoufu Collector tập 10 thật; chưa biết lỗi FFmpeg gốc của tệp đó. Chưa chạy toàn bộ test của Studio, chưa xác nhận cài VSE/Whisper thật trên Windows, chưa biên dịch EXE/APK.
- Chế độ giải mã nghiêm ngặt có thể từ chối video hỏng mà bộ phát vẫn phát được một phần. Đây là chủ đích để không tạo phụ đề thiếu nhưng báo hoàn tất; bản sửa không phải công cụ sửa MP4 bị hỏng.
