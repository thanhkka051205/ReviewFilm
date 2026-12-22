# Auto Review Studio 7.30 — Review theo tập, mùa và trọn bộ

Nền: FULL v7.29 + Hotfix v7.29 Auto. Không đổi API key, giọng đã chọn hay dữ liệu dự án tập lẻ khi tổng hợp. Giữ giới hạn Gemini tối đa 3.6, bộ lọc chi phí, TTS theo đoạn và preset Mẫu review anime TikTok (không ép 3:29).

## Cập nhật

1. Tắt Studio và CMD. Sao lưu thư mục hiện tại.
2. PATCH dành cho v7.29 hoặc v7.29 đã áp dụng Hotfix Auto. Giải nén phẳng vào thư mục gốc tool, chọn ghi đè. Không giải nén vào thư mục con. FULL là bản đầy đủ cho thư mục mới.
3. Giữ `.env`, `.venv`, `du_an`, model, phim nguồn, phụ đề và cache. Không cần cài lại TTS vì không thêm dependency.
4. Chạy `test_studio.bat` (tùy chọn), mở `CHAY_STUDIO.bat`, nhấn Ctrl+F5. Header/backend phải là 7.30.

## Chọn chế độ (tối đa 20 tập một lượt)

- Review từng tập riêng: mỗi tập là một dự án và một bản review độc lập. Có thể chạy nhiều tập đồng thời trong giới hạn hiện có.
- Review nối tiếp nhiều tập: xử lý tuần tự, kế thừa tóm tắt, tên và ngữ cảnh từ tập trước. Xuất từng MP4/SRT riêng và `Kich_ban_noi_tiep.txt` ở dự án tập đầu. Không ghép MP4.
- Review cả mùa (Season 1/2/3): nạp đúng các tập của mùa muốn kể; nhập tên bản tổng hợp (ví dụ Frieren - Season 1), chọn thứ tự, preset anime và Đọc hình AI. Tool phân tích dẫn chứng của toàn bộ danh sách, chọn tuyến sự kiện chung, rồi viết và dựng các vùng đã chọn. Không viết đầy đủ recap từng tập trước khi chọn.
- Review trọn bộ nhiều mùa: dùng cùng bộ tổng hợp xuyên tập nhưng phạm vi là những mùa/tập bạn đã nạp. Đặt tên S01E01, S01E02, S02E01... hoặc chọn thứ tự danh sách đã thêm. Không tự suy đoán các tập/mùa còn thiếu. Giới hạn 20 tập/lượt vẫn áp dụng, không phải xử lý vô hạn toàn bộ series.
- Ghép bộ cũ: giữ chức năng nối các bản review từng tập như v7.29.

**Chỉ viết kịch bản theo chế độ đã chọn**: không tạo giọng/MP4. Với chế độ từng tập, xuất lời riêng từng tập; nối tiếp/ghép bộ cũ có TXT chung. Mùa/trọn bộ có TXT tổng hợp và kế hoạch lựa chọn. **Chạy tự động**: tạo giọng và xuất MP4/SRT. Mùa/trọn bộ không cần duyệt từng cảnh, xuất bản nháp chưa xác minh độc lập, vẫn dừng khi thiếu hình hợp lệ hoặc WAV lỗi. Không hỗ trợ bản thu ngoài dùng chung nhiều tập.

## Thứ tự và thời lượng

Chọn Theo tên (sắp số tự nhiên) hoặc Theo thứ tự danh sách đã thêm. Với tên không nhất quán, cần tự chọn đúng thứ tự. Không nhận diện mùa/tập từ nội dung phim một cách chắc chắn. Ở chế độ tổng hợp, thời lượng Auto do lời kể/TTS quyết định; thời lượng nhập tay là mục tiêu mềm tổng video, không ép giọng hoặc chèn hình vô căn cứ. Không ép bằng 3:29 hoặc chia đều số phút cho các tập.

## Luồng tổng hợp mới

1. Đọc hình, SRT/thoại từng nguồn, nhóm vùng sự kiện và giữ đồng hồ nguồn riêng. Tái sử dụng cache phù hợp. Không gọi bước viết đầy đủ kịch bản tập lẻ ở giai đoạn này.
2. AI chọn ứng viên có trích dẫn, tối đa 6/12 vùng mỗi nhóm, sau đó giữ tối đa 18 ứng viên/tập để giới hạn yêu cầu. AI nhận danh sách ứng viên toàn bộ tập trước khi chọn tuyến. Có thể bỏ tập/vùng không đóng góp; thuật toán này có thể bỏ sót tình tiết quan trọng, cần đối chiếu thành phẩm. Mã E01:C1 và E02:C1 khác nhau, kể theo thứ tự nguồn. Tóm tắt tuyến chỉ hỗ trợ ngữ cảnh, không phải bằng chứng mới.
3. Viết lời cho sự kiện đã chọn với dẫn chứng thoại/hình nguyên bản, nối phần trước và tên đã có căn cứ. Chỉ một hook đầu, một điểm kết; không tự xác minh nội dung hay gán người nói. Tạo TTS theo đoạn, ghép hình trong chính vùng đã gán, kiểm tra kỹ thuật như v7.29.
4. Dựng các phần đã chọn của từng nguồn (không dựng các tập không được chọn), ghép thành một MP4 và SRT cộng dồn từ thời lượng video thật. Bảng dựng ghi mã tập đúng thứ tự ban đầu, kể cả khi bỏ tập giữa. Bản dịch chỉ ghép nếu đủ mọi phần. Nếu chọn nhạc nền, nhạc có thể bắt đầu lại ở ranh giới giữa các phần nguồn; chưa có một đường nhạc xuyên tập riêng. Chưa tự chèn tiếng nhân vật gốc.

## Tệp kết quả và tiếp tục

Mở dự án tập đầu theo thứ tự đã chọn, mục kết quả Trọn bộ. Các tệp nằm riêng trong `du_an/<id tập đầu>/tong_hop730/<mã lượt>/`:

- `Kich_ban_tong_hop.txt`, `Thong_tin_tong_hop.txt`, `Tong_hop.zip` (gói chứa kế hoạch `ke_hoach730.json` ghi nguồn/tập/mốc lựa chọn; không chứa API key).
- Nếu chạy tự động: `Tong_hop_mua_nhap.mp4` hoặc `Tong_hop_tron_bo_nhap.mp4`, SRT, TXT lời đọc, CSV bảng dựng và báo cáo kiểm tra. Các WAV/timeline riêng của phần tổng hợp nằm dưới thư mục đó; không thay kịch bản hoặc timeline tập lẻ.

Khi gặp lỗi hoặc dừng, mở dự án tập đầu, chọn Tiếp tục cả lượt; giữ đúng thiết lập/nguồn để dùng lại catalog, yêu cầu AI đã xác thực cấu trúc và WAV hợp lệ nếu có. Nếu thay nguồn/SRT hoặc giọng/thiết lập, dữ liệu không khớp sẽ được xử lý lại. Tiếp tục vẫn cần API key/gói đúng và xác nhận Free Tier như v7.29. Trạng thái tổng hợp và khôi phục riêng của từng tập không ghi đè nhau. Nếu đã chỉ viết, chạy Auto với đúng danh sách/tên/thời lượng để tận dụng cache lời và kế hoạch (lượt mới có thư mục riêng).

## Kiểm thử và giới hạn

239 mục trong lượt chạy toàn bộ: 235 đạt, 4 skip (3 cần SDK google-genai, 1 module clone CPU cũ), 0 failure/error. 7 test mới đạt, gồm 3 nguồn giả lập có cùng mã cảnh, chỉ chọn tập 1 và 3, dựng thật bằng FFmpeg và ghép SRT đúng 2 giây đầu của phần 2; giữ nguyên kịch bản tập lẻ. Kiểm tra tiếp tục sau lỗi AI giữ catalog và trạng thái tập lẻ, chỉ viết không TTS, nối tiếp không ghép MP4. Dữ liệu AI và TTS giả lập (âm thanh kiểm thử), không phải review thật. Kiểm tra import Python và cú pháp JavaScript. Chưa chạy AI/TTS thật xuyên nhiều tập, chưa thử UI trình duyệt/Windows bản này, chưa có đủ phim cả mùa để chấm nội dung hoặc đo thời gian thực. Không cam kết tốc độ, chất lượng ngữ nghĩa hoặc giọng 100%. Xem `KIEM_THU_7_30.log`.
