# PitchMind AI Pro V6.1

Ứng dụng phân tích bóng đá trước trận chạy trên máy cá nhân. Giao diện tiếng Việt, mặc định theo giờ Việt Nam. Có thể để trống khóa API để dùng lịch, dữ liệu lịch sử và bảng giá công khai.

**80% là ngưỡng xác suất dự báo. Chưa có bằng chứng cho thấy kèo đơn hay vé xiên đạt tỷ lệ thắng thực tế 80%.** Trong lần kiểm định kèm theo, cả hai nhóm đều không có mẫu đạt chuẩn. Chi tiết ở [báo cáo kiểm định](docs/KIEM_DINH.md).

## Chạy nhanh bản sửa lỗi

Dừng máy chủ cũ, giải nén vào thư mục mới và mở **CHAY_KHONG_API.bat** để tự cài và khởi động mà không dùng khóa cũ. Xem [hướng dẫn ngắn](DOC_TRUOC.txt) để thêm khóa qua **CAI_API.bat**. Dùng **START.bat** để bật các khóa đã lưu. Khóa lưu trong tệp cấu hình cục bộ, không kèm trong ZIP.

**Nguồn & API miễn phí** hiển thị các trạng thái chi tiết. Dòng giá hợp lệ cho biết số trận có ít nhất một thị trường đủ các cửa trong số trận trước giờ bóng lăn của các nguồn có odds. Khi một nguồn lỗi nhưng nguồn khác đã cấp đủ giá, lý do vẫn có trong **Hệ thống & Nguồn**.

## Cài và mở trên Windows

1. Giải nén toàn bộ ZIP vào thư mục mới, chẳng hạn `D:\PitchMind_V6`. Cài Python 3.10 trở lên bản 64 bit và bật **Add Python to PATH**. Bản kiểm thử dùng Python 3.12.
2. Nhấp đúp **INSTALL.bat**. Lần đầu cần Internet để cài thư viện và Chromium. Nếu trình cài Chromium lỗi, CSV, ESPN và các API vẫn dùng được. Chạy **REPAIR.bat** để thử cài lại.
3. Nhấp đúp **START.bat**. Trình duyệt mở [trang phân tích](http://127.0.0.1:8000). Giữ cửa sổ lệnh mở. Lần đầu cần tải lịch và lịch sử của từng giải, có thể mất vài phút tùy kết nối.
4. Xem **Trận đấu & AI** rồi chọn **Đơn đạt chuẩn** hoặc **Chân xiên**. Bấm vào một trận để xem điểm, dữ liệu thiếu, giờ cập nhật và bảng giá. **Gợi ý Xiên** chỉ hiện vé đạt chuẩn cả tổ hợp.
5. Xem **Kiểm định & Mô hình** để đọc kết quả đã đóng gói ngay. Nút tải lại sẽ lấy 88 tệp lịch sử và có thể mất vài phút. **Hệ thống & Nguồn** hiển thị lỗi đồng bộ, nhật ký và tùy chọn tăng điểm tối thiểu.
6. Nhấn **Ctrl+C** trong cửa sổ máy chủ hoặc dùng **STOP.bat** trong cùng thư mục. Chạy **BACKUP.bat** để sao lưu SQLite và **TEST.bat** để kiểm tra phần mềm. **UPDATE.bat** cập nhật các thư viện.

Nếu cổng bận, đổi `PITCHMIND_PORT` trong `.env` rồi khởi động lại. Không cần thay đổi cổng khi cài mới thông thường.

## Giữ lịch sử V5 hoặc V6.0

Sao lưu, dừng hẳn bản cũ rồi sau đó chép tệp `data/database/pitchmind.db` đã đóng vào đúng đường dẫn đó trong thư mục V6 trước lần chạy đầu tiên. Nếu chưa có thư mục, hãy tạo nó. Chỉ dùng cách này với thư mục V6 mới chưa có lịch sử cần giữ. Nếu có tệp WAL chưa ghi hết, hãy tạo bản sao SQLite bằng chức năng sao lưu khi ứng dụng cũ đã dừng. Giữ nguyên bản gốc để phục hồi.

V6 đọc cấu hình cũ, nâng điểm tối thiểu dưới 70 lên 70 và tách thống kê V6 khỏi bản ghi V5. Tùy chọn đã lưu trong giao diện có ưu tiên hơn điểm mặc định trong `.env`. Chép riêng giá trị khóa API cần dùng từ cấu hình cũ. Không chia sẻ tệp `.env`.

## Điều kiện lọc

| Điều kiện | Kèo đơn | Chân xiên | Cả vé xiên |
|---|---:|---:|---:|
| Xác suất dự báo | ≥ 80% | ≥ 80% | ≥ 80% |
| Odds thị trường thập phân | ≥ 1.50 | ≥ 1.20 | Tích giá từng chân |
| Điểm chất lượng dữ liệu | ≥ 70 | ≥ 70 | Điểm thấp nhất trong vé ≥ 70 |

Điểm là điểm chất lượng dữ liệu của trận theo thang 100. Hệ thống kiểm tra ngưỡng trước khi làm tròn. Giá công bằng tính theo nghịch đảo xác suất và chỉ dùng tham khảo. Khi thiếu giá thực, trận đã bắt đầu, dữ liệu mâu thuẫn hoặc chưa đạt ngưỡng, ứng dụng bỏ qua kèo.

Vé gồm 2–10 trận cùng nhà cái, không lặp đội. Mỗi cỡ vé hiển thị tối đa một tổ hợp, ưu tiên xác suất cao theo cách chọn lần lượt. Xác suất vé là tích các xác suất khi giả định độc lập. Hai chân có xác suất 85% chỉ đạt 72,25% cho cả vé. Tương quan thực tế có thể làm kết quả khác đi. Giá gộp chỉ là phép nhân, ứng dụng không kiểm tra khả năng chấp nhận vé của nhà cái.

## Dữ liệu và cách tính điểm

| Thành phần | Điểm | Yêu cầu |
|---|---:|---|
| Định danh và lịch đá | 15 | Đúng đội, giải, mã trận và giờ đá trước trận |
| Phong độ | 20 | Ít nhất 6 kết quả mỗi đội trong 365 ngày, có trận trong 120 ngày gần nhất |
| Sức tấn công và phòng ngự | 15 | Bàn thắng, bàn thua và ít nhất 12 kết quả giải |
| Bảng giá còn hiệu lực | 20 | Đầy đủ các cửa của cùng thị trường, mốc và nhà cái |
| Độ dài mẫu | 10 | Ít nhất 10 kết quả mỗi đội |
| Đối đầu | 10 | Có đối đầu trong lịch sử cùng giải đang xét |
| xG lịch sử | 5 | Có ít nhất 6 trận có cả xG ghi và nhận mỗi đội |
| Sơ đồ | 5 | Có sơ đồ cả hai đội |

Bốn dòng đầu bắt buộc ngay cả khi điểm cộng đã đưa tổng lên 70. Mỗi đội dùng tối đa 12 trận trước đó. V6 tính tỷ lệ tấn công và phòng ngự so với trung bình giải, làm ổn định mẫu nhỏ bằng trọng số tương đương 5 trận trung bình. Khi có xG lịch sử đủ mẫu, V6 lấy trung bình của số bàn và xG. Ma trận Dixon–Coles tạo phân phối tỷ số. Với thị trường đủ giá, dự báo kết hợp 65% phân phối của mô hình và 35% xác suất thị trường đã loại biên theo từng nhà cái rồi lấy trung vị và chuẩn hóa. Đây là trọng số thiết kế, chưa huấn luyện để bảo đảm một tỷ lệ thắng.

## Nguồn dữ liệu

- [The Odds API](https://the-odds-api.com/#get-access) là nguồn 1X2 dự phòng. Mở **CAI_API.bat**, chọn 1 và dán khóa của gói Starter. Chỉ truy vấn khi có trận thiếu giá 1X2 thuộc giải được hỗ trợ. Ứng dụng dùng một thị trường h2h, một vùng EU, hạn mức cục bộ mặc định 12 yêu cầu mỗi ngày UTC và lưu tạm 30 phút. Giá quá 60 phút bị loại. Chỉ nhận trận khớp giải, đúng tên hai đội, thứ tự sân và giờ đá. Xem [tài liệu API v4](https://the-odds-api.com/liveapi/guides/v4/).
- [AiScore](https://www.aiscore.com/vi) có nút riêng **Quét AiScore** cho lịch hôm nay và tỷ số khi trang công khai trả được dữ liệu. AiScore có thể yêu cầu xác minh hoặc trả HTTP 403. Tính năng này không cấp giá để chọn kèo và không tự động vượt qua yêu cầu xác minh.
- ESPN thử lịch từng giải nếu bảng chung thiếu trận hoặc lỗi yêu cầu. Nếu HTTP 403 hoặc 429, ứng dụng dừng các yêu cầu tiếp theo trong lượt đó. Khi tệp lịch CSV không có trận sắp đá, hệ thống thử lấy lịch từ bảng ESPN hôm nay và ngày mai theo múi giờ của bảng, ghép với lịch sử cùng giải khi mỗi tên đội khớp duy nhất. Không làm mới dấu thời gian của giá cũ.
- [Đăng ký API-Football](https://www.api-football.com/pricing) và [đăng ký football-data.org](https://www.football-data.org/client/register) là hai dịch vụ khác nhau. Để trống nếu chỉ muốn dùng nguồn công khai.


- [Football-Data.co.uk](https://football-data.co.uk/downloadm.php) cung cấp lịch CSV, giá trước trận và các tệp kết quả theo mùa trong phạm vi 22 giải. [Chú giải cột](https://football-data.co.uk/notes.txt) mô tả dữ liệu. V6 quy đổi giờ Anh sang múi giờ cài đặt. Tuổi bảng giá dựa trên thời điểm sửa tệp HTTP, mặc định tối đa 24 giờ. Tệp có thể chỉ bao phủ một đợt trận.
- [ESPN](https://www.espn.com/soccer/scoreboard) bổ sung bảng giá cho lịch CSV. V6 đối chiếu giải, giờ đá, chủ và khách. Nếu hai lịch đã khớp đội nhưng mâu thuẫn giờ hoặc trạng thái, V6 khóa kèo. Giá ESPN dùng thời điểm quan sát bảng, tối đa 20 phút. Giờ thay đổi giá tại nhà cái có thể sớm hơn. Giao diện công khai của ESPN có thể thay đổi hoặc thiếu trận.
- [API-Football v3](https://www.api-football.com/documentation-v3) là tùy chọn. Điền `API_FOOTBALL_KEY` trong `.env` rồi mở lại ứng dụng để ưu tiên nguồn này. Mặc định chọn các giải 39, 140, 78, 135, 61. Có thể đặt `PITCHMIND_LEAGUES=39:2026,140:2026` để chọn mùa. V6 kiểm tra ID trận, giải, mùa, giờ và từng trang odds, loại giá quá 6 giờ mặc định. Hạn mức, mùa giải và phạm vi dữ liệu tùy tài khoản. Nếu nguồn này không có bảng giá phù hợp, V6 thử CSV và ESPN. V6 không gửi khóa đến trình duyệt.
- `FOOTBALL_DATA_API_KEY` của [football-data.org](https://www.football-data.org/) dùng để thêm lịch và kết quả. Đây là dịch vụ khác với nguồn CSV.
- **Quét lịch web** dùng Flashscore và dự phòng AiScore, phụ thuộc Chromium và cấu trúc trang. Trận chỉ có lịch hoặc tỷ số sẽ không tự sinh odds. Thông tin live, góc, thẻ và Google News dùng để tham khảo. Tin tức không tự biến thành chấn thương xác nhận hoặc điểm cộng.

V6 xét 1X2 và tổng bàn thắng 2.5 từ tệp CSV, 1X2 và tổng bàn mốc nửa từ ESPN. API-Football còn có thể trả cả hai đội ghi bàn và các mốc tổng bàn từ 0.5 đến 4.5. Mọi thị trường đều xét 90 phút và bù giờ. Ứng dụng không phát hành kèo live. Lịch và odds có thể thay đổi giữa hai lần tải. Không nguồn nào bảo đảm đầy đủ mọi trận, đội hình, xG hoặc chấn thương.

## Lịch sử và cấu hình

Ứng dụng tự khóa lựa chọn đơn đầu tiên đạt chuẩn mỗi trận. Vé xiên được lưu khi bấm lưu. Máy chủ tính lại vé, kiểm tra dữ liệu và loại bản lưu trùng. Lịch sử ghi xác suất, giá thị trường, điểm và nguồn. Tỷ lệ thực tế V6 chỉ tính bản tự khóa hoặc vé được tự đối chiếu thắng/thua. Loại kết quả nhập tay, bản lưu đơn bổ sung, kèo hủy và kèo đang chờ. Tệp xuất CSV có thêm chi tiết từng chân.

Chọn **Đối chiếu ngay** để yêu cầu đồng bộ. Việc cập nhật phụ thuộc lịch xuất bản kết quả và bộ nhớ đệm. CSV lịch được lưu tạm 10 phút, tệp mùa 1 giờ, ESPN 4 phút, lịch API 15 phút và giá API 1 giờ. Khi một trận đổi ngày hoặc nguồn không trả kết quả cùng mã, kèo có thể tiếp tục ở trạng thái chờ. Ứng dụng không đoán kết quả từ tên hai đội. Cần mở ứng dụng để tự đồng bộ.

Cấu hình mặc định chỉ mở trên máy cá nhân. Để sử dụng trong LAN, đặt `PITCHMIND_LAN_MODE=true`, `PITCHMIND_HOST=0.0.0.0` và một mã `PITCHMIND_LAN_PIN` riêng. Khởi động lại sau khi sửa `.env`.

### Chạy bằng dòng lệnh

```bash
python -m pip install -r requirements.txt
python -m playwright install chromium
python launch.py
```

Kiểm tra không cần khóa API bằng `python -m unittest discover -s tests -v`. Chạy lại kiểm định lịch sử bằng `python -m backend.backtesting.replay`. Xem [chi tiết kiểm định](docs/KIEM_DINH.md) để biết giới hạn dữ liệu.
