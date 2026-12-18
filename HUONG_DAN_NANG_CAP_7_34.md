# Review Studio 7.34 — VSE OCR không kẹt mốc 33%

## Cập nhật từ v7.33

- Bấm Dừng trong Studio. Đóng tiến trình Studio và cửa sổ CMD. Nếu VSE còn chạy, kiểm tra Task Manager và chỉ kết thúc các tiến trình VideoSubFinder/Python của lượt OCR vừa dừng. Sao lưu chương trình.
- Giải nén PATCH trực tiếp vào D:\auto_movie_review (cùng thư mục run_ui.bat), ghi đè file chương trình. Giữ `.venv`, `.venv_vse`, `vendor`, `.env`, `du_an` và phim nguồn. Không cần cài lại VSE đã cài thành công.
- Chạy `run_ui.bat`, Ctrl+F5, kiểm tra Studio 7.34. Chọn riêng tập 10, Lấy SRT + TXT, Chỉ chữ trên màn hình, VSE Offline, tiếng Việt, vùng dưới, Nhanh hoặc Cân bằng. Chạy một tập trước khi thử cả danh sách.

## Thay đổi

1. VSE cũ chạy các công đoạn theo tiến trình trung bình. Mốc 33% không chứng minh treo. VideoSubFinder trên Windows ở mã upstream đã ghim dùng `stdout=PIPE, stderr=PIPE` rồi `wait()` mà không đọc hai pipe. Đây là một nguyên nhân có thể gây kẹt, chưa xác nhận trên PC người dùng.
2. Chạy VideoSubFinder với log trực tiếp ra file, kiểm tra mã thoát và mốc thời gian đầu ra. Sau đó đọc ảnh ở từng khoảng phụ đề bằng lớp OCR chính thức của VSE/PaddleOCR trong cùng một tiến trình Python. Không dùng hàng đợi OCR nhiều tiến trình cũ.
3. Nhanh: một ảnh giữa mỗi khoảng chữ, detector nhẹ. Cân bằng: CPU dùng detector nhẹ, GPU có CUDA dùng model auto; đọc lại hai vị trí bổ sung nếu cần. Kỹ hơn: đọc ba vị trí mỗi khoảng, không phải quét mọi khung hình kiểu precise upstream. Mọi chế độ dựa trên mốc VideoSubFinder, có thể bỏ sót chữ ngắn, lỗi dấu/tên; kiểm tra báo cáo và so với phim.
4. Cache mốc và kết quả từng khoảng theo dấu vân tay tệp, ngôn ngữ, vùng OCR, chất lượng và model/device. Nếu dừng/lỗi, chạy lại đúng lựa chọn để dùng dữ liệu đã lưu. V7.33 chưa lưu cache theo từng khoảng, nên lượt cũ đang dừng không bảo đảm tiếp tục chính xác mốc 33%. SRT đã hoàn thành vẫn giữ.
5. Hiện trạng thái dò chữ, nạp OCR, số khoảng đã OCR, thời gian đã chạy; cập nhật trạng thái chờ khoảng 15 giây. Nếu không thấy tiến triển mới trong 300 giây ở OCR (600 giây ở khởi tạo/dò hình), ngừng lượt và giữ cache. Giới hạn này có thể chặn một tác vụ rất chậm nhưng chưa treo; không coi đó là lỗi dữ liệu nguồn.
6. Xem `du_an/<id>/_subtitle732/vse.log`, `vse_vsf734.log`, `vse_quality734.json`, và `subtitle_report732.json`. Báo cáo ghi nhận các khoảng trống, độ tin cậy thấp và kết quả không đồng nhất. Không ghi đè phụ đề hợp lệ đã có nếu lượt mới thất bại. Nếu cần đọc lại từ đầu, chỉ sau khi dừng tác vụ, đổi tên thư mục `_subtitle732/vse_cache734` thành thư mục sao lưu, chọn lấy lại tập đó. Không xóa cache hoặc phụ đề các tập khác.
7. Lỗi AAC của tập 10 là vấn đề riêng. Chế độ chỉ chữ không yêu cầu Whisper hoặc giải mã âm thanh. Nếu VideoSubFinder/OpenCV vẫn không đọc được hình, cần kiểm tra/đổi nguồn hợp lệ. Không khẳng định đã sửa AAC.

## Kiểm thử

9 test chức năng mới và 28 test hồi quy (12 subtitle732, 10 media733, 6 batch731) đạt. Test mới gồm chạy tiến trình con thật ghi 500 KB log, từ chối mã thoát lỗi, kiểm tra mốc UTF-16, cache sau lỗi, đọc nhiều mẫu, giữ các khoảng trống và lấy đúng khung MP4 bằng OpenCV. OCR VSE và VideoSubFinder trong các test tích hợp là giả lập. Tesseract tiếng Việt thật trong test hồi quy chạy được trên clip 7 giây. Chưa chạy VSE/PaddleOCR thật trên Windows, chưa chạy tập 10 hoặc đo tốc độ thực tế. Chưa chạy toàn bộ test hay build EXE/APK.
