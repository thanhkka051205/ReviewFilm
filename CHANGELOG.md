## V7.1.0

- Data recovery and schedule reconciliation, transparent API failure states, legacy lock isolation.
- 63 offline regression tests passed. No live-provider validation claimed.

# V7.0

- Dashboard responsive, bộ lọc nghỉ H1, live và nhà cái.
- Mô hình xác suất trước trận / phần còn lại, riêng H2 tại HT; khoảng độ nhạy.
- Kiểm tra tuổi dữ liệu, tỷ số, nguồn và trạng thái giá; không điền giá giả.
- OpenLigaDB dự phòng, ESPN live kết hợp lịch sử CSV, API-Football live và đối chiếu 1xBet The Odds API.
- Cache, hạn mức API và 12 kiểm thử mới.
- Chưa xác minh nguồn live 8xBet miễn phí; không cam kết tỷ lệ thắng.

# V6.1 · 14/12/2026

- Thêm khởi động không cần API, trình nhập khóa cục bộ và liên kết đăng ký. Có thể chuyển sang Edge hoặc Chrome đã cài nếu Chromium của Playwright không khởi động được trên Windows.
- Tách lỗi từng nguồn. ESPN thử truy vấn theo giải khi phù hợp. football-data.org thử bộ lọc một ngày nếu truy vấn khoảng ngày trả HTTP 400. API-Football phân loại lỗi mùa giải, khóa, hạn mức và gộp thông báo trùng.
- Tích hợp The Odds API v4 làm nguồn 1X2 dự phòng, giới hạn cục bộ 12 lần gọi mỗi ngày UTC. Thêm nút riêng cho lịch và tỷ số AiScore. Giá hết hạn vẫn bị loại.
- Giữ quy tắc dự báo của V6.0 và báo cáo lịch sử kèm theo. Chạy 39 bài kiểm thử trên Python 3.12 Linux. Đã thử bảng ESPN thật, đường dự phòng theo giải và phục hồi khi mất lịch CSV. Thử các API có khóa bằng phản hồi mô phỏng. Chưa xác nhận trên Windows hoặc qua tài khoản API thật. AiScore trả HTTP 403 trong lần thử truy cập công khai.

# V6.0 · 14/12/2026

- Tách odds thị trường và giá công bằng. Áp dụng ngưỡng dự báo 80%, odds đơn 1.50, odds mỗi chân 1.20, điểm tối thiểu 70 cho danh sách, phân tích, tự khóa và lưu.
- Đọc CSV theo mùa, kiểm tra chéo giờ và đội với ESPN, hỗ trợ API-Football v3 và lịch football-data.org. Hiển thị độ mới của nguồn và lý do bỏ qua.
- Dùng thống kê tấn công và phòng ngự cùng giải, xG lịch sử khi đủ mẫu và giá đã loại biên. Không gán xác suất mặc định để đưa ra kèo.
- Tách kèo đơn, chân xiên và vé xiên. Kiểm tra lại vé trên máy chủ, loại đội trùng và tính xác suất gộp.
- Đối chiếu khi có kết quả cuối trận theo mã. Tách thống kê tự động khỏi chỉnh sửa tay. Sao lưu SQLite bằng API sao lưu để bao gồm dữ liệu WAL.
- Có báo cáo kiểm định V6, giao diện tiếng Việt, cảnh báo nguồn thiếu và kiểm thử tự động. Chuyển tài liệu kiểm thử bản cũ thành tài liệu lưu trữ V5.
