# Auto Review Studio v7.20 CIT – Recovery & Test Merge

## 1. Cập nhật giữ dự án đang viết

- Nếu đang xử lý tập phim, dùng Dừng trong Studio và đóng ứng dụng trước khi cập nhật.
- Sao lưu thư mục chương trình. Giữ `.env`, `.venv`, `du_an`, thư mục tùy chỉnh `REVIEW_PROJECTS`, `_ai_cache` trong từng dự án, phim gốc và mọi WAV/SRT.
- Bản FULL: giải nén vào thư mục sạch, cài bằng setup_windows.bat; nếu muốn tiếp tục đúng dự án cũ, giữ đường dẫn dự án thông qua REVIEW_PROJECTS hoặc giữ cấu trúc thư mục dữ liệu cũ. Không di chuyển các phim/âm thanh đang được timeline tham chiếu.
- Bản PATCH: giải nén nội dung trực tiếp vào `D:\auto_movie_review` (nơi có studio_server.py), đồng ý thay các file được liệt kê. Không xóa dữ liệu. Patch dành cho 7.19 / 7.19 KiểmTra. Sau đó chạy test_studio.bat, run_ui.bat hoặc CHAY_STUDIO.bat.
- Trong trình duyệt Ctrl+F5, kiểm tra hiện Studio 7.20. Mở dự án Pháp sư tiễn táng tập 1, giữ preset và cài đặt nguồn, chọn Tiếp tục viết (resume). Không đổi preset, tốc độ đọc, SRT hoặc phạm vi nguồn nếu muốn tận dụng bộ nhớ đệm đang có.
- Trong Kết nối AI, chọn Auto · Mới nhất trước và Nạp danh sách. Không chọn model cụ thể nếu muốn Auto. Không cần gửi API key cho người khác.

## 2. Thay đổi thật trong mã

### Viết lời và phục hồi

- Khi sửa một câu đơn, prompt giữ lại lỗi thực tế của cảnh, số tiếng tối đa và yêu cầu bằng chứng; trước đây lệnh sửa riêng thay thế mất nội dung lỗi.
- Khi gửi yêu cầu viết JSON, bổ sung giới hạn max_words theo từng clip_index, kể cả khi max_words nhỏ hơn mức 10–22 tiếng thường gặp. Không ép đủ số tiếng. Quy tắc mở tên nhân vật chỉ dùng dữ kiện đã xuất hiện.
- Bổ sung chỉ dẫn vào thời điểm gửi API thay vì thay toàn bộ prompt dùng làm khóa cache. Các phản hồi cũ vẫn phải qua kiểm tra mã cảnh, bằng chứng và độ dài khi được đọc lại. Không đảm bảo mọi cache cũ sẽ trùng nếu cài đặt hoặc dữ kiện đã đổi.
- Log phân biệt kế hoạch tách nhóm đã lưu và phần lời tái sử dụng. Không xóa cache hoặc ghép lại các đoạn đã duyệt tùy tiện.

### Chọn AI model

- Auto tiếp tục xếp theo thứ tự model mới nhất đã biết / danh sách API, thử từng khóa theo model trước khi hạ đời. Hiển thị các ứng viên đầu tiên, lý do bỏ qua ứng viên (daily, zero, permanent, cooldown), không in API key.
- Model mới hơn có thể không nằm trong danh sách trả về của tài khoản, hoặc chưa được phép truy cập, hoặc hết quota. Log đang chạy 3.5 Flash Lite một mình không đủ căn cứ để kết luận vì sao. Xem dòng ứng viên và trạng thái bỏ qua mới.
- Chế độ thủ công vẫn ưu tiên model người dùng chọn. Không đổi danh sách model offline từ 7.19 trong lần sửa này. Không có API key thật để kiểm tra quyền model thực tế.

### Giọng đọc

- Nếu người dùng trực tiếp chọn Edge và Edge mất kết nối, không tự nhảy sang Piper; sử dụng đường phục hồi giọng đã có. Preset Reference tiếp tục giữ giọng đã chọn. Chế độ Legacy bắt đầu bằng TTS cloud vẫn giữ chuỗi dự phòng đã có.

## 3. Rà soát toàn bộ tests.zip

Tất cả các file Python kiểm thử do người dùng gửi được giữ nguyên tại `legacy_tests_original/` để đối chiếu. Bộ chạy chính `tests/` chứa phiên bản kiểm thử tương thích mới và 3 test bổ sung. Không sửa file test gốc trong thư mục đối chiếu. Tệp video mẫu đã có trong bản đầy đủ được giữ lại; bytecode cũ không được đóng gói.

| Test / vấn đề | Cách xử lý |
| --- | --- |
| test_clone61 / check_clone_math | Bộ cũ đòi clone_cpu, fit_clone_rows, clone_bench và các trường clone CPU của 6.1 không có trong mã nền. Không dựng hàm giả và không tự ép lại giọng để fit. test_clone61 báo skip nếu thiếu API; check_clone_math là tiện ích cũ, không thuộc unittest discovery. Các test clone đời hiện tại vẫn chạy. Muốn phục hồi tính năng cũ cần mã nguồn tương ứng để đối chiếu. |
| test_review_duration tốc độ 1.12 | Chính sách video nguồn hiện khóa speed_factor = 1.0; bài render dùng 1.0, thêm test xác minh cấu hình từ chối 1.12. Vẫn kiểm tra hình/tiếng 30 giây, intro/outro và audio nguồn ngắn. |
| test_review_duration prompt tên | Thay kỳ vọng một chuỗi văn bản cũ bằng quy tắc không tiết lộ danh tính trước khi phim xác nhận. Giữ kiểm tra lời cuối nguồn và thời lượng tự tính. Thêm chỉ dẫn thực tế lúc gửi JSON. |
| test_clip_rules ASS | Kiểm tra các cột style hiện tại: hộp nền, outline theo profile + 2, shadow 0, alignment và margin; giữ các kiểm tra phụ đề/title badge còn lại. |
| test_studio4 danh mục | So danh mục API với registry thực tế, kiểm tra CIT và VieNeu, giữ test cấu hình mọi provider. Không xóa hai lựa chọn giọng mới. |
| test_studio5 model đọc hình | Chọn chính sách manual khi mục đích test là dùng hai model khác nhau; giữ kiểm tra màu ảnh và yêu cầu độc lập. |
| test_studio5 public_config | Kiểm tra mặc định latest/auto và không rò khóa, thay kỳ vọng model cố định cũ. |
| test_studio5 Edge resume | Sửa mã thật, giữ nguyên test phục hồi. |
| test_recovery720 | Thêm test câu 17 tiếng/khôi phục cache; log bỏ qua model mới do daily; khóa tốc độ nguồn 1.0. |

SDK google-genai cần được cài thật để chạy 3 test tích hợp giả lập liên quan schema/vision. Nếu thiếu SDK, các test này báo skip thay vì dùng SDK giả. Trên Windows của bạn đã có thư viện này theo log cài đặt. Không đảm bảo kết quả Windows trước khi chạy lại.

## 4. Phạm vi

Mã nguồn xuất phát từ ZIP v7.19, hợp nhất bộ tests.zip. Không thay giao diện ngoài nhãn phiên bản; giữ preset 14 nhóm thể loại, bộ dựng và các lựa chọn giọng hiện tại. Kiểm thử Linux Python 3.13, FFmpeg và phản hồi API/TTS giả lập; chưa chạy API trực tuyến, GUI Windows, CapCut, hay review tập thật. Xem KIEM_THU_7_20.log trong FULL để biết kết quả thực tế.

### Kết quả thực tế

- 151 mục unittest: 147 đạt, 4 skip, 0 failure, 0 error (46,821 giây).
- Skip: 1 module clone CPU 6.1 thiếu triển khai và 3 phương thức cần SDK google-genai.
- Cú pháp Python và JavaScript đã kiểm tra.
