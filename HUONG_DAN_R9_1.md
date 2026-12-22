# Auto Review Studio 7.74 R9.1 · Gemini và Tiên Nghịch

Bản vá ngày 21/12/2026. Dùng trên FINAL R9 của Auto Review Studio 7.74. Không cài cả hai gói.

## Cập nhật nhanh

1. Bấm Dừng trong Studio, chờ chương trình dừng tác vụ, đóng cửa sổ và dừng cả máy chủ run_ui nếu đang mở. Sao lưu thư mục R9.
2. Giải nén AutoReviewStudio_774_R9_1_GEMINI_FIX.zip vào thư mục R9 có CHAY_STUDIO.bat. Cho phép ghi đè tệp cùng tên. Giữ nguyên .env, .venv, mô hình và thư mục dự án. Không cần xóa cache. Nếu dùng FULL thì giải nén vào thư mục mới và làm theo phần cài lần đầu của HUONG_DAN_R9.md.
3. Mở CHAY_STUDIO.bat hoặc run_ui.bat. Chỉ chạy một bản. Kiểm tra nhãn **7.74 R9.1**. Nếu dùng trình duyệt, nhấn Ctrl+F5 khi còn thấy giao diện cũ. Mở lại lô cũ rồi tiếp tục, tránh ép nhận dạng lại.
4. Chọn Gemini Auto và đúng dự án miễn phí đã xác nhận. Chỉ cấp quyền gửi dữ liệu nếu được phép. Giữ mốc đã xác nhận hoặc chọn Giữ nguyên 100%. Không bắt buộc bật Nhanh.

## Cách xử lý 1B

- Luồng Review loại Gemini cao hơn 3.6 kể cả khi lô cũ lưu 4-hydrogen, 3.7 hay 3.8. Nếu cấu hình tối đa thấp hơn, giữ mức thấp hơn. Chỉ chọn trong danh sách đã lọc theo khóa, nhóm chi phí và khả năng đọc ảnh. Không tự bật DeepSeek hoặc model trả phí.
- Terminal hiển thị nhóm phụ đề, model và mã lỗi. Lỗi 400, 401, 402 hoặc 403 dừng đổi model. 404 loại tạm 30 phút. 503 chờ ít nhất 30 giây cho model đó. 429 xét gợi ý chờ từ dịch vụ. Tránh gửi cùng lỗi kết nối lần lượt đến mọi model. Khoảng chờ được chia sẻ theo khóa và model giữa các tác vụ trong phiên.
- Mỗi yêu cầu thử tối đa 4 model đủ điều kiện, mỗi model một lần trong lượt. 1B chờ tự thử lại tối đa hai lần với ngân sách chờ 180 giây, chưa tính thời gian gọi API. Khi không còn lựa chọn do hạn mức ngày hoặc bằng 0, lưu tiến độ và tạm dừng. Không dùng khóa trả phí để chạy tiếp. Mã lỗi hiển thị ở lần gọi mới giúp phân biệt nguyên nhân mà log R9 chưa ghi.
- File glossary_tien_nghich.json nằm cạnh CHAY_STUDIO.bat. Tự nhận diện Tiên Nghịch, Tien Nghich, 仙逆 và Renegade Immortal từ tên tệp. Lô một tập cũng xét tên phim đã nhập. Lô nhiều tập xét theo từng tệp để tránh áp dụng nhầm phim. Không cần dán JSON vào ô bảng tên. Đổi nội dung từ điển sẽ làm kiểm tra lại các bước phụ thuộc.
- Mặc định 24 câu cần xử lý mỗi nhóm, tối đa 3 câu trước làm ngữ cảnh. Mỗi dòng có mã cùng thời gian bắt đầu, kết thúc và text_vi. Giữ tệp và phụ đề nguồn. Hệ thống kiểm chữ Hán, dấu hiệu tiếng Anh, xưng hô, thuật ngữ, chữ số, tốc độ và dấu câu. Ngưỡng 17 ký tự/giây tính cả khoảng trắng, dấu câu. Có thể chỉnh max_cps từ 15 đến 18 trong JSON. Không đếm chữ Anh trong Nguyên Anh hay Anh Biến như đại từ.
- Nếu muốn giảm số lượt, bật **Bước 1B · bỏ lượt soát nghĩa riêng** trong Phụ đề & AI. Kiểm tra tự động tại máy vẫn chạy. Câu cần dịch hoặc sửa mới dùng Gemini nếu đã cấp quyền. Nếu bật soát nghĩa riêng sẽ có thêm yêu cầu kiểm tra độc lập. Bản dịch chưa đạt được thử sửa thêm tối đa hai lượt theo mã lỗi, không kéo giãn mốc. Nếu vẫn chưa đạt, xem mã câu và giây nguồn. Câu quá ngắn có thể cần chỉnh phụ đề nguồn.
- Không bật thanh toán hoặc chuyển nhà cung cấp để xử lý lỗi. Kiểm tra dự án và phí với tài khoản của bạn. Không gửi khóa kèm ảnh chụp log.

## Phạm vi kiểm tra

Bộ kiểm thử 7.74, các ca chọn model và kiểm tra lô thử dùng phản hồi API mô phỏng. Đã thử thay đổi model khi 503, dùng lại kết quả, đồng thời hai tác vụ, sai thời gian và chỉ sửa câu lỗi. Tệp TEST_REPORT.md và TEST_OPEN_R9.txt là lịch sử bản nền R9. Chưa nghiệm thu với API thật của người dùng hoặc Windows và RX 6550M. Bộ lọc từ tiếng Anh và xưng hô là quy tắc nhận diện, có thể bỏ sót hoặc đánh dấu nhầm. CPS là mức ước lượng trước khi đo âm thanh thật.
