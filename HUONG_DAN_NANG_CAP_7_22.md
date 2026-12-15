# Review Studio 7.22 CIT — Tự động dựng, không ép duyệt từng cảnh

## Cập nhật ngay từ 7.21

1. Tắt Studio và cửa sổ CMD; sao lưu thư mục đang dùng.
2. Giải nén PATCH trực tiếp vào `D:\auto_movie_review`, ghi đè file chương trình. Không xóa `.env`, `.venv`, `du_an`, `timeline_audio`, phim nguồn hay cache. Nếu dùng FULL, giải nén thư mục trong ZIP vào vị trí phù hợp.
3. Chạy `CHAY_STUDIO.bat`, nhấn Ctrl+F5 trong trình duyệt, xác nhận 7.22.
4. Mở lại Pháp sư tiễn táng tập 1. Trong preset Kể nối cảnh, bỏ chọn “Chặn xuất khi còn cảnh cần duyệt”. Cấu hình strict bị ép bật từ bản trước sẽ tự chuyển sang Auto nếu chưa chọn thủ công ở 7.22.
5. Bấm Tiếp tục ở dự án bị dừng. Không bấm Viết lại kịch bản. Tool giữ lời, nguồn và WAV hợp lệ đã lưu, không gọi lại TTS nếu dấu vân tay cấu hình và các bản thu vẫn khớp. Nếu đã có timeline nhưng không có lượt phục hồi, chọn Xuất theo bản thu để giữ nguyên mốc và âm thanh. Nếu mốc chưa hợp lệ, chọn Xuất MP4/SRT để cho phép tự căn hình trong cảnh đã gán.

## Thay đổi

- Auto không chặn chỉ vì còn câu hoặc cảnh chưa được xác minh. MP4/SRT có hậu tố `_nhap` khi còn mục cần kiểm tra. Không giả lập bằng chứng hoặc tự đánh dấu đã duyệt. Có thể bật chế độ thủ công khi cần.
- Tự kiểm tra từng điểm cắt, chỉ sửa trong cảnh nguồn đã gán; không lấy cảnh khác để lấp. Nếu cần, chế độ Auto có thể tăng nhịp WAV tổng hợp tối đa 20%, giữ nguyên lời và WAV gốc. Bản thu nhập ngoài và mốc xuất theo bản thu không tự đổi tốc độ. Khi thiếu hình thật sự, chồng mốc không thể sửa, WAV lỗi hoặc không đủ thời lượng trong giới hạn, tool báo câu cụ thể để xử lý.
- Không thay đổi chính sách ưu tiên model mới nhất, prompt thể loại hoặc thiết lập giọng của các bản trước.

## Lỗi clone CPU / Transformers trong log

Bộ cài 6.1 cũ nâng Transformers từ 4.57.6 lên 5.6.2 trong `.venv` dùng chung. VibeVoice 1.0.0 yêu cầu >=4.51.3 và <5; log còn có lỗi import liên quan tới kernels LayerRepository. Không chạy lại script cài cũ. Không cần cài lại clone để xuất một timeline với WAV đã lưu và cấu hình còn khớp.

- Nếu cần sửa VibeVoice 1.0.0 sau lần nâng cấp lỗi: sao lưu `.venv`, chạy `KHOI_PHUC_VIBEVOICE.bat`, chỉ xác nhận Y khi muốn gỡ gói OmniVoice khỏi `.venv` và đưa Transformers về 4.57.6. Script lưu danh sách gói trước khi sửa, chạy pip check và import. Không xóa dự án, mẫu giọng hoặc trọng số model.
- Nếu cần OmniVoice: chạy `setup_clone_cpu.bat` (CPU) hoặc `setup_clone.bat` (tự nhận GPU NVIDIA nếu có). Script tạo `.venv_omnivoice`, ưu tiên Python 3.12 x64, cài bộ phụ thuộc riêng, kiểm tra import và pip check. Khi báo OK, tắt Studio cũ, chạy `CHAY_STUDIO_CLONE.bat`. Không cài OmniVoice chung trong `.venv` bằng giao diện. Có thể cần tải trọng số model khi tạo giọng lần đầu.
- Bộ cài mới không sửa hoặc nâng thư viện trong `.venv` chính. Tổ hợp phiên bản riêng chưa chạy cài/generate thật trên Windows của bạn; chỉ coi cài thành công khi các kiểm tra của script qua và thử được giọng.

## Kiểm thử và giới hạn

- Sau sửa luồng Auto và tách môi trường clone: 170 test, 166 đạt, 4 skip (3 thiếu SDK google-genai; 1 module clone CPU 6.1 cũ). Không failure/error trong lượt hoàn tất. Sau bổ sung kiểm tra tái dùng WAV không cần import engine giọng và ghi chế độ CPU, chạy lại 7 test Auto và 4 test clone: 11/11 đạt. Lượt hồi quy cuối cùng bổ sung bị timeout ở môi trường thử, không được tính là lượt đạt hoàn chỉnh.
- Chromium thử giao diện thật với API giả lập: chuyển cấu hình cũ sang Auto, tiếp tục không ép mở hộp duyệt, xuất nháp, vẫn mở được hộp duyệt thủ công; không có lỗi JS trong bài thử.
- Render thật 54 cảnh thử còn chờ duyệt: 972 frame ở 30 fps, MP4 hình/tiếng 32,4 giây, 54 mốc SRT, kịch bản và 54 WAV giữ nguyên hash, không tự đánh dấu duyệt. Nguồn testsrc2 và WAV tín hiệu tổng hợp, không phải tập phim của người dùng.
- Không kiểm thử bằng API trả phí, tập phim thật, OmniVoice/VibeVoice thực tế hoặc cài đặt Windows của người dùng. Không bảo đảm từng lời review đúng nội dung phim; bản nháp còn cảnh báo cần kiểm tra trước khi đăng.
