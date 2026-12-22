# Studio v7.66: bỏ xác minh nghĩa từng câu ở 1B

Đóng Studio. Giải nén ZIP vào đúng thư mục có `CHAY_STUDIO.bat`, thay tệp mã trùng tên và mở lại lô cũ. Bản này gộp các bản vá CPU, Gemini 1B và tải SRT sạch trước đó. Không ghi đè phim, phụ đề nguồn, lô, mô hình, `.env` hoặc khóa. Sao lưu tệp mã đã tự chỉnh nếu có.

- Nếu lô đang kẹt ở 1B, sau khi dừng và mở bản mới chọn **Bỏ xác minh nghĩa và chạy tiếp**. Nút lưu lựa chọn cho lô đang mở rồi tiếp tục. Không cần lấy lại phụ đề.
- Cũng có thể sửa ở **Phụ đề & AI → Bước 1B · bỏ AI xác minh từng câu (vẫn kiểm tra mốc và chữ Việt)**, rồi lưu thiết lập. Tùy chọn tắt mặc định cho lô chưa chọn, không áp dụng tự động sang lô khác.

## Còn kiểm gì?

Nếu đã có SRT tiếng Việt, không gọi Gemini/Ollama cho việc soát nghĩa từng câu. Studio vẫn kiểm số câu, mã, trật tự, mốc giờ, chữ Việt, và đối chiếu với nguồn hiện tại. **Câu dịch sai nghĩa vẫn có thể lọt** vì không làm bước kiểm này. Nếu phụ đề thật sự còn ngoại ngữ, bộ dịch đã chọn vẫn chạy để tạo bản tiếng Việt, không phải một lượt AI kiểm nghĩa thứ hai. Tắt tùy chọn để kiểm nghĩa lại nếu cần.

Báo cáo ghi **đạt kỹ thuật · chưa kiểm nghĩa**, không ghi đã xác minh đủ 403 câu. Bước lọc đầu/đuôi, quy tắc chạy hết từng công đoạn cho cả lô, kiểm tra kịch bản, giọng, timeline và kiểm duyệt tệp cuối giữ nguyên. Không có xử lý upload YouTube tự động.

Đã kiểm thử 403 cue tiếng Việt đi qua 1B và sang bước 2 mà không gọi Gemini/Ollama để xác minh. Đã kiểm thử mốc hoặc dữ liệu bị đổi vẫn không đạt, phụ đề ngoại ngữ vẫn được dịch, bật lại soát nghĩa không tái dùng kết quả kỹ thuật làm bằng chứng, và kiểm duyệt cuối vẫn chặn nếu thiếu dữ liệu ở các bước khác. 29 kiểm thử cục bộ đạt trên Full v7.66 + bản vá. Chưa chạy tập thật hoặc đo tốc độ trên Windows.
