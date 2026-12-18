# Auto Review Studio 7.38 — CPU Parallel Engine

## Cập nhật trên Windows

1. Tắt Studio, sao lưu thư mục chương trình và dự án. Bản FULL là mã nguồn chương trình; không chứa môi trường Python, model nhiều GB, API key hay dự án của bạn.
2. Giải nén thư mục bên trong ZIP vào `D:\auto_movie_review` và ghi đè file chương trình. Giữ `.env`, `du_an`, `.venv`, `.venv_vse`, model và vendor đã tải. Không xóa dữ liệu nguồn.
3. Chạy `KIEM_TRA_CPU_738.bat`, `KIEM_TRA_OCR_737.bat` và `KIEM_TRA_OFFLINE_736.bat`. Nếu thiếu phụ thuộc/model, dùng bộ cài tương ứng ở bản trước, sau đó thử lại. Có thể chạy `test_studio.bat` để kiểm thử hồi quy.
4. Chạy `run_ui.bat`, nhấn Ctrl+F5 và kiểm tra phiên bản 7.38. Log có thông tin CPU và số slot nặng. Không cần GPU cho luồng Studio mặc định. Các dịch vụ chạy riêng như VibeVoice/Voicebox cần được cấu hình CPU tương thích tại dịch vụ đó.

## Thiết lập khuyến nghị

- Preset Mẫu review anime TikTok, thời lượng Auto, không ép 3:29, giữ FPS/độ phân giải/chất lượng đã chọn.
- Đọc hình Auto nhanh khi có SRT tốt; Đọc kỹ khi cần chứng cứ hình chi tiết. Không tự bỏ qua đoạn chưa xác minh và coi như đúng.
- Gemini tối đa 3.6, Free Tier nếu khóa thuộc dự án miễn phí, giữ model vừa gọi thành công. API chỉ dùng viết/biên tập kịch bản.
- Giọng đọc offline VieNeu-TTS Turbo hoặc giọng cục bộ đã kiểm tra. Không tăng tốc giọng tùy tiện. ASR kiểm tra giọng nếu có model cục bộ phù hợp.
- Ưu tiên SRT đúng tập. OCR VSE/PaddleOCR, Whisper CPU. Chọn Cả hai khi thực sự cần cả lời thoại lẫn chữ màn hình.
- Số tập chạy đồng thời được giới hạn theo RAM/CPU, tối đa 3 tác vụ nặng. Máy ít RAM hoặc ít nhân có thể chạy tuần tự; không coi đó là lỗi.
- Tắt Chặn xuất khi còn cảnh cần duyệt nếu muốn xuất tự động. Nội dung thiếu xác minh có thể xuất nháp, không được gắn nhãn đã xác minh.

## Luồng CPU mới

- Giới hạn luồng inference, BLAS, FFmpeg và các worker; kiểm tra RAM còn trống. Qwen/Ollama được yêu cầu num_gpu=0. Studio dùng libx264, giữ chất lượng và FPS đã chọn, không thử GPU encoder.
- Tách cảnh và thu thập thoại chạy đồng thời khi tài nguyên đáp ứng; OCR và ASR độc lập, có thể chạy song song. Giữ cache/manifest riêng; không ghi đè SRT đã hợp lệ bằng bản thiếu. TTS, render và ASR được giới hạn theo engine. Không bật hàng chục model cùng lúc.
- TTS vẫn giữ luồng đọc theo đoạn, không bỏ QA. Timeline căn theo WAV; render các đoạn bằng pool giới hạn. Sau ghép kiểm tra giải mã hình/tiếng toàn bộ thành phẩm, giữ các kiểm tra thời lượng, khung hình và SRT cũ.
- `performance737.json` giữ tên cũ để tương thích; thêm thông tin `cpu738` và `parallel.intervals`. Các khoảng thời gian chồng nhau không cộng thành wall-clock. Xem `vision_report737.json` để biết vùng chưa có đủ bằng chứng.

## Sửa nguồn lỗi (ví dụ Kyoufu Collector tập 10)

Bộ kiểm tra dùng ffprobe và giải mã mẫu ở nhiều mốc, từng rãnh độc lập. Cache kết quả theo dấu vân tay file. Lỗi NAL/H264/AAC đã xác nhận không tự thử lặp nhiều lần. Mẫu kiểm tra nhanh không chứng minh cả video nguyên vẹn; phát hiện lỗi khi quét đầy đủ vẫn dừng an toàn. `source_health738.json` ghi các lỗi đã phát hiện. `subtitle_report732.json` giữ báo cáo phụ đề; kết quả thiếu được tách tên `source_partial.srt`.

- Chọn tập lỗi, bấm Thay phim nguồn, chọn video đầy đủ đã kiểm tra. Giữ ID và thiết lập dự án; phim và thành phẩm cũ được lưu riêng trong `_archive738_*`. Timeline/phụ đề cũ không tự gán sang bản cắt mới.
- Kéo file vào `KIEM_TRA_CPU_738.bat` để kiểm tra giải mã đầy đủ. Dùng CMD tại thư mục tool: ` .venv\Scripts\python.exe check_cpu738.py "D:\duong_dan\phim.mp4" --remux ` để thử tạo MKV mới bằng stream-copy khi container có thể cứu. Không ghi đè phim gốc; chỉ chấp nhận bản remux qua kiểm tra codec, thời lượng và giải mã, vẫn cần nghe/xem lại. Không tự khôi phục nội dung dữ liệu thực sự đã mất.
- Nếu cả hình và tiếng đều hỏng, thay file nguồn hợp lệ. Không có OCR/Whisper nào bảo đảm tạo SRT đầy đủ từ dữ liệu đã mất.

## Kiểm thử và giới hạn

438 trường hợp riêng biệt: 121 mới (18 dùng media thật tạo để thử, còn lại điều phối/cache/fixture và giả lập); 317 hồi quy. 434 đạt, 4 skip (3 SDK Google, 1 clone cũ). Các nhóm chạy riêng; nhóm 89 và 121 chạy lại sau chỉnh sửa cuối, các nhóm còn lại đạt trước chỉnh sửa cuối. Xem KIEM_THU_7_38.log. FFmpeg smoke thật trên môi trường 4 luồng CPU, khoảng 4.6 GiB RAM khả dụng. Benchmark quét 23 phút nguồn lặp: 17.405s cấu hình trước, 15.721s cấu hình giới hạn mới, 121 mốc giống nhau. Lượt đo đầu có timeout; không suy ra tốc độ toàn pipeline từ phép đo này.

Chưa chạy suy luận Qwen/Whisper/PaddleOCR/VieNeu thật đầy đủ trên máy Windows của bạn. Mục tiêu 8-10 phút/phim 23 phút chưa được xác minh. Không hứa 100% chính xác ngôn ngữ/cốt truyện hay không lỗi mọi tệp. Giữ các bộ OCR đã tích hợp, chưa thêm RapidOCR riêng, chưa triển khai neural batch inference mới hay render cuốn chiếu từng đoạn trước khi timeline/audit hoàn tất. Remux là tiện ích chủ động, không tự thay phim nguồn. EXE/APK chưa biên dịch. Không dùng GPU trong pipeline Studio tích hợp; Classic và dịch vụ ngoài có cấu hình riêng.
