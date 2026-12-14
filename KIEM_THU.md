# Review Studio 5 · Phạm vi kiểm thử

## Đo trên bản nháp Tiên Nghịch tập 170

Tệp người dùng gửi dài khoảng 40,73 giây, 1280 x 720, 30 hình/giây, gồm một luồng hình và một luồng âm thanh, không có luồng phụ đề. Bản đã dựng có lời kể cũ nên không thể dùng âm thanh này để xác nhận toàn bộ thoại nhân vật hoặc diễn biến tập gốc.

Phép thử dùng sáu câu tiếng Việt soạn sẵn cho sáu khoảng hình. Đo từ lúc đưa MP4 vào ứng dụng cho đến khi lấy được ZIP kết quả qua API trên cùng máy, ở 720p, 30 hình/giây, không cắt chữ, không thêm nhạc, không dịch, không có thẻ đầu và cuối. Đã có sẵn thư viện và dữ liệu giọng. Đây là từng lần đo riêng, chưa bao gồm thời gian gọi AI để hiểu hình và viết kịch bản.

| Giọng | Thời gian xử lý | Luồng hình MP4 | Luồng tiếng MP4 | Số mục SRT |
|---|---:|---:|---:|---:|
| Piper VAIS trên CPU | 8,60 giây | 20,167 giây | 20,182 giây | 6 |
| Edge Nam Minh qua mạng | 33,80 giây | 22,067 giây | 22,053 giây | 12 |

Đã giải mã âm thanh của cả sáu đoạn hình trước khi ghép lời ở mỗi lần thử. Tất cả mẫu âm đều bằng 0 ngay cả khi đầu vào gửi thông số âm lượng nguồn cũ ở mức 100. Đã kiểm tra gói xuất, đối chiếu văn bản SRT sau khi chuẩn hóa khoảng trắng với lời gửi đọc và đo chênh lệch hai luồng dưới 16 mili giây. Sai khác giữa cách phát âm thực tế và chữ vẫn cần nghe rà, nhất là tên riêng. Tổng thời lượng bản thử do giọng và khoảng nghỉ quyết định.

Một bài thử Edge riêng gồm tám câu đã dùng hai lượt gửi, tạo 20,35 giây âm thanh trong 5,61 giây. Lần kế tiếp với cùng dữ liệu dùng lại bản lưu. Kết quả phụ thuộc tải dịch vụ. Không suy ra rằng mọi bản dựng sẽ xong trong 3–5 phút.

## Đã chạy trực tiếp

- Python 3.12 và FFmpeg trong môi trường Linux. Tải giọng Piper kèm kiểm tra mã băm, tổng hợp Piper và Edge, thử Whisper Base cục bộ trên bản nháp. Whisper trả về 10 đoạn, bao gồm giọng kể cũ nên chỉ dùng kiểm tra kỹ thuật.
- Máy chủ thử tương thích OpenAI với Qwen2.5 0.5B Instruct trên CPU đã trả JSON đúng cho kiểm tra kết nối và yêu cầu trích tên ngắn. Đây là bài thử giao thức, chưa đánh giá khả năng viết toàn bộ phim.
- Trình duyệt Chromium ở các chiều rộng 320, 390, 768, 900 và 1280 điểm ảnh. Kiểm tra các trang, nhập video, nghe Piper, dùng lời nhập tay, tạo timeline, xem thử, sửa điểm cắt, đọc lại, xuất, tải và mở gói kết quả. Không phát hiện lỗi JavaScript trong lượt thử. Có phản hồi lỗi dự kiến khi kiểm tra thiếu khóa.
- Nhập 20 video thử và 20 SRT, sắp xếp theo số tập, tạo giọng thật bằng Piper, ghép bộ bằng FFmpeg và xác nhận 20 mục SRT không chồng thời gian. Phần trả lời của model viết được mô phỏng.

## Kiểm tra có mô phỏng và giới hạn

Chạy **test_studio.bat** sau khi cài để kiểm tra. Các bài kiểm tra dùng dữ liệu giả ở bước cần khóa, có cả tình huống trả sai màu, thiếu ảnh, mã cảnh không khớp, dẫn chứng sai, phụ đề mâu thuẫn, SRT quá dài, thay SRT, giới hạn API và Edge mất kết nối. Bài thử riêng xác nhận ứng dụng dùng lại kịch bản sau khi gián đoạn. Một số bài dựng cần FFmpeg kèm ffprobe.

Chưa có khóa hợp lệ để chạy trọn quy trình đọc ảnh, viết lời và tổng hợp qua Gemini, OpenAI, ElevenLabs hay Azure. Phản hồi yêu cầu xác thực không xác nhận quyền sử dụng model. Chưa kiểm tra OmniVoice với giọng cá nhân, Windows và điện thoại Android thật. Hãy thử **Kiểm tra kết nối** với tùy chọn đọc hình đang bật và **Tạo mẫu mới** trên máy sản xuất. Các giới hạn, chi phí và quyền dùng phụ thuộc tài khoản. Chưa có bản phim gốc kèm SRT tương ứng để đánh giá độ chính xác nội dung toàn tập.
