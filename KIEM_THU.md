# Kiểm thử Review Studio 4 · 13/12/2026

## Đã chạy trực tiếp

| Kiểm tra | Kết quả quan sát |
| --- | --- |
| Khởi động trên Linux, Python 3.12 và FFmpeg 7.1.6 | Máy chủ web hoạt động, không cần kết nối tài khoản để mở |
| Giao diện Chromium | Kiểm tra bốn trang ở chiều rộng 320, 390, 768, 900 và 1280 px. Không phát hiện tràn ngang. Kiểm tra thêm màn dựng ở 1400 px |
| Thao tác qua trình duyệt | Nhập video 54 giây, thử bố cục, nhập lời, tạo giọng, xem khung đầu và cuối, xem đoạn, lưu điểm cắt, sửa lời, đọc lại, xuất, tải ZIP và mở lại dự án. Không có lỗi JavaScript chưa xử lý |
| Tải thành phẩm | Kiểm tra CRC và 5 tệp trong ZIP gồm hình tiếng MP4, SRT, lời, bảng dựng và phiếu kiểm tra |
| Máy chủ tương thích OpenAI | Đã gọi Qwen2.5 0.5B Instruct cục bộ qua API Chat Completions. Trả đúng JSON kiểm tra. Ở phép thử tách tên model viết “Minh” thành “minh”. Đây chỉ là phép thử giao thức. Máy chủ này và trọng số Qwen không nằm trong ZIP |
| Danh mục OpenRouter | Nạp được 462 lựa chọn đã lọc từ danh mục công khai tại thời điểm thử. Chưa kiểm tra quyền gọi từng model |
| Edge Nam Minh | Tổng hợp được WAV mono 24 kHz từ văn bản tiếng Việt, câu mẫu dài 4,656 giây, kiểm tra thêm qua API của ứng dụng |
| Piper tiếng Việt | Đã tải và đối chiếu SHA-256 của VAIS medium. Tạo được WAV 24 kHz, câu mẫu trong lần đầu dài 3,831 giây. Đã tạo thêm giọng từ trình duyệt. Hai bộ thử VIVOS x_low và 25hours_single low báo thiếu âm vị nên đã loại khỏi danh sách chính |
| Chạy 20 tập ngắn | 20 video tổng hợp, mỗi tập 16 giây, có SRT đầu vào, mỗi tập một câu thuyết minh thử. Dịch vụ viết được mô phỏng. Đã dùng Piper và FFmpeg thật, ghép đủ 20 tập theo số, xuất 20 câu SRT liên tục, không chồng mốc |
| Windows | Đã xem nội dung gói phụ thuộc FFmpeg dự phòng cho Win64 và xác nhận có ffmpeg.exe, ffprobe.exe. Chưa chạy trên Windows thật |
| Bộ kiểm thử tự động | 34 bài trước đây và 7 bài bổ sung trong tests/test_studio4.py. Chạy bằng test_studio.bat hoặc python -m unittest discover -s tests -v |

Hai bản MP3 nghe sẵn được chuyển từ chính WAV thử giọng tiếng Việt. Tốc độ và độ dài có thể thay đổi giữa các lần tổng hợp.

## Chưa thể xác nhận

Chưa có khóa trả phí. Khi gọi không kèm khóa, danh mục OpenAI, ElevenLabs, Mistral, Groq và giọng Azure trả HTTP 401. Gemini trả HTTP 403. Chỉ xác nhận đã nhận phản hồi HTTP, chưa xác nhận tài khoản có quyền dùng hoặc còn hạn mức. Các bài tổng hợp trả phí dùng dữ liệu mô phỏng. Chưa kiểm tra Astra, Gemini, ElevenLabs, Azure hoặc OpenAI Realtime bằng tài khoản thật. Chưa kết nối máy chủ Ollama hoặc OmniVoice riêng của người dùng.

Chưa có bản thu để so sánh nhân bản giọng. Chưa đánh giá khả năng viết kịch bản trên một bộ phim dài thực tế hay độ khớp nghĩa của mọi khung hình. Chưa chạy đồng thời 20 phim dài và chưa thử thiết bị Android vật lý.

Mở Kết nối AI, chọn model và bấm Kiểm tra kết nối. Mở Giọng đọc, chọn dịch vụ, nhập thông tin rồi bấm Tạo mẫu mới. Hai kiểm tra tách biệt để nhận ra trường hợp model viết hoạt động nhưng model hình ảnh hoặc giọng đọc chưa dùng được.

## Tài liệu đối chiếu

- [OpenAI models](https://developers.openai.com/api/docs/models)
- [OpenAI Realtime](https://developers.openai.com/api/docs/guides/realtime-conversations)
- [OpenAI speech](https://developers.openai.com/api/docs/guides/text-to-speech)
- [Google Gemini speech](https://ai.google.dev/gemini-api/docs/speech-generation)
- [ElevenLabs models](https://elevenlabs.io/docs/overview/models)
- [Azure Speech](https://learn.microsoft.com/azure/ai-services/speech-service/rest-text-to-speech)
- [Piper VAIS](https://huggingface.co/rhasspy/piper-voices/tree/main/vi/vi_VN/vais1000/medium)

