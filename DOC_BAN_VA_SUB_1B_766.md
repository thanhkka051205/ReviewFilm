# Bản vá không dừng sớm ở xác minh phụ đề 1B

Dùng với đúng **Auto Review Studio Full v7.66**. Đóng Studio, giải nén ZIP vào thư mục có `CHAY_STUDIO.bat`, thay tệp mã trùng tên. Bản này đã gộp bản vá Một nút và Render CPU Tự động trước đó. Không chứa hay ghi đè thư mục dự án, `.venv` hoặc `.env`. Nếu có sửa mã riêng, lưu bản sao trước khi thay.

Mở lại Studio, chọn lô cũ rồi bấm **Tự sửa và xuất cả lô**. Không xóa phụ đề, không chọn lấy lại nguồn. Bản vá dùng lại các câu đã xác minh nếu nguồn và thiết lập vẫn khớp; không đổi tên mô hình hoặc căn cứ đã dùng để chứng nhận câu. Nó không thể khôi phục một điểm kiểm tra mà người dùng đã xóa hay điểm kiểm tra thuộc bản nguồn khác.

## Trước và sau

- Trước: ba nhóm liên tiếp chưa được Ollama xác nhận có thể làm cả tập dừng trước khi kiểm tra các nhóm phía sau. Một nhóm thiếu mã trong phản hồi cũng có thể làm bỏ qua phần còn lại của lượt.
- Sau: thử các nhóm đến hết tập khi dịch vụ còn chạy, kể cả gặp nhiều nhóm chưa rõ. Sau lượt đầu, thử lại những câu chưa đạt theo nhóm nhỏ hơn; giới hạn tối đa 24 lượt đơn câu và ưu tiên xác nhận lại câu vừa được đề xuất sửa. Nếu toàn bộ lượt đầu không có mã câu hợp lệ, lượt nhóm nhỏ ban đầu chỉ thăm dò tối đa 40 câu rải đều để tránh chạy hàng trăm lượt trên CPU. Nếu Ollama thật sự lỗi kết nối/xử lý 3 lượt liên tiếp, dừng có thông báo và giữ phần đạt.
- Chỉ lưu câu đạt dựa trên các quy tắc hiện có. Không bỏ bảo vệ tên, số, phủ định hay mốc thời gian; không tự đổi trạng thái thiếu bằng chứng thành đạt; không chuyển bước 1B sang Gemini. Vẫn chặn xuất khi thiếu kết quả bắt buộc.

## Kiểm thử

Kiểm thử mô phỏng qua `batch.run`, sắp sẵn một dải câu khó giữa 120 câu. Bản cũ dừng sau câu 48 dù phía sau vẫn có câu có thể xác minh; bản vá thử cả 120 câu, giữ 65 câu đạt, và khi tiếp tục chỉ gọi lại đúng 55 câu còn thiếu. Phụ đề nguồn giữ nguyên và chưa có tệp xuất khi kiểm duyệt chưa đạt. Đã kiểm tra thêm mô phỏng 5 tập × 423 câu, phản hồi Ollama sai định dạng, mất Ollama rồi chạy tiếp và định tuyến không dùng Gemini ở bước 1B. Không chạy Ollama thật với tập của bạn hoặc trên máy Windows của bạn, nên không khẳng định 411 câu thật sẽ đạt hết.
