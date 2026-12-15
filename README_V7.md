# PitchMind AI Pro V7.0

## Cài đặt Windows
1. Giải nén ZIP vào thư mục mới, không ghi đè V6.2. Cài Python 3.10 trở lên và bật Add Python to PATH.
2. Chạy INSTALL.bat, sau đó START.bat. Trình duyệt mở tại http://127.0.0.1:8000 (nếu chưa mở, nhập địa chỉ này).
3. Không có API key: chạy CHAY_KHONG_API.bat. Nguồn công khai có thể thiếu trận, thiếu dữ liệu lịch sử, thiếu giá hoặc chậm; không tự sinh trận/giá thay thế.
4. Có API key: chạy CAI_API.bat để nhập API-Football / The Odds API / football-data.org nếu có. Đóng rồi chạy lại START.bat. Không cần mua API để chạy chế độ công khai. Không gửi khóa cho người khác.
5. TEST.bat chạy bộ kiểm thử offline. STOP.bat dừng máy chủ. BACKUP.bat sao lưu. Bản này không tự chuyển dữ liệu đang chạy từ bản cũ; các backup được cung cấp trong ZIP gốc vẫn giữ lại.

## Giao diện và phân tích
- Trước trận, Nghỉ H1, Đang đá, Có dự báo, Có giá mục tiêu: bấm ô thống kê hoặc bộ lọc danh sách. Chọn trận để xem tỷ số, thời điểm đọc, thống kê, xác suất, nguồn giá.
- Tại Nghỉ H1, đổi Cả trận / Riêng H2. H2 là xác suất bàn thắng và kết quả riêng trong hiệp 2; không dùng giá cả trận làm giá H2. Khi H2 bắt đầu, mô hình cập nhật dự báo kết quả cả trận theo thời gian còn lại.
- Mô hình thống kê (không phải LLM và không gọi API AI trả phí): Dixon-Coles / Poisson, lịch sử ghi/thủng lưới, trọng số theo độ gần và phong độ, đồng thuận thị trường nếu đủ điều kiện; live dùng tỷ số, phút thi đấu, dữ liệu sút/thẻ khi có. Xác suất không phải tỷ lệ thắng đã được kiểm định. Fair odds là nghịch đảo xác suất mô hình, không phải giá có thể đặt. Khoảng ±20% là phân tích độ nhạy cường độ bàn thắng, không phải khoảng tin cậy.
- 1xBet và 8xBet có cột riêng. Giá nguồn chỉ xuất hiện nếu nhãn nhà cái và thông tin trận đáp ứng kiểm tra; không dùng nguồn khác để điền. Giá live API-Football không xác định tên nhà cái được ghi riêng. The Odds API không xác nhận kèo đang mở nên giá live từ đó chỉ là quan sát tham khảo, không dùng để hòa trộn mô hình live.
- Live: tỷ số đọc quá 150 giây, giá quá 90 giây, tỷ số xung đột, sai mã trận, giá bị khóa, hoặc không có đủ lịch sử thì không dùng phần dữ liệu đó. Giá live có thể thay đổi ngay sau khi đọc. Trước trận cũng kiểm tra tuổi nguồn và giờ đá. Chế độ giao diện tự làm mới 20–45 giây; đồng bộ nguồn có bộ nhớ đệm và hạn mức riêng, không phải stream thời gian thực.
- Các tab lịch sử, gợi ý xiên, kiểm định cũ được giữ để tương thích. Ngưỡng chất lượng ở đó không phải xác suất thắng đã hiệu chỉnh. Không tự đặt cược hoặc tích hợp tài khoản nhà cái.

## Nguồn dữ liệu và giới hạn
| Nguồn | Vai trò | Điều kiện |
|---|---|---|
| Football-Data.co.uk | CSV lịch sử và lịch/giá trước trận nếu tệp có | Miễn phí, tùy giải, cột giá và thời điểm cập nhật |
| openfootball | Lịch và kết quả theo giải | Công khai, không phải odds live |
| ESPN scoreboard | Lịch, tỷ số, trạng thái live; ghép lịch sử CSV nếu khớp | Endpoint công khai không chính thức; có thể đổi/gián đoạn |
| OpenLigaDB | Nguồn dự phòng Bundesliga và lịch sử | Miễn phí, dữ liệu cộng đồng ODbL; không có cam kết SLA |
| API-Football | Lịch, lịch sử, tỷ số, odds và thống kê live tùy gói | Khóa API; gói miễn phí có hạn mức và phạm vi giới hạn |
| The Odds API | Giá 1xBet nếu trả về đúng mã onexbet; kiểm tra điểm live riêng | Khóa API, quota và giải hỗ trợ; trạng thái mở kèo không xác nhận |
| football-data.org / quét web | Nguồn lịch, tin bổ trợ giữ từ bản cũ | Có thể cần khóa / Chromium; không bảo đảm lịch hoặc giá |

Mặc định giới hạn API-Football 90 yêu cầu/ngày UTC qua SQLite; The Odds API 12 lần gọi/ngày UTC (một lần gọi có thể tốn hơn một credit tùy API). Chu kỳ live mặc định 120 giây, điều chỉnh trong .env; tăng tốc không tạo thêm quota. Quota nhà cung cấp vẫn có quyền giới hạn trước mức cục bộ.

Chưa tích hợp được feed live 8xBet miễn phí đã xác minh. Có cột nhận giá 8xBet thật nếu một nguồn hiện có cung cấp đúng nhãn và dữ liệu hợp lệ, nhưng không cam kết xuất hiện. Nguồn 1xBet cũng không bao phủ tất cả trận và thị trường. Không có cách đảm bảo 100% chính xác dữ liệu, 100% trận đủ thông tin, hay dự báo luôn đúng. Không dùng dữ liệu mẫu làm dữ liệu thật.

Tài liệu nguồn:
- https://www.api-football.com/documentation-v3
- https://www.api-football.com/pricing
- https://the-odds-api.com/sports-odds-data/bookmaker-apis.html
- https://the-odds-api.com/liveapi/guides/v4/
- https://www.openligadb.de/
- https://github.com/OpenLigaDB/OpenLigaDB-Samples
- https://www.football-data.co.uk/

## Kiểm thử bản phát hành
55 unit/integration tests offline đạt, gồm 43 bài cũ và 12 bài V7. Giao diện Chromium headless kiểm tra hai kích thước 1440x1000 và 390x844 với payload giả lập: HT, chọn H2, lọc tên nhà cái, không tràn chiều ngang và không lỗi JS. Chưa chạy cài đặt Windows thực tế, chưa xác minh kết nối nhà cung cấp bằng API key thật, chưa backtest chứng minh cải thiện độ chính xác ngoài mẫu. Xem docs/TEST_V7.txt. Tài liệu V6.2 bên dưới docs chỉ dùng để tham khảo tính năng cũ, ưu tiên hướng dẫn V7 này.
