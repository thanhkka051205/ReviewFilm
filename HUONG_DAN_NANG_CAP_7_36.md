# Review Studio 7.36 — Offline Pipeline

## Cập nhật từ 7.35

1. Tắt Studio. Sao lưu D:\auto_movie_review. Giải nén PATCH vào thư mục có run_ui.bat và chọn ghi đè. Giữ .env, du_an, các môi trường .venv, vendor, model và cache. FULL dành cho cài mới (chạy setup_windows.bat trước).
2. Nếu VSE Offline đã cài đúng ở 7.35, giữ nguyên. Nếu chưa, chạy setup_subtitles_offline.bat (Python 3.12 x64 + Git), hoặc dùng nút Cài đặt trong Phụ thuộc.
3. Chạy CAI_OFFLINE_736.bat để cài Ollama và tải Qwen2.5-VL 3B (khoảng 3.2 GB). Nếu winget không hoạt động, cài Ollama chính thức từ https://ollama.com/download/windows, mở Ollama rồi chạy lại. Không cần tài khoản cloud. Chọn 7B bằng CAI_OFFLINE_736.bat 7b nếu đủ RAM/VRAM; 7B khoảng 6 GB trọng số, cần thêm bộ nhớ khi suy luận.
4. Chạy TAI_MODEL_OFFLINE_736.bat để tải/kiểm tra Whisper large-v3-turbo và VieNeu Turbo (có thể tải model giọng lần đầu). Máy CPU yếu có thể chạy TAI_MODEL_OFFLINE_736.bat medium rồi chọn Medium trong giao diện. Nếu đã có các model này, chúng được tái sử dụng; chỉ tải thiếu. Nếu chọn TTS khác, phải chuẩn bị model của bộ giọng đó riêng.
5. Chạy KIEM_TRA_OFFLINE_736.bat. Nếu chọn 7B, chạy KIEM_TRA_OFFLINE_736.bat 7b. Nếu dùng Whisper Medium: KIEM_TRA_OFFLINE_736.bat 3b medium. Kiểm tra thật màu ảnh và giọng VieNeu, kiểm tra cache Whisper và sự hiện diện của bộ OCR, không gọi Gemini. Đây không phải kiểm tra OCR/ASR trên toàn phim. Nếu báo FAIL, sửa đúng thành phần trước khi chạy nhiều tập. Lệnh kiểm tra không tải model có chủ đích; lần tải chủ động dùng hai BAT trên.
6. Mở run_ui.bat, Ctrl+F5. Kiểm tra log Studio 7.36. Kết nối AI: Gemini Free Tier (chỉ nếu khóa đúng nhóm miễn phí), Auto, Qwen2.5-VL 3B. Chọn đọc hình, VieNeu Turbo, phụ đề Auto Offline hoặc Cả hai. Lưu tất cả thay đổi. Chạy một tập ngắn trước, sau đó 1–2 tập đồng thời. Mạch truyện cả mùa vẫn theo thứ tự sự kiện, không ép 3:29.

## Các bộ máy và nguồn GitHub chính thức

| Công đoạn | Bộ máy | Nguồn |
|---|---|---|
| Dò phụ đề cứng, OCR tiếng Việt/Trung/Nhật | VSE/VideoSubFinder/PaddleOCR, Tesseract dự phòng | https://github.com/YaoFANGUK/video-subtitle-extractor ; https://github.com/PaddlePaddle/PaddleOCR ; https://github.com/tesseract-ocr/tesseract |
| Chép thoại, nhận dạng lại WAV | faster-whisper | https://github.com/SYSTRAN/faster-whisper |
| Mô tả hình lấy mẫu, dịch SRT phụ | Ollama + Qwen2.5-VL | https://github.com/ollama/ollama ; https://github.com/QwenLM/Qwen2.5-VL ; https://ollama.com/library/qwen2.5vl |
| TTS tiếng Việt | VieNeu-TTS, giữ Piper và clone cục bộ cũ | https://github.com/pnnbao97/VieNeu-TTS |
| Cắt, ghép, chuẩn hóa và QA video | FFmpeg | https://github.com/FFmpeg/FFmpeg |

Các bộ máy nêu trên được dùng qua phần tích hợp sẵn hoặc API cục bộ; không đóng gói nguyên mọi repo GitHub hay model weights. Phần mềm/model miễn phí để tải và chạy cục bộ theo giấy phép tương ứng; điện, phần cứng và băng thông vẫn có chi phí. Kiểm tra giấy phép từng model/giọng khi phân phối thương mại. Windows/Python/driver tương thích cần cài riêng. File ZIP không chứa Ollama, trọng số, EXE hay APK đã build.

## Ranh giới offline

- Studio 7.36 mặc định và cưỡng chế pipeline local-only cho các công đoạn ngoài viết kịch bản tại API chạy dự án. Chọn Gemini vẫn cần Internet cho gọi API chữ: lập tuyến truyện, viết, sửa và biên tập lời, kiểm tra kết nối/danh sách model. Không gọi Gemini OCR/Vision, dò đầu-cuối, ghép câu với cảnh hoặc dịch SRT phụ. Bộ lọc Gemini tối đa 3.6, phí và ưu tiên model đang chạy tốt giữ nguyên.
- Đọc hình: Qwen2.5-VL qua http://127.0.0.1:11434. Chỉ tag cục bộ được phép, kiểm tra digest/size, không dùng proxy/redirect hoặc fallback cloud. Một ảnh thật có mốc mỗi cửa sổ; không phải phân tích mọi khung. Cache theo ảnh và digest model. Nếu thiếu model mà đã có thoại/SRT, chỉ dùng dẫn chứng thoại và cảnh báo thiếu hình; nếu không có cả hai nguồn, dừng rõ lý do. Không tự bịa thông tin. Qwen 3B có thể sai hoặc bỏ sót chi tiết. Tên riêng vẫn nên cung cấp đúng.
- Dịch phụ đề phụ bằng model local. Nếu thiếu model, giữ SRT ngôn ngữ chính; không dịch bằng Gemini. Tiêu đề/metadata dùng mẫu cục bộ; không tra cứu web/YouTube hay gọi AI metadata. Tự căn hình bằng mốc và dẫn chứng đã lưu, không gửi lại ảnh để ghép.
- Danh sách giọng Studio chỉ còn local (VieNeu/Piper/OmniVoice/Voicebox/VibeVoice cục bộ/bản thu). VibeVoice vẫn cần backend phù hợp đã chạy loopback; Voicebox cần engine/profile cục bộ. Không có Edge, Gemini TTS, OpenAI TTS hoặc ElevenLabs trong luồng tạo mới. Cấu hình online cũ chuyển sang VieNeu Turbo nếu tạo lại giọng; cần tải model trước. WAV/dự án cũ không bị xóa; dùng Xuất theo bản thu với timeline hợp lệ nếu muốn giữ giọng cũ. Lượt Auto resume có chữ ký giọng thay đổi có thể phải tạo lại WAV.
- Cài đặt/tải model ban đầu cần Internet. Launcher bật HF_HUB_OFFLINE/TRANSFORMERS_OFFLINE; không có cơ chế firewall toàn hệ điều hành. Nếu Ollama đã chạy trước với cấu hình cloud, kiểm tra thiết lập Ollama; Studio chỉ yêu cầu model tag cục bộ. Không tự động tải model khi đang xử lý. Các API Classic đời cũ còn giữ tương thích và không chịu chính sách UI Studio 7.36; dùng run_ui.bat, không dùng Classic.
- Local Vision khóa một lượt suy luận để giảm tràn RAM/VRAM; ASR và OCR cũng có giới hạn. Cài 3B ưu tiên bộ nhớ và tốc độ, nhưng CPU có thể chậm hơn cloud. Không có số đo thời gian toàn tập bằng model thật. Lệnh hủy đang chờ phản hồi HTTP cục bộ có thể phải đợi timeout.
- Lỗi AAC tập 10 (Number of bands...) là dữ liệu/giải mã nguồn. OCR VSE thử decoder khác và phương án lấy mẫu của 7.35. Nếu không giải mã được video, phải thay nguồn tốt; không thể phục hồi lời nói đã mất. Cảnh báo thiếu căn cứ không đồng nghĩa đã kiểm duyệt; bản nháp cần kiểm tra nội dung trước đăng.

## Kiểm thử

11 test mới + 69 test hồi quy liên quan đã chạy đạt (80/80, không skip). FFmpeg render MP4/SRT thật và OCR Tesseract tiếng Việt trên clip kiểm thử thật; phản hồi AI/TTS/Ollama dùng dữ liệu giả lập cho các bài tương ứng. Kiểm tra Python, JS syntax và API /api/init với host loopback. Chưa chạy toàn bộ suite, chưa chạy Qwen/Whisper/VieNeu thật trên Windows, chưa đo phim cả mùa, chưa thử file AAC hỏng của người dùng, chưa biên dịch EXE/APK. Không cam kết 100% không lỗi. Xem KIEM_THU_7_36.log.
