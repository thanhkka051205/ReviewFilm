# Auto Review Studio 7.74 R9 · Hướng dẫn Windows

**Bản thử nghiệm.** Chưa nghiệm thu trọn tập trên Windows và AMD. Đọc TEST_REPORT.md để biết kết quả trên Tru Tiên 102. Các hướng dẫn 7.73 và R1–R8 được giữ làm tài liệu lịch sử. Khi có khác biệt, dùng hướng dẫn này.

## Chọn một cách cài

1. **FULL** dùng cho thư mục mới. Giải nén vào thư mục có quyền ghi, chẳng hạn `D:\AutoReview_R9`. Đây là mã nguồn chạy qua Python. Không chạy lại bộ cài EXE cũ.
2. **FIX** dùng cho `AutoReviewStudio_774_FINAL_R8_FULL.zip`. Bản vá đã gồm phần sửa lưu R8 SAVE. Đóng Studio và sao lưu nguyên thư mục R8 sang vị trí riêng. Giải nén FIX vào bản sao để các tệp cùng tên được thay ở đúng cấp chứa `CHAY_STUDIO.bat`. Nếu đã dùng SAVE, giữ tệp báo cáo SAVE cũ cũng được. Không dùng FIX làm bản cài độc lập hoặc đè lên bản đã tự sửa mà chưa so sánh.
3. **Khôi phục** bằng cách đóng Studio rồi mở lại thư mục R8 đã sao lưu. Dùng dữ liệu lô và cấu hình của bản sao tương ứng. Giữ riêng các video mới xuất. Không chép ngược dữ liệu lô R9 lên bản sao duy nhất.

Có thể kiểm tra ZIP bằng `Get-FileHash .\AutoReviewStudio_774_FINAL_R9_FULL.zip -Algorithm SHA256` trong PowerShell, đổi tên tệp nếu dùng FIX. So với SHA256SUMS.txt đi kèm ngoài gói. Trong mỗi gói, SHA256_R9.txt mô tả **cây đích sau khi cài xong**, trừ chính danh sách này.

## Chuẩn bị lần đầu

- Windows x64, Python 3.12 x64, Microsoft Edge WebView2, FFmpeg và FFprobe trong PATH. Chạy `CAI_DAT_774.bat` khi có mạng để cài môi trường và chuẩn bị mô hình. Máy đã cài cần kiểm tra lại phụ thuộc nếu chuyển từ bản cũ. Có thể chạy `setup_windows.bat auto` từ thư mục ứng dụng. Những tên tệp có 773 được giữ để tương thích.
- Chạy `CAI_VAD_R9.bat` trong thư mục đó để kiểm tra Silero hoặc WebRTC. Có gói WebRTC offline riêng cho CPython 3.12 Windows x64. VAD phát hiện vùng có thể có tiếng nói. Để nhận dạng vẫn cần Whisper.
- Kiểm tra Whisper Vulkan và đường dẫn model đang dùng. Nếu thiếu model dự phòng, chạy `TAI_WHISPER_741.bat` khi có mạng, chọn số 5 nếu cấu hình dùng large-v3-turbo. Thử nghe giọng tiếng Việt offline trong Studio trước khi chạy cả lô. Môi trường ảo, khóa API, bộ trọng số Whisper và giọng cá nhân không kèm theo ZIP.
- Cấu hình Gemini Auto trong dự án đã xác minh hạn mức và **không bật thanh toán**. Kiểm tra giới hạn với tài khoản của mình trước khi xác nhận. Chỉ cho phép gửi phụ đề và bảng ảnh khi có quyền. Danh sách model không xác minh được tình trạng lập hóa đơn của dự án. Không đưa khóa vào dòng lệnh hoặc gửi kèm báo cáo.

## Chạy một lô

1. Mở `CHAY_STUDIO.bat`, thêm phim, kiểm tra đúng tập, nguồn phụ đề và thư mục xuất.
2. Vào **Bỏ đầu / đuôi** của tập. Hai ô đều là **thời lượng bỏ**. Nhập giây, MM:SS hoặc HH:MM:SS, có thể dùng phần lẻ đến ba chữ số. Điền 0 cho phía muốn giữ. Bấm **Giữ nguyên 100%** để xác nhận 0 và 0 trong một lần. Ô trống chưa phải xác nhận.
3. Ví dụ phim 25 phút bỏ đầu 01:30 và bỏ đuôi 02:00 sẽ giữ từ 01:30 đến trước 23:00, còn 21:30. Review cần ít nhất 12:54. Nếu đang đứng ở phút 23:00, dùng nút đánh dấu bắt đầu bỏ đuôi để điền 02:00. Kiểm tra khung hình hai phía. AI chỉ gợi ý. Điền gợi ý vào nháp rồi xác nhận nếu phù hợp. Không cắt chỉ vì chưa có phụ đề.
4. Khi áp dụng cả lô, kiểm tra bảng cho từng tập. Mốc thủ công riêng được giữ. Tập có thời lượng ngắn hơn tổng bỏ phải được xử lý riêng. Thay video cần xác nhận lại. Kiểm tra trạng thái đã lưu rồi bấm **Chạy**. Có thể để **Nhanh** tắt.
5. Nếu báo thiếu phụ đề, xem khoảng thời gian cụ thể. Nếu thiếu Whisper, cài hoặc sửa đường dẫn rồi tiếp tục lô hiện tại. Khi Gemini tạm hết hạn mức, giữ Studio mở để ứng dụng tự chờ có giới hạn. Sau khi dừng, đóng ứng dụng hoặc hết số lần thử, mở đúng lô và tiếp tục. Tránh tạo lô mới hoặc ép chạy lại nếu muốn dùng kết quả đã lưu.
6. Kiểm tra trạng thái từng tập và tệp mới trong thư mục xuất. Trước khi đăng, xem lại nội dung, nguồn hình, nhạc, thoại và quyền sử dụng. 16:9 hay ngưỡng 60% không chứng minh quyền đăng YouTube.

## Kiểm thử qua Command Prompt

Đứng tại thư mục chứa CHAY_STUDIO.bat. Sửa đường dẫn cho đúng tệp. Phụ đề SRT nếu có cần đặt cùng tên và cùng thư mục phim.

```bat
.venv\Scripts\python.exe tools\kiem_thu_tru_tien_windows.py "D:\Phim\Tru Tiên Tập 102  Vietsub.mp4" --smoke-test --out "D:\ReviewTest\Smoke"
.venv\Scripts\python.exe tools\kiem_thu_tru_tien_windows.py "D:\Phim\Tru Tiên Tập 102  Vietsub.mp4" --run-pipeline --cut-head 00:00 --cut-tail 00:00 --out "D:\ReviewTest\Full"
```

- Lệnh thứ nhất kiểm tra thành phần. Lệnh thứ hai nhập video vào lô và chạy bộ điều phối đến bước 8. Muốn sao chép cấu hình giao diện đã lưu, nối `--from-batch ID_LO`. Nếu dùng cấu hình mặc định và đã kiểm tra dự án miễn phí, có quyền gửi dữ liệu, có thể thêm `--allow-free-gemini`. Cần có khóa trong môi trường chạy. Không xác nhận khi chưa rõ phí.
- Để tiếp tục lô của công cụ, giữ đúng phim và hai mốc, dùng `--resume ID_LO` với batch_id trong báo cáo JSON của lần đầu, bỏ `--from-batch`. Không dùng chung với `--settings`. Không chia sẻ báo cáo chứa dữ liệu riêng.
- Chỉ nhận kết quả khi JSON có `production_pass=true`, tệp đầu ra mới có hình, tiếng, đúng thời lượng và giải mã được. Nếu có lỗi, xem `failure`, `steps`, `checkpoint`, `attempt_history` và `phase_times_s`. Dùng TEST_REPORT.md để phân biệt kiểm tra thành phần và nghiệm thu phim thật.
