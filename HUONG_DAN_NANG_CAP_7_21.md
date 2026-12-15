# Review Studio 7.21 — Hotfix hộp duyệt lời 55%

## Cài patch (khuyên dùng cho dự án đang dừng ở 55%)

1. Đóng Studio và cửa sổ lệnh đang chạy server. Sao lưu thư mục tool và dự án.
2. Giải nén PATCH trực tiếp vào `D:\auto_movie_review` (thư mục chứa `studio_server.py`, `web/`, `tests/`). Chấp nhận thay file chương trình. Không xóa hoặc chép đè `.env`, `.venv`, `du_an`, thư mục nguồn, `_ai_cache` hay WAV/SRT. Không cần cài lại thư viện.
3. Chạy `test_studio.bat` (nếu muốn kiểm tra), `CHAY_STUDIO.bat` hoặc `run_ui.bat`. Ctrl+F5 trong Chrome. Kiểm tra nhãn Studio 7.21.
4. Mở đúng dự án đang dừng. Bấm **Tiếp tục với lời đã lưu** hoặc **Kiểm tra thủ công (4)**. Duyệt từng câu sau khi đọc dữ liệu hình/thoại; có thể yêu cầu AI viết lại một câu. Nếu AI lỗi, giữ nguyên câu đã lưu và hiển thị lý do ngay trong hộp thoại.
5. Khi không còn câu chờ duyệt, tool tiếp tục lượt Auto/Voice đã dừng nếu còn thông tin phục hồi hợp lệ. Nếu chỉ chạy Viết kịch bản và không có lượt Auto/Voice, tool giữ bản đã duyệt và yêu cầu bấm Tạo giọng & timeline. Không chọn Chạy tự động mới nếu muốn giữ lời.

## Lỗi được sửa

- Script JS được tải ở cuối HTML, sau khi mọi dialog và nút đã tồn tại. Các handler được gắn trước khi khởi động app. Cập nhật tham số phiên bản tài nguyên web để tránh cache cũ.
- Hai hộp duyệt (manual và hoàn thành) dùng cùng hàm xử lý. Gửi JSON trực tiếp theo hợp đồng `request(url, body)`, tải dự án bằng `openProject()`, dùng mã câu thực thay cho số thứ tự danh sách. Nút khóa trong khi chờ và hiển thị lỗi tại chỗ. Duyệt hàng loạt hỏi xác nhận và lưu nội dung ô hiện tại. Không giả lập câu chờ duyệt từ kết quả job cũ.
- AI viết lại từng câu: gửi khóa hiện hành từ UI (không lưu API key), dữ liệu cảnh, giới hạn độ dài, tên, câu trước/sau, lý do cũ; yêu cầu replacement khác lời gốc. Không ghi đè nếu không có câu hợp lệ; vẫn chờ người dùng duyệt sau khi sửa. Không đánh dấu kết quả duyệt tay là kết luận AI. Khi sửa lời, timeline cũ không còn hợp lệ và phải tạo lại; file phim nguồn và WAV không bị xóa.
- Giữ recovery đúng group cho Auto; không viết lại kịch bản khi tiếp tục lượt đã duyệt. Không tiếp tục kịch bản cũ nếu nguồn/SRT đã đổi. Preset strict không cho tạo giọng trước khi duyệt lời.
- Hiển thị căn cứ hình/thoại nếu đã lưu. Không tự sửa tên Phi Ven thành tên khác khi chưa đủ dữ kiện nhận diện. Người dùng có thể sửa tên dựa vào phụ đề/thoại của phim.
- Giữ chính sách Auto mới nhất trước, preset, tốc độ và các dịch vụ giọng đọc từ v7.20. Không thay đổi thư viện hay cài đặt model.

## Kiểm thử

8 test hồi quy mới, gồm API duyệt từng câu/hàng loạt, mã câu không liên tục, lỗi không làm mất lời cũ, viết lại thực sự gọi AI giả lập, tiếp tục không gọi viết kịch bản, ngăn vượt cổng duyệt, thứ tự tải HTML/JS. Kiểm tra trình duyệt Chromium bằng HTML/CSS/JS thật và API FastAPI test client, có giả lập AI và yêu cầu resume. Do môi trường chặn điều hướng localhost, kiểm thử browser dùng HTML nạp trực tiếp và cầu nối fetch sang TestClient; không tuyên bố đã chạy web server trong Chrome Windows. Tập phim thật, API key thật, khả năng đáp ứng hạn mức, chất lượng nhận diện nhân vật và CapCut chưa được kiểm tra.

Kết quả lần chạy cuối (Linux Python 3.13): 159 mục, 155 đạt, 4 skip, 0 failure/error, 55,408 giây. Skip gồm 1 module clone CPU 6.1 và 3 test yêu cầu SDK google-genai chưa cài ở môi trường kiểm thử. Trên Windows 7.20 của bạn, SDK đã có và chỉ còn skip clone CPU 6.1. Test Chromium thao tác trực tiếp hai hộp duyệt đạt, không phát sinh JS page error. Python compile và Node syntax đạt. `KIEM_THU_7_21.log`, `KIEM_THU_BROWSER_7_21.log` chứa kết quả. Công cụ browser tùy chọn: `python tools/check_review_dialog_browser.py` nếu có playwright và Chromium (có thể đặt `CHROMIUM_PATH`). Không cần cài browser test để sử dụng app.
