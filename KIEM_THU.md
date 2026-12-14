# Kiểm thử Review Studio 7.1

## Sửa lỗi tại cảnh 11

Đã chạy mã V7 trước sửa với 93 cảnh thử và phản hồi mô phỏng. Khi AI trả clip_indices dưới dạng 11 thay cho [11], bản cũ tạm dừng ở cảnh 11 với chính thông báo người dùng báo. Dùng cùng thư mục bộ nhớ đệm, chuyển từ model chỉ định sang Auto trên V7.1 và tiếp tục. Yêu cầu viết mới đầu tiên là cảnh 11 và kết quả đủ 93 cảnh theo đúng thứ tự. Đây là dữ liệu thử tạo riêng. Không có dữ liệu dự án hoặc khóa riêng của người dùng trong ZIP.

15 kiểm thử bổ sung bao gồm chuẩn hóa mã, từ chối mã mơ hồ, đối chiếu trích dẫn, sửa riêng một cảnh, tái sử dụng kết quả, phân trang và đổi khóa Gemini, hết thời gian chờ 429, ETA theo nhịp đo và cập nhật khi chờ. Đã chạy giao diện trên Chromium ở 1.366 px và 390 px, thử nút Tiếp tục với Auto, bộ đếm 10/93 sang 11/93 và hiển thị chờ API. Đã kiểm tra dữ liệu JSON gửi từ thư viện Google bằng máy chủ mô phỏng. Chưa gọi dịch vụ có tính phí bằng tài khoản thực.

## Đã chạy

- Linux CPU, Python 3.12 và 3.14. Mỗi phiên bản đạt 115/115 bài bằng `python -m unittest discover -s tests -v`. Đã biên dịch các mô-đun và bài kiểm thử với SyntaxWarning ở mức lỗi, kiểm tra cú pháp JavaScript. Bộ kiểm thử dùng dữ liệu tổng hợp, không cần phim tập 172.
- Đã giải phụ thuộc cho Windows x86-64 với các gói nhị phân trên Python 3.12 và 3.14. Chưa chạy tệp BAT trong Windows thật.
- Trình duyệt Chromium ở hai chiều rộng 1.366 và 390 px. Đã thử chọn thể loại, chuyển chế độ giọng, tải bản thu và SRT. Chưa thử thiết bị Android vật lý.
- Tạo giọng thật bằng Turbo và Nano trên CPU, cả giọng có sẵn và nhân bản từ mẫu giọng tổng hợp. Thử API CIT cục bộ, nạp được 25 lựa chọn và tạo WAV. Đã tạo 14 tệp MP3 mẫu theo thể loại.
- Video thử ngắn có 5 câu trên Python 3.12 và 4 câu trên Python 3.14. Đã thử nhập phim, nhập lời có mốc, tạo giọng, xuất, thay bằng bản thu toàn bài kèm SRT, thay riêng một câu và xuất lại. Thử Whisper medium trên bản tiếng Việt 19,27 giây, nhận 84 đơn vị có mốc và căn thành 5 đoạn.
- Các bài gọi AI biên tập và dịch dùng phản hồi giả lập. Chưa kiểm tra hạn mức thực của tài khoản người dùng, API đám mây trả phí, độ giống với giọng người dùng hoặc độ chính xác ngôn ngữ trên phim thật.

## Số đo tham khảo từ V7 cho 93 đoạn đã có kịch bản

Video thử là mẫu kiểm tra hình 640 × 360, 12 hình/giây, dài 18 phút 36 giây. Bảng dựng có 93 mốc với các câu tiếng Việt mẫu lặp lại. Giọng tham chiếu tổng hợp dài 4,11 giây. Dùng VieNeu Turbo trên CPU, 3 luồng, tốc độ đọc 1,1×. Các trọng số đã tải sẵn.

| Phép đo | Kết quả |
| --- | --- |
| Tạo giọng nhân bản và căn timeline | 128,37 giây |
| Xuất MP4 ở 360p, 30 hình/giây | 24,59 giây |
| Tổng hai bước | 152,96 giây |
| Thời lượng luồng hình / tiếng đo bằng ffprobe | 340,533 / 340,523 giây |
| Khoảng trống giữa các mốc SRT liền kề | 0,52 giây |
| Đối chiếu lời SRT với kịch bản sau chuẩn hóa | 93/93 câu khớp |

Phép đo dùng lời và mốc đã nhập, chưa tính lần tải dữ liệu đầu tiên, nhận dạng thoại, phân tích ảnh, viết, duyệt kịch bản hay dịch. Bản xuất thử mang nhãn nháp vì cảnh mẫu chưa được duyệt nội dung. Chênh khoảng 10 ms là chênh lệch tổng độ dài hai luồng, không chứng minh từng khung hình đúng nội dung. Phim thật, 1080p, câu dài và chạy nhiều tập cùng lúc có thể chậm hơn. Chưa đo trên laptop MSI hay dự án 93 cảnh của người dùng.

## Kiểm tra lại trên máy Windows

Chạy **test_studio.bat** sau lần cài đầu. Mở **Giọng đọc**, chọn một model và tạo mẫu mới. Dùng đoạn phim ngắn kèm SRT cùng bản cắt, nghe lại đầu, giữa, cuối và so tên trong TXT, bản đọc và phụ đề. Nếu gặp lỗi, giữ log của đúng dự án và che mọi khóa dịch vụ trước khi chia sẻ.
