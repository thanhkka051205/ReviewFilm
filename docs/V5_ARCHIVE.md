# Báo cáo Kiểm thử & Đo lường Hiệu năng — PitchMind AI Pro V5.0

## 1. Kết quả Unit Test (`python3 -m unittest discover -s tests -v`)
- **Tổng số test:** 11/11 PASSED (0.078s)
- **Phạm vi kiểm thử:**
  - `test_core_and_models.py`: State machine (`45+7'`, `90+10'`, `HT`, `ET`, `PEN`, `Finished`, `Postponed`, `Cancelled`), tách biệt đội hình (`FIRST_TEAM` vs `WOMEN` vs `U21` vs `RESERVES`), chuẩn hóa 1X2 = 1.000 và tính đơn điệu Tài/Xỉu, xử lý phút 90' không gợi ý Tài 4.5, góc chưa đồng bộ trả `MISSING`, và walk-forward backtest.
  - `test_settlement_and_db.py`: Đối chiếu cấu trúc (`1-2` -> `Tài 2.5 WON`, `Tài 2.25 WON`, `Xỉu 2.5 LOST`), quy tắc Xiên 1 trận thua = `LOST`, chuyển đổi `pitchmind_store.json` sang SQLite kèm sao lưu.
  - `test_api_and_security.py`: Kiểm tra `/api/health`, `/api/providers/status`, xác thực đầu vào `PATCH /api/settings`, danh sách yêu thích và khóa PIN khi bật chế độ LAN (`403` khi tắt LAN, `401` khi sai PIN, `200` khi đúng PIN).

## 2. Kết quả Đo lường Thực tế (Linux Sandbox, Python 3.11, CPU)
- Phân tích 100 trận đấu bằng `analyze_match_v5`: **422.07 ms** (~4.22 ms/trận)
- Chạy Walk-Forward Backtest trên 120 trận lịch sử: **74.97 ms**
- Thực thi 3 API calls qua FastAPI `TestClient` (`/api/health`, `/api/system/status`, `/api/history`): **45.15 ms**
- Bộ nhớ Python đỉnh điểm được `tracemalloc` ghi nhận trong quá trình benchmark: **0.71 MB**

## 3. Giới hạn kiểm thử trong môi trường Sandbox
- Các file `.bat` (`INSTALL.bat`, `START.bat`, `STOP.bat`, `REPAIR.bat`, `UPDATE.bat`, `BACKUP.bat`) được viết chuẩn Windows CMD/UTF-8 nhưng **chưa được thực thi trực tiếp trên máy chủ Windows thật** do sandbox chạy Linux.
- Trình thu thập dữ liệu trực tuyến Playwright (`flashscore.vn`, `aiscore.com`) chưa chạy thực tế bên ngoài mạng internet trong sandbox; khuyến nghị người dùng chạy `INSTALL.bat` và `START.bat` trên Windows để xác nhận kết nối trực tiếp tới nguồn dữ liệu.
