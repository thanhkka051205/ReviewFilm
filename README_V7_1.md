# PitchMind AI Pro V7.1 - Data Recovery Hotfix

Bản sửa dựa trên JSON thực tế ngày 15/12/2026 (566 trận). Không chứa API key, cơ sở dữ liệu người dùng hay kết quả thử nghiệm giả lập trong dữ liệu chạy thật.

## Cập nhật từ V7.0
1. Tắt ứng dụng bằng STOP.bat, sao lưu toàn bộ thư mục đang sử dụng hoặc chạy BACKUP.bat.
2. Giải nén ZIP. Sao chép các tệp bên trong thư mục pitchmind_ai_pro_v7_1 vào thư mục V7 đang chạy và cho phép ghi đè mã nguồn. Không xóa .env, .venv hoặc data/database/pitchmind.db của bạn.
3. Chạy START.bat. Nếu cài mới, chạy INSTALL.bat trước.
4. Nếu khóa bị lỗi, chạy CAI_API.bat, nhập đúng khóa của từng dịch vụ rồi khởi động lại. Không cần sửa JSON trả về từ /api/settings. Hai trường apiFootball và oddsApi chỉ cho biết có cấu hình khóa, không xác nhận khóa hoạt động.
5. Mở Nguồn & API, kiểm tra trạng thái và lỗi từng nguồn; làm mới danh sách trận. Chọn trận trực tiếp để cập nhật thông tin hiện có.

## Thay đổi
- Chuyển giờ lịch Flashscore/AiScore quan sát được theo múi giờ trình duyệt sang UTC, không suy diễn giờ đá từ phút live; giữ đúng ngày hiển thị sau khi ESPN cập nhật giờ đá.
- Lịch openfootball chỉ có ngày không được hiển thị như giờ 15:00 UTC đã xác minh. Chỉ phân tích sau khi giờ đá đã được xác nhận.
- Đối chiếu mã giải theo từng nhà cung cấp. Gộp các nguồn khi khớp chính xác giải, thứ tự đội và giờ đá; lịch có giờ khác nhau được giữ riêng và đánh dấu xung đột. Lịch sử có thể phục hồi từ dữ liệu đã tải của một nguồn có đủ mẫu, cùng giải và tên đội chuẩn hóa. Không sao chép odds từ mã trận khác.
- ESPN vẫn hiển thị tỷ số và trạng thái HT/live khi CSV lịch sử lỗi. Mô hình chỉ chạy nếu đủ dữ liệu thực tế; thị trường H2 độc lập với FT. Không thêm odds H2 giả.
- Tách lỗi xác thực khỏi lỗi hạn mức API. Bổ sung trạng thái từng khóa vào /api/settings.
- Cải thiện đếm độ phủ: số trận có phân tích mô hình, thiếu lịch sử, có odds đúng nhà cái, live, xung đột lịch. Số trận mục tiêu trước trận bao gồm tất cả nguồn.
- Không hiển thị preMatchLock nhập từ V4 (hoặc thiếu nguồn/điểm chất lượng) trong danh sách dự báo hiện tại. Bản ghi lịch sử vẫn giữ nguyên.
- 63/63 kiểm thử tự động đạt, trong đó 8 bài mới kiểm tra các tình huống trên. Chưa kiểm tra kết nối nhà cái thật, hiệu chỉnh dự đoán ngoài mẫu hoặc chạy bộ cài trên Windows.

## Giới hạn
Nguồn miễn phí không bảo đảm lịch, đội hình, xG, tỷ số và odds đầy đủ ở mọi giải, đặc biệt các giải cúp và quốc tế. Nếu API không hợp lệ, không có nguồn giá xác thực hoặc lịch sử không khớp thì ứng dụng vẫn có thể báo chờ dữ liệu. Không có đảm bảo tỷ lệ dự đoán thắng 80% hay 100%. Các bản ghi chưa xác minh không được coi là giá thực tế. Không có nguồn 8xBet miễn phí đã được xác minh trong bản này.
