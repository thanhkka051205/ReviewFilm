# Kiểm định PitchMind V6 ngày 14/12/2026

## Kết quả chính

| Nhóm | Số mẫu | Thắng | Tỷ lệ | Khoảng Wilson 95% |
|---|---:|---:|---:|---|
| Đơn đạt ngưỡng 1.50 | 0 | — | Chưa xác định | — |
| Chân riêng lẻ đạt ngưỡng 1.20 | 66 | 55 | 83,33% | 72,57% đến 90,43% |
| Vé xiên đạt xác suất gộp 80% | 0 | — | Chưa xác định | — |

Mỗi trận lấy tối đa một chân tốt nhất. Có 11 chân thua. Mức 83,33% chỉ mô tả 66 lựa chọn riêng lẻ trong mẫu lịch sử. Cận dưới ước lượng thấp hơn 80%. Kết quả chưa cho phép kết luận tỷ lệ thắng tương lai của bất kỳ nhóm nào đạt 80%. Các trận có thể liên quan đến cùng một đội, nên khoảng Wilson chỉ mang tính tham khảo.

Xem [từng lựa chọn và thống kê](KIEM_DINH_V6.json) hoặc mở **Kiểm định & Mô hình** trên giao diện. Số mẫu bằng 0 nghĩa là không có lựa chọn phù hợp để tính tỷ lệ.

## Cách thực hiện

- Tải 88 tệp từ [Football-Data.co.uk](https://football-data.co.uk/downloadm.php), bốn mùa mỗi giải. Tệp theo đường dẫn `https://football-data.co.uk/mmz4281/{mùa}/{giải}.csv`. Mã giải gồm E0, E1, E2, E3, EC, SP1, SP2, D1, D2, I1, I2, F1, F2, N1, B1, P1, G1, T1, SC0, SC1, SC2, SC3.
- Khởi tạo lịch sử với 7.799 trận mùa 2023/24. Xét 18.424 trận từ mùa 2024/25, 2025/26 đến phần đã có của mùa 2026/27 tại thời điểm tải. Có 17.037 trận đủ dữ liệu theo ngưỡng 70. Bỏ hàng lỗi, thiếu giờ hoặc mâu thuẫn. Bản tải dùng để chạy có một dòng kết quả không hợp lệ tại F2 mùa 2025/26.
- Dự báo theo thứ tự ngày địa phương Anh. Chỉ thêm kết quả ngày đang xét sau khi đã tạo xong dự báo cho ngày đó. Chỉ số xG, số bàn và kết quả của chính trận đang xét không được đưa vào đầu vào. Chỉ dùng các cột odds trước đóng cửa theo từng nhà cái, bỏ giá tổng hợp và giá đóng cửa. Trong bản kiểm định này chỉ có 1X2 và tổng bàn 2.5.
- Tệp lưu trữ không có thời điểm từng giá. Mô phỏng giả định bảng giá còn hạn ngay trước trận đầu tiên mỗi ngày và xét các vé cùng ngày. Đây là giả định khi kiểm định. Lúc chạy trực tuyến, V6 kiểm tra thời gian thực tế do nguồn cung cấp. Lịch sử không tái hiện điểm thay đổi giá, độ trễ công bố kết quả, hạn mức hay khả năng ghép vé của nhà cái. Không suy rộng kết quả sang giá ESPN, API-Football hay thị trường khác.
- Chạy lại bằng `python -m backend.backtesting.replay`. Muốn dùng tệp riêng, đặt tên dạng `E02526.csv` cho giải E0 mùa 2025/26 rồi chạy `python -m backend.backtesting.replay --folder THU_MUC_CSV`. Nguồn có thể cập nhật mùa đang diễn ra, nên số mẫu chạy lại có thể thay đổi. Gói ZIP chứa kết quả tổng hợp và chi tiết 66 lựa chọn, không kèm 88 tệp dữ liệu của bên thứ ba.

## Kiểm tra phần mềm

- 27 bài kiểm thử tự động với Python 3.12 trên Linux, gồm giới hạn số học, lọc theo ngày, độ mới, thời gian mùa hè ở Anh, mã trận, lưu trùng, phân trang API, loại chỉnh sửa thủ công và tự đối chiếu.
- Thử trình duyệt Chromium ở độ rộng 1.400 và 390 pixel. Lần thử trực tuyến ngày 14/12/2026 lấy được 9 trận từ CSV với 12 kết quả mỗi đội. Giá CSV cũ bị loại. ESPN bổ sung 1X2 và tổng bàn cho 9/9 trận, điểm từ 85 đến 95. Không có lựa chọn vượt toàn bộ ngưỡng trong lần thử này. Đây là kiểm tra đường truyền dữ liệu ở một thời điểm.
- Đã thử API-Football bằng phản hồi kiểm thử, chưa xác nhận kết nối có khóa thật. Chưa chạy các lệnh BAT trên Windows. Khả năng quét các trang web bổ sung phụ thuộc trình duyệt và nguồn.
