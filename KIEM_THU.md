# Kết quả kiểm tra Review Studio 6.1 CPU

## Cấu hình và phạm vi

Ngày 14/12/2026. Máy thử Linux, AMD EPYC 9V74 trong môi trường 9 CPU ảo. PyTorch và torchaudio 2.10.0+cpu, Transformers 5.6.2, OmniVoice 0.2.1, trọng số k2-fsa/OmniVoice đã có trên ổ đĩa. Hai chế độ tăng tốc nhận BF16 trên máy này. Chưa chạy trên laptop MSI Windows của bạn.

Giọng tham chiếu lấy 4,747 giây đầu của bản VAIS tổng hợp trong Mau_172, kèm đúng lời hai câu đó. Tốc độ đọc đặt ở 1,08×. Chưa có giọng cá nhân của bạn để đo độ tương đồng.

## Nút đo tốc độ trên bản đóng gói

| Cấu hình | Thời gian tổng hợp | Lời tạo được | Giây xử lý cho một giây lời |
|---|---:|---:|---:|
| Nhanh, 8 bước, 8 luồng | 7,87 giây | 7,39 giây | 1,06 |
| Turbo, 6 bước, 8 luồng | 5,94 giây | 7,40 giây | 0,80 |

Thời gian trên tính tổng hợp hai câu, ghi và đọc lại WAV, tách riêng thời gian chuẩn bị model và giọng. Phép tính bỏ qua 0,2 giây nghỉ chèn giữa hai câu. Lượt đo ngắn, sau khi đã nạp model. Kết quả thay đổi theo tải CPU, độ dài mẫu và từng câu. Có thể nghe hai mẫu trong Mau_clone_CPU.

Ở lượt thử trước với cùng hai câu, cùng 6 luồng và cùng tốc độ đầu vào, chế độ Tiêu chuẩn FP32 12 bước cần 29,22 giây, Nhanh cần 9,41 giây và Turbo cần 7,31 giây. Độ dài âm thanh tương ứng là 5,48, 7,32 và 7,33 giây. Nhanh và Turbo chừa thêm thời gian cho âm tiết tiếng Việt nếu mẫu quá nhanh. Kiểm tra ngược bằng Whisper trên các lần thử trước cho thấy Turbo có thể cho ra chữ khác. Whisper cũng có thể nghe nhầm, đặc biệt là tên riêng. Nên nghe lại bản thu. Đã loại cấu hình thử nghiệm INT8 do sai lệch lớn khi nhận dạng lại.

## Lượt dựng thử 720p với tập 172

Nguồn là video review tập 172 dài 538,116 giây, cùng bảng dựng 67 cảnh có sẵn. Dùng 720p 30 hình/giây, H.264 trên CPU và AAC, tắt âm thanh gốc và không trộn nhạc. Chưa đo phân tích một tập gốc 23 phút, tạo mới kịch bản hoặc tải model lần đầu.

- Lượt dài trước khi khôi phục môi trường dùng Turbo, 8 luồng. Nhật ký từ lúc nhập bảng tới lúc xong khoảng 9 phút 07 giây. Có 154 câu và kết quả là bản nháp dài 490,90 giây. Quá trình gồm hai lượt. Lượt đầu thu xong nhưng gặp mốc hình quá ngắn ở dòng 21. Sau khi sửa, Studio dùng lại 154 câu đã thu và căn lại riêng các dòng 21, 22, 41, 67. Khâu tạo lại timeline mất 1,04 giây và xuất MP4 mất 46,86 giây. Mốc 9 phút 07 giây được tính từ nhật ký, không phải số đo một lượt liền mạch tính từ phim gốc.
- Tệp dài tạm thời không còn sau khi môi trường được dọn. Chưa đối chiếu lại từng mục của SRT dài. Đã khôi phục thay đổi trên đúng mã V6 và chạy lại riêng cả bốn dòng từng vượt mốc từ đầu, với âm thanh mới, không dùng lại bộ nhớ đệm. Bản này căn nhịp từng dòng từ 1,025× đến 1,058× theo số đo thực tế.
- Lượt kiểm tra bốn dòng mất 45,93 giây gồm tải tệp vào ứng dụng, nhập bảng, nạp model có sẵn trên đĩa, tạo giọng, dựng và xuất. FFprobe đo được 767 khung hình, luồng hình 25,566667 giây và luồng tiếng 25,573 giây. Hai luồng bắt đầu tại 0, chênh cuối khoảng 6,3 mili giây. Cả 9 mục SRT theo đúng thứ tự, không chồng thời gian và khớp đủ 106 từ tách bằng khoảng trắng trong lời đã nhập. SRT cuối kết thúc tại 25,495 giây. Chưa có căn cứ để xác nhận mọi âm đều phát đúng.
- Lượt lặp lại không gọi model và thu riêng một câu đã hoạt động trên dự án này. Khâu thu lại một câu mất khoảng 6,1 giây.

## Kiểm tra ứng dụng sau khi khôi phục

- 94/94 bài đạt trên từng bản Python 3.12 và 3.14, có cả bốn nhóm kiểm tra cũ. Biên dịch các tệp nguồn và kiểm thử với SyntaxWarning là lỗi. Kiểm tra cú pháp JavaScript.
- 3/3 phép thử PyTorch bổ sung với Qwen3 nhỏ đạt. Đã kiểm tra việc bỏ phần đệm, cách ly hai nhánh tính toán, giữ nguyên kết quả khi mặt nạ không phù hợp và tháo bộ kiểm tra khi hủy.
- Chromium kiểm tra mục giọng cá nhân ở chiều rộng 320, 390, 768 và 1280 pixel, không tràn ngang. Phần giao diện tính thời gian dùng phản hồi kiểm thử. API đo giọng được chạy riêng với model thật. Chưa thử thiết bị Android thật.
- Các bài kiểm thử dịch vụ trả phí sử dụng phản hồi mô phỏng. Chưa thử lại trực tiếp bằng khóa riêng của bạn.

---

## Báo cáo lịch sử của bản V6 trước nâng cấp

# Kết quả kiểm tra Review Studio 6

Ngày 14/12/2026. Bản này phát triển trên mã V5 fixed và sử dụng hai bộ hướng dẫn V2, bảng dựng tập 172 và mẫu anime đã gửi.

## Đã chạy

| Phần kiểm tra | Kết quả |
|---|---|
| Biên dịch Python, coi SyntaxWarning là lỗi | Đạt trên Python 3.12.16 và 3.14.10 |
| Bốn nhóm test_api_models, test_studio4, test_review_duration, test_clip_rules | 37/37 đạt |
| Toàn bộ bộ kiểm thử sau giải nén | 83/83 đạt trên từng phiên bản Python, đã tính 37 bài ở trên |
| Phụ thuộc chính cho Windows x64, Python 3.14 | Trình giải phụ thuộc tìm được 94 gói có bản cài nhị phân hoặc gói Python dùng chung. Chưa chạy Windows |
| Màn hình Chromium | 320, 390, 768, 900 và 1280 px, kiểm tra bốn trang, không tràn ngang |
| Giao diện | Đã thử lưu, mở lại, xóa dự án thử, nhập bảng JSON, nghe thử, tạo timeline, xem trước, đổi câu, cắt riêng, xuất MP4/SRT và tải ZIP |
| API cục bộ | Qwen2.5 0.5B Instruct qua giao thức tương thích OpenAI trả đúng trường JSON kiểm tra và trích tên trong một câu ngắn |
| Edge Nam Minh | Một yêu cầu thực tế gồm 4 câu tiếng Việt. Đủ bốn phần sau khi phân tách, 23 mốc từ, 8,93 giây tiếng, lần gọi và xử lý mất 14,91 giây |
| Piper VAIS | Đã tạo mẫu thật và đọc toàn bộ lời của bảng 172 bằng CPU |

## Lần chạy 720p với tập 172

Nguồn là video review 172 do người dùng cung cấp dài khoảng 538 giây. Chạy thử qua API FastAPI trên Linux bằng Python 3.14.10, Piper VAIS tốc độ 1,18×, khung ngang 1280 × 720, 30 hình/giây, mã hóa H.264 bằng CPU, tắt âm gốc, tắt nhạc và không cắt hình. Dùng mốc nội dung từ giây 4 đến giây 529 của bản review.

| Phép đo | Kết quả |
|---|---|
| Nhập bảng dựng JSON có sẵn | 67 dòng, 0,53 giây |
| Tạo giọng và timeline | 154 đoạn, 30,23 giây |
| Dựng hình, ghép, kiểm tra và đóng gói | 45,08 giây |
| Tổng từ lúc nhập video, gồm thời gian ứng dụng kiểm tra trạng thái | 77,07 giây |
| MP4 | 12.342 khung hình, luồng hình 411,400 giây, luồng tiếng 411,396 giây. Hai luồng cùng bắt đầu ở 0 |
| Đối chiếu | 154 khoảng cắt nằm trong 67 mốc nguồn, không chồng nhau. 154 mục SRT không chồng thời gian. Dòng cuối kết thúc ở 411,317 giây |
| Lời | TXT, SRT và voiceover của bảng JSON khớp chữ sau khi chuẩn hóa khoảng trắng |
| Bản 360p đối chiếu trước khi sửa độ trễ ghép | 68,53 giây tổng thời gian xử lý trên Python 3.12 |

Thời gian trên không bao gồm cài đặt, tải giọng, nhận dạng thoại hay AI tạo mới kịch bản. Máy khác, dịch vụ khác hoặc phim dài có thể mất nhiều thời gian hơn. Khoảng cách 4 mili giây là chênh lệch thời lượng hai luồng cuối. Nó không đo độ khớp hành động với từng chữ. SRT theo câu hoặc cụm. Cần nghe lại tên riêng và duyệt hình, nhất là những dòng đánh dấu thay hình. Thư mục Mau_172 chứa âm thanh trích nguyên luồng AAC của lần xuất 720p cùng lời và phụ đề. Phim nguồn và MP4 thử không nằm trong ZIP.

## Thử tái hiện lỗi

- Đưa bản nháp tập 170 dài khoảng 40,8 giây qua quy trình tự động. Dùng dịch vụ thử trên chính máy kiểm tra để cố ý trả thiếu cảnh 2, sau đó trả HTTP 504 ở lần viết nhóm 6 cảnh. Ứng dụng chỉ gửi lại cảnh 2, sau đó tách phần viết thành nhóm 1–3 và 4–6. VAIS và FFmpeg tạo thật 6 đoạn cùng MP4 và SRT. Dữ liệu mô phỏng chỉ để kiểm tra xử lý lỗi.
- Khi mất kết nối liên tục và chưa có thoại, ứng dụng giữ bản trước, hiện đúng giai đoạn. Thử nút Tiếp tục viết bằng Chromium với phản hồi mô phỏng, nhận lại đủ 7 đoạn của video kiểm thử.
- Đã thử phản hồi thiếu mã, sai mốc, dùng nhầm bằng chứng của cảnh khác, mâu thuẫn chữ trên hình, sai tập, hết hạn mức, đổi giọng và bấm Dừng. Mô phỏng sự cố GPU để kiểm tra chuyển sang CPU.
- Tiêu đề và liên kết YouTube chỉ làm tham chiếu. Không lấy được hình phát hoặc bản chép lời từ trình phát. Quy tắc anime lấy từ tư liệu V2 đã gửi. Không dùng chuyện của tập 172 cho tập 170.

## Giới hạn

Chưa chạy trực tiếp trên Windows, thiết bị Android, GPU của máy MSI hay OmniVoice CUDA. Chưa có khóa để gọi trực tiếp Gemini, OpenAI, Azure và ElevenLabs. Các tình huống dịch vụ trả phí dùng phản hồi thử. Không xác nhận mọi mã model đều có trên mọi tài khoản. Chưa đối chiếu thủ công toàn bộ cốt truyện tập 170 với phim gốc. Bản nháp có lời dẫn cũ không thay thế nguồn đầy đủ.

Trên Windows, dùng test_studio.bat để kiểm tra mã. Trong giao diện, dùng Kiểm tra kết nối và Tạo mẫu mới để thử đúng dịch vụ cùng giọng đang chọn.
