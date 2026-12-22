# Auto Review Studio 7.74 R9 · Báo cáo kiểm thử ngày 21/12/2026

**Trạng thái bàn giao là bản thử nghiệm. Chưa đạt nghiệm thu 1–8 với phim thật.** Đã chạy lệnh sản xuất trên tệp Tru Tiên 102. Lần chạy bị chặn ở bước 2 do thiếu bộ nhận dạng giọng nói. Không có MP4 review hoàn chỉnh từ tập này. Bằng chứng định lượng nằm trong KET_QUA_R9.json.

## 1. Nguồn, môi trường và kết quả hồi quy

- Đã kiểm CRC của FINAL R8 FULL và R8 SAVE FIX. SHA-256 R8 FULL là `16221618e6fdee1f204c0a14f51d2f39961f59261777f3d33052401e065d781c`. SHA-256 SAVE FIX là `df99dfa96e0cadc12ee0fa7008713a6464158900346adae4f8a87ecbd9c06360`.
- Thử trên Debian 13, Python 3.12.16, FFmpeg và FFprobe 7.1.6, CPU. Đã dùng OpenCV, PySceneDetect, OCR, VAD và trình duyệt chạy giao diện cục bộ. Không có Windows WebView2, RX 6550M hoặc thiết bị AMD AMF, khóa Gemini thật, whisper-cli hay bộ trọng số phù hợp để nhận dạng và tạo giọng Việt thật. Không dùng dịch vụ trả phí.
- Các lệnh dưới đây chạy tại thư mục dự án với thư mục gốc và tests trong PYTHONPATH, OMP_NUM_THREADS=1. Các bài dùng chung lớp kiểm thử có thể được unittest phát hiện nhiều lần. Mỗi dòng là kết quả của một lần chạy riêng, không cộng các dòng.

```text
python -m unittest discover -s tests -p "test_*774.py"
python -m unittest discover -s tests
```

| Phạm vi | Phát hiện | PASS | FAIL | ERROR | Bỏ qua | Giây |
|---|---:|---:|---:|---:|---:|---:|
| R8 · 7.74 | 159 | 122 | 28 | 9 | 0 | 9.053 |
| R9 · 7.74 | 165 | 165 | 0 | 0 | 0 | 14.474 |
| R8 · toàn thư mục | 1044 | 907 | 76 | 58 | 3 | 186.449 |
| R9 · toàn thư mục | 1050 | 992 | 25 | 30 | 3 | 187.558 |

Trong nhóm 7.74, đã chạy lại 159/159 trước khi thêm sáu ca mới. Các ca mới kiểm tra biên cắt, ngoại lệ trong lô, cache TTS, checkpoint, kiểm tra tình tiết và giải mã VFR. Một lần rà lại sau đó bắt thêm lỗi từ phản hồi trùng mã và ngữ cảnh thiếu biến của bài kiểm tra bước 2. Đã sửa rồi chạy lại toàn nhóm.

**Toàn thư mục vẫn có 55 mục FAIL hoặc ERROR, trong đó 0 tên không có trong danh sách lỗi ban đầu.** TEST_OPEN_R9.txt liệt kê từng tên. Có kiểm thử cũ gọi Ollama đã ngừng hỗ trợ, yêu cầu nhiều chuỗi phiên bản khác nhau, kỳ vọng bộ định tuyến model và cấu hình cũ, kiểm tra xuất khi chưa xác nhận hai mốc và các tệp kiểm thử ứng dụng bóng đá phụ thuộc gói backend thiếu trong R8. Một số ca cũ liên quan soát phụ đề, lựa chọn model, sửa câu và xuất lô vẫn cần điều tra. Không coi toàn bộ lỗi là lỗi môi trường. Không xóa các bài này để có kết quả xanh.

## 2. Tru Tiên Tập 102  Vietsub.mp4

SHA-256 của phim là `283f132ed90a0edecb0adae703eff5b2d3761af880c82f32c79f16b40c5d166b`. Dòng hình 1352 × 576, 30 hình/giây, tổng 13.779 hình. Container dài 459,314 giây. Thời lượng hình dùng tính mốc là 459,300 giây, từ PTS 0 đến khung cuối 459,266667 giây.

**Mốc được chọn cho lần thử** là bỏ đầu 00:00 và bỏ đuôi 00:00 qua CLI. Giữ [00:00,000 – 07:39,300), tối thiểu 04:35,580. Đây là lựa chọn bảo toàn phim của người kiểm thử. Chưa có gợi ý AI được xác nhận. Đầu có thẻ tiêu đề rồi khung tối, cuối vẫn có hình. Không suy diễn phần trước câu OCR đầu tiên là trailer.

| Công đoạn | Thời gian chạy mới | Tiếp tục lô | Kết quả trên phim |
|---|---:|---:|---|
| 1A · nhận phụ đề | 40,770 s | 0,018 s | OCR 81 câu, câu đầu ở 02:47,500. Lần sau dùng lại kết quả. |
| 1B · kỹ thuật | 0,027 s | 0,009 s | Đã nhận diện tiếng Việt. Chưa xác minh ngữ nghĩa và độ đầy đủ. |
| 2 · kiểm tra vùng giữ và khoảng thiếu | 3,889 s | 2,592 s | Bị chặn. VAD phát hiện vùng cần xác minh trong 0–167,5 giây. Thiếu Whisper Vulkan và model CPU dự phòng. |
| 3–8 | Chưa chạy trong lô | Chưa chạy | Không có thành phẩm để đo độ dài, độ phủ, đồng bộ, lời kể hay tỷ lệ hình gốc. |
| Tổng thời gian thực của lệnh | 46,944 s | 3,963 s | Hai lần đều trả production_pass=false. |

Lệnh dùng cho lần chạy mới, đường dẫn tính từ cây mã thử nghiệm, với tệp đặt ngoài dự án.

```text
python tools/kiem_thu_tru_tien_windows.py "../inputs/Tru Tiên Tập 102  Vietsub.mp4" --run-pipeline --cut-head 00:00 --cut-tail 00:00 --out ../real
```

- Lỗi cụ thể là `whisper_not_installed`. Bộ xử lý không coi lỗi này là phim không có lời thoại. Trên máy có cấu hình sẵn, kiểm tra các biến REVIEW_VULKAN_EXE và REVIEW_VULKAN_MODEL trong .env.example. Có thể cài model CPU dự phòng theo HUONG_DAN_R9.md.
- Tình huống cũ có 47 câu từ 03:59 được thử với dữ liệu dựng riêng. Phim này cho kết quả khác. 81 câu OCR vẫn có khả năng sai dấu và thiếu thoại. Chưa có căn cứ xác định chính xác những tình tiết nào thiếu vì chưa sinh kịch bản.
- Kiểm tra thành phần riêng trên toàn nguồn cho 254 cảnh PySceneDetect trong 31,53 giây. Thử nhóm 18 vùng, 54 khung, 6 bảng mất 35,27 giây gồm phát hiện cảnh. Một lần gọi riêng bộ phân tích của ứng dụng cho 200 khoảng ứng viên, 17 nhóm, 10 sự kiện sau gộp trong 58,43 giây. Các con số thuộc cách nhóm khác nhau. Không ghi các lần chạy riêng này là bước 3 đạt trong lô.
- Thử encoder ngắn trên nguồn thật dùng libx264, tệp 6 giây có hình, tiếng, 16:9. Đây chỉ là kiểm tra thành phần.

## 3. Kiểm tra mốc cắt trên phim thật

Đã giải mã tuần tự 13.779 khung, lấy kênh độ sáng thu nhỏ 96 × 54 và so SHA-256 từng khung với lần giải mã riêng qua decode_bounds. Hai ca dưới đây chỉ kiểm chứng phép cắt, **không phải mốc đề nghị cho phim**.

| Bỏ đầu | Bỏ đuôi | Khung đầu giữ (giây) | Khung cuối giữ (giây) | Số khung khớp đúng thứ tự |
|---:|---:|---:|---:|---:|
| 90 s | 120 s | 90,000000 | 339,266667 | 7.479 / 7.479 |
| 1,735 s | 2,067 s | 1,766667 | 457,200000 | 13.664 / 13.664 |

Ca VFR tổng hợp có mốc bắt đầu khác 0 và âm thanh dài hơn hình. Trong [1,05 – 2,10) giữ đúng các hình 14–20, kiểm thêm tín hiệu 440 Hz. Trên giao diện cục bộ đã thử 90/120 giây, thấy còn 04:09,300 và tối thiểu 02:29,580. Sau đó lưu 0/0, áp preset Anime YouTube và tải lại. Hai số 0 vẫn hiện và Nhanh vẫn tắt. Chưa kiểm chứng mọi thao tác chuột trên WebView2 và mọi định dạng video.

## 4. Phân biệt tích hợp và dịch vụ thật

- Có chạy bộ điều phối 1–8 trên video kiểm thử tổng hợp 9 giây cả luồng thường và nhanh. Luồng thường qua CLI, phụ đề thử, giả lập Gemini và kiểm tra ASR, dùng tín hiệu thay giọng. FFmpeg thật tạo H.264/AAC 16:9 dài 6 giây, giải mã được, tổng 16,664 giây. Các thời gian riêng nằm trong simulated_services. Không sử dụng kết quả này làm bằng chứng chất lượng review hoặc tốc độ trên AMD.
- Kiểm tra cache qua synthesize_script_audio với bộ phát WAV giả lập. Chèn X giữa A và B trong ABC chỉ gọi thêm X, kiểm tra lại thứ tự qua mã băm. Thử tệp hỏng, im lặng, thay tốc độ và đổi nội dung tham chiếu. Chưa đo thời gian TTS giọng thật.
- Dùng phản hồi giả lập để kiểm tra HTTP 400, 429, 503, timeout, chờ có giới hạn và tiếp tục. Xác minh bằng chứng tình tiết hết hiệu lực nếu đổi chủ thể hoặc phủ định câu dù thời lượng vẫn đủ. Chưa xác minh hạn mức, năng lực từng model và căn cứ ngữ nghĩa của Gemini trên phim thật.
- Cần nghiệm thu tiếp trên máy đích với Whisper, giọng offline, dự án Gemini miễn phí và quyền gửi dữ liệu. Đối chiếu các cảnh bị nghi sai, phụ đề, tên nhân vật, thiếu tình tiết, độ khớp lời–hình, trùng cảnh, mức 60%, hình 16:9, âm thanh và tệp mới sau bước 8. Chưa đo mục tiêu 10–15 phút cho tập dài 23–28 phút. Chưa có hồ sơ quyền đăng hình, nhạc hoặc lời thoại. Không xác nhận an toàn bản quyền.
