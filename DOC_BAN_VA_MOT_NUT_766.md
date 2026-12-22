# Bản vá một nút Chạy cho Auto Review Studio 7.66

Chỉ dùng trên **Full v7.66**. Đóng Studio, sao lưu mã đã sửa riêng, rồi giải nén ZIP vào thư mục có `CHAY_STUDIO.bat` (không tạo thêm một tầng thư mục). Bản vá không có `du_an`, `.venv` hoặc `.env`. Mở lại, nhấn Ctrl+F5 và chọn **Tự sửa và xuất cả lô** ở chế độ Review có kiểm duyệt nghiêm. Không cần cài lại môi trường hay nhập lại video. Giao diện vẫn hiện 7.66.

## Thay đổi

- Nếu khởi tạo tác vụ thất bại, giải phóng khóa lô để không treo trạng thái “Đang chạy”. Thử lại khi lỗi ở bước 8 dùng lại luồng tự động tới xuất, không dừng nhầm ở bước 7.
- Hiện thời gian đã chạy và ước tính còn lại **cho bước hiện tại**, khi có đủ dữ liệu. Không dùng số liệu cache hoặc thời gian chờ quota làm tốc độ xử lý. Chưa dự báo chính xác giờ ra video đầu tiên hoặc giờ xong toàn lô.
- Khi bật **Dựng nhanh** và phụ đề cháy, việc sửa riêng một câu không bắt mọi nhóm cảnh mã hóa lại. Các nhóm không đụng phần chữ sửa được dùng lại nếu hình nguồn, mốc, thiết lập và chính tệp cảnh đệm vẫn khớp. Đổi kiểu chữ hoặc thiết lập chung vẫn vô hiệu hóa kết quả liên quan. Nhóm đã lưu bằng phiên bản trước sẽ tạo bộ nhớ đệm mới ở lần đầu.
- Không thay cơ chế chạy hết một công đoạn cho cả lô, không bỏ kiểm duyệt bản dựng cuối, không đổi độ phân giải/FPS, không mở rộng nơi được gọi Gemini. Lỗi thiếu nguồn/thiếu mô hình hay thiếu bằng chứng vẫn có thể chặn xuất; không tự đánh dấu đạt hoặc thử vô hạn.

## Kiểm chứng

6 kiểm thử tự động (phạm vi dự đoán tiến độ, khóa tác vụ và khóa cache phụ đề), cộng kiểm tra cú pháp Python/JS. Bài đo FFmpeg thật trên Linux CPU, clip thử 24 giây 720p, 12 cảnh chia 3 nhóm; dùng dữ liệu thử và bộ nối âm thử, không chạy toàn UI, TTS hoặc AI.

- Sửa một phụ đề khi đã có cảnh đệm: mã hóa nhóm cảnh **5,15 → 2,01 giây**, tái dùng 8/12 cảnh.
- Bản MP4 sửa chữ có cùng checksum theo từng khung hình giải mã với bản dựng sạch và v7.66 trên bài đo này. Đồng hồ đủ 576 khung ở 24 fps. Thời gian ghép tiếng, kiểm tra kỹ thuật và ZIP ghi riêng trong tệp số liệu.
- Không suy rộng sang 10 bộ, lần chạy nguội, Windows của bạn, hay tốc độ toàn bộ quy trình. Chưa kiểm chứng máy Windows, Ollama/VieNeu thực hay một tập phim đầu-cuối.

## Trước khi đăng

Không dùng bản vá để né Content ID. Chuẩn bị hình, nhạc và tiếng bạn có quyền sử dụng; ưu tiên lời bình, đồ họa tự làm và nhạc có giấy phép hoặc YouTube Audio Library (ghi công nếu bản nhạc yêu cầu). Khi bị hạn chế, mở YouTube Studio để xem đó là Content ID claim hay video bị gỡ do bản quyền. Không tự khiếu nại nếu chưa có căn cứ. Không phần mềm dựng nào có thể xác nhận “không dính gậy”.
