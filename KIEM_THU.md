# Kiểm thử Auto Review Studio 3

Bộ kiểm thử gồm 34 bài trên Python 3.12, Linux, FFmpeg và ffprobe 7.1.6. Chạy lại bằng `test_studio.bat` sau khi cài xong, hoặc dùng `python -m unittest discover -s tests -v` tại thư mục ứng dụng.

Tám bài dành cho bản 3 nằm trong `tests/test_prompt_v3.py`. Các bài kiểm tra hướng dẫn gửi tới bước viết và ghép hình của bốn thể loại cùng chế độ tự nhận diện, cách tách các truyện mẫu, hồ sơ nhân vật, dữ kiện chuyển tập, loại bỏ đoạn nối bị lặp, đọc JSON cũ, xuất tài liệu ở giao diện, đánh dấu thiếu hình và xử lý một câu đi qua hai góc. Bài dựng dùng FFmpeg với video và sóng âm tổng hợp, kiểm tra thời điểm đổi hình, chữ trong SRT, chỉnh lại một cụm và cộng dồn mốc khi ghép hai tập.

Các phản hồi AI và giọng dịch vụ được mô phỏng. Kết quả xác nhận cơ chế xử lý dữ liệu. Chưa đánh giá chất lượng lời dẫn, độ chính xác nhận diện cảnh, nhân vật hay phát âm của nhà cung cấp trên phim thật. Bản 3 chưa được chạy trên máy Windows và Android vật lý.

## Kết quả lưu từ bản Full v2

Các phép thử bổ sung bên dưới thuộc phiên bản trước.


Đã chạy 26 bài kiểm thử tự động trên Linux với Python 3.12 và FFmpeg. Bộ kiểm thử nằm trong thư mục tests.

| Thử nghiệm bổ sung | Kết quả |
| --- | --- |
| Giao diện Chromium rộng 1.380 và 390 pixel | Mở được Hàng đợi và Timeline, không tràn ngang trang |
| Tải 20 video ngắn qua trình duyệt | Hiển thị đủ tên 20 tệp |
| 20 video thử, 3 tác vụ đồng thời | 20 MP4, 20 SRT, 20 TXT. Độ lệch lớn nhất giữa độ dài hình và tiếng khoảng 16,3 ms |
| Ghép hai tập với giọng Piper tiếng Việt | Một MP4 cùng SRT liên tục 4 câu, giữ thứ tự và chuyển thông tin nhân vật |
| Dựng dọc 720 × 1.280, lưu lại tên mới | MP4 chỉ có H.264 và AAC, SRT riêng theo tên người dùng chọn |
| Mẫu chữ ở đáy khung hình | Phát hiện 16% dưới và 0% trên |
| Nguồn tổng hợp 25 phút, 50 đoạn | Hình, tiếng và mốc SRT cuối 494,25 giây |
| Nguồn tổng hợp 60 phút, 102 đoạn | Hình 1.097,00 giây. Tiếng và mốc SRT cuối 1.097,01 giây |
| Giọng thật | Đã tạo WAV bằng Edge Nam Minh và Piper tiếng Việt |
| Whisper base | Đã thử nghe lại WAV. Có nhầm tên và một số âm, nên dùng kết quả để rà soát |

Hai bài thử dài dùng hình và tiếng tổng hợp có độ dài do bài thử đặt. Kết quả đo đồng bộ kỹ thuật, không dự báo độ dài hoặc chất lượng lời kể của từng phim. Lô 20 video dùng kịch bản mô phỏng cùng FFmpeg và Piper thật. Chưa thử 20 phim dài song song.

Đã kiểm tra xử lý âm thanh với phản hồi mô phỏng cho Gemini, OpenAI, ElevenLabs và máy chủ TTS. Chưa chạy bằng khóa trả phí, chưa đo độ giống giọng người dùng và chưa thử trên Android hay Windows vật lý. Đã mở sáu liên kết TikTok để đối chiếu hình và bố cục, chưa có toàn bộ bản chép lời để so sánh giọng kể. Ứng dụng dựa trên khung hình lấy mẫu và phụ đề. Cần kiểm tra lại danh tính, mốc hé lộ và cảnh được gắn cờ trước khi phát hành.
