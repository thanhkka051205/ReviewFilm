# Auto Review Studio 7.66

**Đang dùng 7.65 và bị kẹt ở 423 câu?** Dùng bản vá để giữ nguyên lô hiện tại. Không phải nhập lại phim hay xóa phụ đề. Nếu chưa cài Studio, dùng bản Full.

## Cập nhật từ 7.65

1. Đóng cửa sổ chạy Studio. Giải nén bản vá vào đúng thư mục có CHAY_STUDIO.bat và batch741.py. Cho phép thay thế các tệp mã trùng tên. Không thay thư mục du_an, môi trường .venv hay .env. Nếu đã tự sửa mã, lưu riêng phần chỉnh sửa trước.
2. Chạy **CAI_OLLAMA_766.bat**. Nếu máy đã chạy Ollama có Qwen2.5-VL 3B hoặc 7B, công cụ dùng lại mô hình. Nếu thiếu, tệp cài sẽ thử dùng winget để cài Ollama và tải Qwen2.5-VL 3B. Lần cài đầu cần mạng và vài GB trống. Nếu Windows không có winget, cài Ollama trước rồi chạy lại tệp này.
3. Mở **CHAY_STUDIO.bat**, nhấn Ctrl + F5 nếu trình duyệt còn giao diện cũ. Kiểm tra đầu trang hiện 7.66. Mở lô đã lưu.
4. Vào **Thiết lập → Hồ sơ phim → Kiểm tra Ollama**. Bấm **Điền bằng Ollama** nếu muốn bổ sung hồ sơ. Dữ liệu cũ được giữ lại. Bấm **Lưu thiết lập** nếu có thay đổi.
5. Chọn **Tự sửa và xuất cả lô** để tiếp tục. **Thử lại bước lỗi** chỉ chạy đến bước bị lỗi. Nếu muốn giữ phụ đề cũ, đừng chọn lấy lại nguồn hoặc đặt lại cả lô.

## Cài mới

Dùng Windows x64 và Python 3.12 x64. Giải nén bản Full vào thư mục mới rồi chạy **BAT_DAU_766.bat**. Lần đầu cần mạng để cài thư viện, FFmpeg khi thiếu, giọng và mô hình nhận dạng, Ollama và Qwen2.5-VL. Những lần sau mở **CHAY_STUDIO.bat**. Lô đã lưu trong thư mục cũ sẽ không tự chuyển sang thư mục mới.

## Dữ liệu đi đâu?

| Trong chế độ Review phim | Cách xử lý |
| --- | --- |
| Hồ sơ phim | Kiểm tra hồ sơ có sẵn rồi dùng Ollama trên máy theo tên, năm, tên tệp và tối đa 12 trích đoạn phụ đề nếu có. Không gọi dịch vụ tìm kiếm. Gợi ý có thể sai, đặc biệt với phim mới hay trùng tên. Ô chưa chắc có thể để trống. |
| 1. Lấy và soát phụ đề | Đọc SRT, OCR hoặc nhận dạng thoại. So khớp các nguồn độc lập khi có. Ollama kiểm tra câu còn thiếu bằng chứng theo nhóm, xác minh lại đề xuất sửa và lưu phần đã đạt. Bản dịch mặc định chạy tại máy. |
| 2–3. Đầu đuôi và cảnh | Phân tích tại máy. Với Anime YouTube, Qwen2.5-VL nhận ảnh lấy mẫu kèm ngữ cảnh từng cảnh. |
| 4. Kịch bản | Chọn Gemini để viết, soát và sửa lời kể hoặc chọn Ollama. Gemini có thể nhận tên, ngữ cảnh, trích đoạn lời liên quan, mô tả cảnh và kịch bản. Không gửi tệp phim, ảnh mẫu hoặc tệp SRT nguyên vẹn cho Gemini bằng luồng này. |
| 5–8. Giọng, timeline và xuất | Dùng bộ giọng, kiểm tra lời, đồng bộ và dựng tại máy. Với Anime YouTube, Ollama đối chiếu ảnh mẫu trước và sau dựng. Vẫn khóa xuất khi thiếu kết quả kiểm tra bắt buộc. |

Để dùng Gemini cho lời kể, mở **Phụ đề & AI → Kịch bản · mô hình và khóa API**. Chọn loại dự án và xác nhận đúng chi phí, dùng khóa tạm hoặc khóa trong .env. Việc bấm kiểm tra danh sách mô hình gửi yêu cầu liệt kê mô hình của khóa. Không gửi dữ liệu phim trong yêu cầu này. Nếu muốn tự viết tại máy, chọn Ollama trong **Mô hình viết**. Mô hình nhỏ có thể kém hơn khi cần theo dõi nhiều nhân vật và mạch phim dài.

Phạm vi trên là màn hình **Review phim** chính. Công cụ nâng cao và các chế độ dịch, thuyết minh riêng có cài đặt riêng. Các hồ sơ có sẵn có thể hiển thị liên kết tham khảo, ứng dụng không tự mở chúng.

## Khi còn câu chưa xác minh

Con số 423 mô tả số câu chưa có bằng chứng được chấp nhận. Không thể kết luận cả 423 câu đều sai. Đã sửa phần hiển thị tiến độ và bỏ thông báo gây hiểu nhầm rằng Gemini đang kiểm tra. Khi Ollama mất kết nối, khởi động lại dịch vụ, chạy kiểm tra và tiếp tục với lô cũ. Nếu mô hình chưa chắc về tên, số hoặc phủ định, thử Qwen2.5-VL 7B nếu đã cài và đủ RAM, hoặc bổ sung SRT rõ hơn. Không tự đánh dấu mọi câu đạt để xuất.

Luồng kiểm tra tại máy có thể chậm khi chạy CPU. Để giảm thời gian, chọn 1 ảnh mỗi cảnh và giữ **Dựng nhanh**. Hình lấy mẫu không bao phủ mọi khung hình. Phiên bản này giữ chức năng mã hóa một lần của bản trước. Không có số đo cho toàn bộ quy trình với máy của bạn.

## Giao diện hồ sơ phim

![Hồ sơ phim với dữ liệu minh họa](Ho_so_Ollama_766.png)

## Kiểm thử

Sau khi sửa và chạy lại nhóm bị ảnh hưởng, 803 bài kiểm thử đạt. Một bài dành cho bộ nhân bản giọng CPU 6.1 cũ được bỏ qua vì không còn thành phần đó trong dự án.

Có thể chạy **KIEM_TRA_766.bat** sau khi cài. Đã thử năm tập giả lập, mỗi tập 423 câu, kiểm mã và mốc thời gian, khôi phục sau gián đoạn, chặn phản hồi sai, kiểm dịch ngoại ngữ và chặn gọi Gemini ngoài bước viết trong Review. Một số bài kiểm thử cũ đã được cập nhật từ hành vi tra cứu web và kiểm sub bằng Gemini sang xử lý tại máy. Đã kiểm giao diện bằng Chromium, xuất bằng FFmpeg và thử OCR tiếng Việt. Phản hồi Ollama, Gemini, giọng đọc và phần nghe lại trong bài tích hợp được mô phỏng. Chưa thử trực tiếp trên Windows hay trên 5 tập phim của người dùng.
