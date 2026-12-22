# Auto Review Studio v7.19 CIT — Newest Model First

## Cài đặt an toàn trên Windows

1. Tắt Studio đang chạy. Sao lưu thư mục cũ `D:\auto_movie_review`.
2. Giải nén ZIP vào **thư mục mới** (ví dụ `D:\auto_movie_review_719`). Không chép đè toàn bộ thư mục cũ.
3. Sao chép `.env` của bạn (chứa khóa API riêng) vào thư mục mới. Không chia sẻ file này. Sao lưu rồi sao chép `du_an` hoặc giữ nguyên đường dẫn `REVIEW_PROJECTS` trong `.env`. Kiểm tra các thư mục media/giọng mẫu mà dự án đang tham chiếu nếu lưu bên ngoài. Không chép các file Python, `web`, `tests` hay `.venv` từ bản cũ.
4. Chạy `setup_windows.bat` để tạo môi trường cho thư mục mới; nếu đang dùng chức năng clone/giọng tùy chọn thì cài bổ sung theo hướng dẫn hiện có. Sau đó chạy `test_studio.bat`. Bộ test sạch v7.19 có 51 test trong 4 module. Mọi file test bổ sung, nếu có, vẫn được chạy và được cảnh báo; không xóa hoặc giấu test của bạn.
5. Chạy `CHAY_STUDIO.bat`, nhấn Ctrl+F5. Trong Kết nối AI chọn Gemini hoặc OpenAI và **Auto · Mới nhất trước**. Nhấn Nạp danh sách và Kiểm tra kết nối bằng API key của bạn.

## Cách chọn model

- Mặc định Auto cho Gemini/OpenAI, kể cả dự án cũ chưa có `model_policy`. Auto thay giá trị model viết, model đọc ảnh và model dự phòng đã lưu; không sửa lời hoặc file xuất đã hoàn thành. Có thể chọn Thủ công để ưu tiên model do bạn nhập. Chế độ tiết kiệm chủ động vẫn chọn model nhẹ.
- Auto nạp danh sách trực tiếp từ API cho từng khóa, dùng cache 5 phút; nút Nạp danh sách buộc làm mới. Danh sách dự phòng chỉ dùng khi không thể nạp. Tên model tương lai có thế hệ số cao hơn được xếp trước; với cùng thế hệ, ưu tiên ngày phát hành đã biết, hoặc thứ tự dự phòng khi thiếu ngày. Không thể xác định chính xác ngày phát hành của mọi ID chưa có metadata.
- Gemini dự phòng theo thứ tự: `gemini-4-neon`, `gemini-4-hydrogen`, `gemini-4-carbon`, `gemini-4-argon`, `gemini-3.8-flash`, `gemini-3.7-flash`, `gemini-3.6-flash`, `gemini-3.5-flash-lite`, `gemini-3.5-flash`, `gemini-3.1-flash-lite`, `gemini-3.1-pro-preview`. Danh sách thực tế phụ thuộc vào tài khoản, khu vực và hạn mức; model 2.5 chỉ xuất hiện khi API còn liệt kê hoặc được chọn thủ công. Model TTS, image generation, embedding, live, cyber không được dùng tự động cho viết/đọc hình.
- OpenAI Auto ưu tiên họ GPT mới nhất (`gpt-6.3-astra`, `gpt-6.2-sol`, `gpt-6.2-astra`, các GPT-6.1/6 và GPT-5.x thấp hơn). Model cũ hơn nếu API còn liệt kê cũng được xét. Sắp xếp theo phiên bản số, không coi đây là danh sách ngày phát hành tuyệt đối.
- Thử model mới nhất trên các khóa cung cấp model đó trước khi xuống model cũ. Quota ngày/zero, model không tồn tại hoặc quyền riêng của model không phù hợp sẽ chuyển ứng viên. Quota tạm thời có cooldown; hết thời gian sẽ xét model mới lại. Lỗi 401/403 xác thực toàn khóa được xử lý riêng. Lỗi mạng/JSON có thể tạm dừng để giữ tiến độ, không tự đổi model vô hạn.
- Dịch vụ chính vẫn ưu tiên trước dịch vụ dự phòng. Không tự gửi phim sang dịch vụ khác nếu không có khóa dự phòng được cấu hình theo cơ chế hiện có. Các provider tương thích (OpenRouter, Groq, Mistral, Ollama, custom) giữ cơ chế chọn model thủ công. TTS giữ nguyên model/giọng đã chọn, không tự cập nhật giọng đọc theo model viết.
- **Chi phí:** model mới nhất có thể cần gói trả phí và tốn nhiều hơn. Chọn thủ công hoặc preset tiết kiệm nếu muốn giới hạn chi phí.

## Về log 141 test trên máy của bạn

Log đính kèm có 135 test đạt, 4 failure và 2 error. Tất cả sáu test lỗi thuộc các module không nằm trong ZIP v7.18 được dùng làm nền (`test_clone61`, `test_clip_rules`, `test_review_duration`, `test_studio4`, `test_studio5`). Đây là dấu hiệu thư mục chạy còn test từ phiên bản khác hoặc có test bổ sung. Không thể kết luận tất cả là lỗi ứng dụng đang dùng. Cụ thể: thiếu symbol `fit_clone_rows`; test mong `speed_factor=1.12` trong khi cấu hình hiện giới hạn 1.0; khác style ASS; prompt không còn câu văn chính xác test yêu cầu; danh mục 14 thay vì 12 dịch vụ giọng; fallback sang Piper thay vì trạng thái recoverable. Không hạ ràng buộc tốc độ hoặc xóa chức năng chỉ để test cũ đạt. Nếu vẫn gặp lỗi trong thư mục sạch, gửi cả mã module test liên quan và traceback để tái hiện.

## Kiểm thử gói mới

- 44 test của v7.18 (hai test được cập nhật để phản ánh chính sách fallback mới, không yêu cầu model đã nghỉ hoạt động phải có trong danh sách offline).
- 7 test bổ sung: thứ tự ngày/phiên bản, danh sách phân trang, loại model chuyên dụng, dự án cũ chuyển Auto, luân phiên key theo model, OpenAI 403 theo model, fallback giữa provider.
- 51/51 test đạt trong môi trường Linux với API giả lập. Kiểm tra cú pháp Python và JavaScript. Chưa gọi API của bạn, chưa chạy trên Windows Python 3.14, chưa kiểm tra trực quan UI mới trên trình duyệt. Không đảm bảo model nào cũng được cấp quota hoặc không còn lỗi ở các test ngoài gói.

## Nguồn danh sách model (đối chiếu ngày 15/12/2026)

- https://firebase.google.com/docs/ai-logic/models?api=dev
- https://docs.cloud.google.com/gemini/platform/models/model-versions?hl=en
- https://ai.google.dev/api/models
- https://developers.openai.com/api/docs/models
