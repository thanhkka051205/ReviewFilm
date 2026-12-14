# Kết quả kiểm tra Review Studio 6

Ngày 14/12/2026. Bản này phát triển trên mã V5 fixed và sử dụng hai bộ hướng dẫn V2, bảng dựng tập 172 và mẫu anime đã gửi.

## Đã chạy

| Phần kiểm tra | Kết quả |
|---|---|
| Biên dịch Python, coi SyntaxWarning là lỗi | Đạt trên Python 3.12.16 và 3.14.10 |
| Bốn nhóm test_api_models, test_studio4, test_review_duration, test_clip_rules | 37/37 đạt |
| Toàn bộ bộ kiểm thử sau giải nén | 83/83 đạt trên từng phiên bản Python, đã tính 37 bài ở trên |
| Phụ thuộc chính cho Windows x64, Python 3.14 | Trình giải phụ thuộc tìm được 94 gói có bản cài nhị phân hoặc gói Python dùng chung. Chưa chạy Windows |
| Màn hình Chromium | 320, 390, 768, 900 và 1280 px, kiểm tra bốn trang, không tràn ngang |
| Giao diện | Đã thử lưu, mở lại, xóa dự án thử, nhập bảng JSON, nghe thử, tạo timeline, xem trước, đổi câu, cắt riêng, xuất MP4/SRT và tải ZIP |
| API cục bộ | Qwen2.5 0.5B Instruct qua giao thức tương thích OpenAI trả đúng trường JSON kiểm tra và trích tên trong một câu ngắn |
| Edge Nam Minh | Một yêu cầu thực tế gồm 4 câu tiếng Việt. Đủ bốn phần sau khi phân tách, 23 mốc từ, 8,93 giây tiếng, lần gọi và xử lý mất 14,91 giây |
| Piper VAIS | Đã tạo mẫu thật và đọc toàn bộ lời của bảng 172 bằng CPU |

## Lần chạy 720p với tập 172

Nguồn là video review 172 do người dùng cung cấp dài khoảng 538 giây. Chạy thử qua API FastAPI trên Linux bằng Python 3.14.10, Piper VAIS tốc độ 1,18×, khung ngang 1280 × 720, 30 hình/giây, mã hóa H.264 bằng CPU, tắt âm gốc, tắt nhạc và không cắt hình. Dùng mốc nội dung từ giây 4 đến giây 529 của bản review.

| Phép đo | Kết quả |
|---|---|
| Nhập bảng dựng JSON có sẵn | 67 dòng, 0,53 giây |
| Tạo giọng và timeline | 154 đoạn, 30,23 giây |
| Dựng hình, ghép, kiểm tra và đóng gói | 45,08 giây |
| Tổng từ lúc nhập video, gồm thời gian ứng dụng kiểm tra trạng thái | 77,07 giây |
| MP4 | 12.342 khung hình, luồng hình 411,400 giây, luồng tiếng 411,396 giây. Hai luồng cùng bắt đầu ở 0 |
| Đối chiếu | 154 khoảng cắt nằm trong 67 mốc nguồn, không chồng nhau. 154 mục SRT không chồng thời gian. Dòng cuối kết thúc ở 411,317 giây |
| Lời | TXT, SRT và voiceover của bảng JSON khớp chữ sau khi chuẩn hóa khoảng trắng |
| Bản 360p đối chiếu trước khi sửa độ trễ ghép | 68,53 giây tổng thời gian xử lý trên Python 3.12 |

Thời gian trên không bao gồm cài đặt, tải giọng, nhận dạng thoại hay AI tạo mới kịch bản. Máy khác, dịch vụ khác hoặc phim dài có thể mất nhiều thời gian hơn. Khoảng cách 4 mili giây là chênh lệch thời lượng hai luồng cuối. Nó không đo độ khớp hành động với từng chữ. SRT theo câu hoặc cụm. Cần nghe lại tên riêng và duyệt hình, nhất là những dòng đánh dấu thay hình. Thư mục Mau_172 chứa âm thanh trích nguyên luồng AAC của lần xuất 720p cùng lời và phụ đề. Phim nguồn và MP4 thử không nằm trong ZIP.

## Thử tái hiện lỗi

- Đưa bản nháp tập 170 dài khoảng 40,8 giây qua quy trình tự động. Dùng dịch vụ thử trên chính máy kiểm tra để cố ý trả thiếu cảnh 2, sau đó trả HTTP 504 ở lần viết nhóm 6 cảnh. Ứng dụng chỉ gửi lại cảnh 2, sau đó tách phần viết thành nhóm 1–3 và 4–6. VAIS và FFmpeg tạo thật 6 đoạn cùng MP4 và SRT. Dữ liệu mô phỏng chỉ để kiểm tra xử lý lỗi.
- Khi mất kết nối liên tục và chưa có thoại, ứng dụng giữ bản trước, hiện đúng giai đoạn. Thử nút Tiếp tục viết bằng Chromium với phản hồi mô phỏng, nhận lại đủ 7 đoạn của video kiểm thử.
- Đã thử phản hồi thiếu mã, sai mốc, dùng nhầm bằng chứng của cảnh khác, mâu thuẫn chữ trên hình, sai tập, hết hạn mức, đổi giọng và bấm Dừng. Mô phỏng sự cố GPU để kiểm tra chuyển sang CPU.
- Tiêu đề và liên kết YouTube chỉ làm tham chiếu. Không lấy được hình phát hoặc bản chép lời từ trình phát. Quy tắc anime lấy từ tư liệu V2 đã gửi. Không dùng chuyện của tập 172 cho tập 170.

## Giới hạn

Chưa chạy trực tiếp trên Windows, thiết bị Android, GPU của máy MSI hay OmniVoice CUDA. Chưa có khóa để gọi trực tiếp Gemini, OpenAI, Azure và ElevenLabs. Các tình huống dịch vụ trả phí dùng phản hồi thử. Không xác nhận mọi mã model đều có trên mọi tài khoản. Chưa đối chiếu thủ công toàn bộ cốt truyện tập 170 với phim gốc. Bản nháp có lời dẫn cũ không thay thế nguồn đầy đủ.

Trên Windows, dùng test_studio.bat để kiểm tra mã. Trong giao diện, dùng Kiểm tra kết nối và Tạo mẫu mới để thử đúng dịch vụ cùng giọng đang chọn.
