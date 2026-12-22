# Biên bản kiểm thử 7.40

Môi trường Linux CPU, Python và FFmpeg. Các phép thử dưới đây dùng dữ liệu thử, không có 12 tập phim gốc của người dùng.

| Hạng mục | Kết quả |
| --- | --- |
| Python unittest discover trong tests | 619 mục trong 105,881 giây. 618 đạt, 1 bỏ qua do mô-đun clone 6.1 đã ngừng dùng từ 7.20 |
| Kiểm thử logic JavaScript | 19 đạt |
| Chromium | Mở giao diện desktop và màn hình 393 px, chọn lộ trình, xuất SRT, cập nhật gói YouTube, không ghi nhận lỗi trang trong kịch bản thử |
| Mẫu SRT dựng lại theo ảnh | Từ 278 còn 263 câu. Khi thay nội dung nhận diện, giữ cả 278. Có thể đặt 15 câu thủ công hoặc tắt cắt |
| Mốc SRT và chương | Thử MKV có phụ đề nhúng, nhãn nhạc Nhật, trailer lặp, giới thiệu tập sau và cảnh sau credit |
| OCR | Tesseract đọc đúng hai dòng Việt được tạo sẵn, lần đầu 0,433 giây, dùng lại kết quả 0,008 giây |
| Phân loại nhạc | Thử trọng số INT8 trên mẫu âm thanh lặp dài 100 giây. Đánh dấu 0–24 giây ở đầu, giữ vùng cuối khi có thoại trong SRT |
| Phân bổ 60, 90 và 120 phút | Mô phỏng 12 tập × 110 sự kiện. Cả ba phương án chọn sự kiện đủ 12 tập theo thứ tự và có tổng dự kiến lệch dưới 100 giây trên bộ dữ liệu thử |
| Dựng liên tục | 12 nguồn thử × 18 giây, 640 × 360, 24 fps. Mỗi tập có 5 câu gồm nhạc và giới thiệu tập sau, còn 2 câu nội dung. Piper tiếng Việt và FFmpeg thật, phần viết dùng lời dựng sẵn để kiểm tra luồng |
| Kết quả một lượt dựng | 216 giây nguồn, 20,063 giây MP4, 33,8 giây xử lý. Giải mã toàn phim thử, kiểm tra 39 liên kết tải, cập nhật tiêu đề và ảnh riêng mà không thay đổi thời điểm sửa MP4 |

Thời gian thử không dự đoán tốc độ dựng anime trọn mùa. Chưa chạy BAT trên Windows, chưa đo mã hóa GPU, chưa thử viết trọn bộ bằng Ollama thật hoặc chấm chất lượng kịch bản trên phim gốc. Bài thử 12 tệp ngắn không đủ dữ kiện để đạt 90 phút nên báo cáo có cảnh báo thiếu thời lượng. Dự báo phân bổ chỉ là kiểm tra thuật toán chọn cảnh.

## Tự kiểm tra sau khi cài

Chạy KIEM_TRA_740.bat sau khi cài xong Piper và FFmpeg. Tệp này chạy 12 bài kiểm thử mới và dựng thử bằng dữ liệu nhân tạo, không gọi API viết bài. Muốn xem lại tệp thử trong thư mục mới, dùng lệnh sau trong thư mục ứng dụng.

```bat
.venv\Scripts\python.exe tools\smoke740.py --piper --keep thu_12_tap
```

Các biên bản có số 7.39 trở về trước chỉ mô tả bản cũ.
