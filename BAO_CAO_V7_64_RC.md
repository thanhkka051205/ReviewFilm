# Auto Review Studio 7.64 RC • Bản thử nghiệm tích hợp

Nền: Full v7.63 đã bàn giao, SHA-256
`64030db460abae205cc0118804375870077a87892b6233aab1e3a290dcd20dec`.
Patch v7.63 trước đó đã được đối chiếu byte với các tệp tương ứng trong Full.
Không dùng bản này để thay v7.63 đang chạy; thử bản sao riêng trước.

## Đã tích hợp

| Khu vực | Thay đổi trong RC |
|---|---|
| Cổng nghiêm ngặt | Báo cáo rỗng không đạt. Lô Anime YouTube Full hoặc bật chặn nghiêm ngặt kiểm tra lại cổng ở cache/resume. QC khác PASS không được đóng gói MP4. Bản render nghiêm ngặt ở staging; báo cáo chặn có thể giữ lại riêng. |
| Bước 1 | Bảo toàn phụ đề gốc; chống đổi phủ định, số và thuật ngữ đã khóa. Có checkpoint cue; 429 không chia request. Chỉ đối chiếu chéo khi có track hình/chữ và thoại độc lập khớp dấu vết nguồn hoặc xác nhận thủ công hiện tại. Không tự bật Ollama. |
| Bước 4 | Lập Story Map và kế hoạch giây trước chọn cảnh ở Anime YouTube Full. Reviewer phải đủ trường, theo dõi phạm vi; sửa lời và tham chiếu xong thì đánh giá lại. Kiểm tra SCRIPT_GATE trước TTS; thay lời/mốc sau review làm cổng mất hiệu lực. |
| Bước 5–6 | Có đường Whisper cục bộ để nghe lại WAV và đo tốc độ; chỉ thử tạo lại WAV bị xác định sai. Sau khi có mốc từ, cue hiển thị có thể chia riêng khỏi đoạn giọng. Ngắt dòng không được tính là sửa CPS. Chặn dấu hiệu chồng thời gian trong mix. |
| Bước 7–8 | Nút tự kiểm tra/xuất trong chế độ nghiêm ngặt, tái kiểm cổng trên dữ liệu mới, ghi nguyên nhân thiếu. Kiểm SRT thành phẩm, đồng hồ hai luồng từ FFprobe, QC giải mã và kiểm tra giọng đầu ra khi có thuyết minh. Giữ cân âm tùy chọn và ngắt dòng v7.63. |
| Gemini | Auto tra danh sách theo khóa; không tự chọn model không rõ giá. Khóa Free Tier phải được người dùng xác nhận; trả phí cần xác nhận rõ. Lựa chọn cụ thể không tự chuyển sang model khác. Hiện model trả lời; danh sách không tự chứng minh khả năng ảnh/video/structured output. |

## Chưa đạt nghiệm thu

- Chưa chạy hết FastAPI và bộ batch trên môi trường hiện tại do thiếu thư viện ứng dụng (OpenCV, SoundFile; Python mặc định cũng thiếu Requests). Chưa chạy Windows 3.14, khóa Gemini thật, clone Whisper/VieNeu thật hoặc một tập phim thực qua đến bước 8.
- Kết quả kiểm tra từ/đồng hồ WAV không xác nhận chính xác từng âm vị cuối. Kiểm tra hình có mốc trên từng đoạn khi bật bộ kiểm hình, không chứng minh đúng mọi khung hình.
- Chưa có bộ tự sửa toàn cục có thể quay lại **mọi** công đoạn khi phát hiện lỗi, chưa triển khai lựa chọn nhiều góc hình theo bằng chứng xuyên suốt hoặc rút lời tự động cho mọi cue quá nhanh. Không đủ bằng chứng thì dừng; không gắn nhãn đã sửa.
- Chưa xác minh xuất cả lô nhiều file theo một giao dịch công bố duy nhất. Hãy chạy lô hai tập nhỏ trên bản sao: một tập hợp lệ, một tập cố tình thiếu dữ liệu; kiểm cả lần đầu lẫn lần chạy lại. Chưa khuyến nghị ghi đè dự án đang dùng.

## Kiểm thử đã chạy

39 bài có kết quả đạt trên Linux Python 3.12, gồm đủ 8 bài v7.63 và 11 bài
RC mới. Có kiểm tra SRT qua serializer, chống đảo nghĩa qua luồng chuẩn hóa với
Gemini giả lập, một lượt 429, Reviewer nội dung đã đổi, thời lượng theo Story Map,
khóa xuất NOT_CHECKED và FFmpeg/FFprobe thật trên MP4/AAC tổng hợp. Hai nhóm/ca
phụ thuộc OpenCV hoặc SoundFile không nạp được; không tính là PASS.
Cú pháp Python/JS đã được kiểm tra. Không gọi API Gemini thật, không phát sinh phí.

Giải nén Full RC vào thư mục riêng. Patch RC chỉ áp dụng lên bản sao sạch v7.63.
