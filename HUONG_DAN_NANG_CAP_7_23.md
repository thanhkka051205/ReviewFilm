# Auto Review Studio 7.23 CIT — Mẫu review anime TikTok

## Cập nhật

Tắt Studio và CMD. Sao lưu thư mục cài đặt. Giải nén PATCH 7.23 trực tiếp vào thư mục v7.22 (ví dụ `D:\auto_movie_review`), chọn ghi đè. Không xóa `.env`, `.venv`, `du_an`, `_ai_cache`, phim, SRT, kịch bản hoặc WAV. Chạy `CHAY_STUDIO.bat` rồi Ctrl+F5. Kiểm tra chữ Studio 7.23. Chạy `test_studio.bat` nếu muốn kiểm tra cài đặt. FULL 7.23 dùng để cài riêng, không cần nếu dùng PATCH đúng nền 7.22. Bản PATCH không chứa dữ liệu dự án hay API key.

## Preset

Tên mới: **Mẫu review anime TikTok**. Giữ mã `lucia_story_v1` để tương thích dự án cũ. 3:29 chỉ là độ dài clip tham chiếu; chế độ mặc định khi chọn lại preset là Auto, theo WAV thực, không có mục tiêu 209 giây. Có thể đặt thời lượng riêng bằng tay nếu thực sự muốn. Tỉ lệ mặc định 16:9, 30 fps, tốc độ hình nguồn 1.0x; người dùng được đổi tỉ lệ, độ phân giải, giọng và phụ đề. Giữ 14 thể loại và các quy tắc bằng chứng của v7.22. Không ép tất cả cảnh dài bằng nhau. Lời mở ưu tiên biến cố được chứng minh trong đoạn đầu; không tự đảo thứ tự truyện hoặc dùng hình ngoài cảnh gán.

## Hình ảnh

Thêm `content_frame.py`. Lấy mẫu 24 khung phân bố theo phim, tìm vùng hình có hoạt động và viền tối ổn định; từ chối cắt nếu mẫu có vùng ngoài sáng hoặc thay đổi khung rõ. Không xóa watermark trong nội dung, không crop để né nhận diện bản quyền. Dùng cùng tọa độ gốc cho tìm mốc chuyển cảnh, đọc ảnh AI và render MP4/xem thử. Thêm ảnh toàn khung ở thời điểm giữa cảnh để model còn thấy chữ ở vùng viền; không tính đây là sự kiện thứ hai. Nguồn không bị thay đổi. Phụ đề nằm hoàn toàn trong viền đã cắt có thể không xuất hiện trong hình thành phẩm; tải SRT/bật phụ đề review nếu cần. Không đảm bảo đọc hết mọi chữ ngoài viền từ một ảnh mẫu.

Kết quả từ video Pháp sư tiễn táng tập 1 người dùng gửi: khung nguồn 576×1024, vùng anime 576×324 ở x=0, y=350. Render thử 6 giây từ 3–9s, 1280×720, 30fps, 180 khung. Không phải video review hoàn chỉnh, không có giọng AI thật. Vùng hình thấp độ phân giải được scale vừa khung, không tăng chi tiết thật. Cảnh chuyển được dò trên vùng hình thực tế, ngưỡng tối đa 0.15 cho preset; các cửa sổ dẫn chứng vẫn có thể bao gồm nhiều góc máy. Chưa xây lại thuật toán ghép nhiều đoạn hình rời cho một câu. Các bản CapCut chưa được kiểm tra crop mới trên ứng dụng CapCut thật.

## Khắc phục kẹt 54 cảnh

Các dự án có `review_policy=manual` hoặc `strict=true` từ bản trước nhưng chưa chủ động xác nhận trên 7.23 sẽ trở về Auto. Backend và giao diện dùng dấu phiên bản chính sách 23 để phân biệt. Chỉ nếu người dùng bật lại ô Chặn xuất ở v7.23 mới yêu cầu duyệt thủ công. Với timeline hợp lệ, tiếp tục tự xuất bản nháp có MP4/SRT dù còn cảnh chưa xác minh; không tự đánh dấu đã duyệt. Tiếp tục giữ kịch bản và WAV/timeline đã lưu khi chữ, mốc, nguồn, thiết lập giọng và chữ ký khớp. Nếu chỉ muốn xuất lại bằng giọng đã có, dùng Xuất MP4 và SRT hoặc Xuất theo bản thu, thay vì Chạy tự động từ đầu. Không bỏ các chốt kiểm tra WAV hỏng/thiếu, cảnh ngoài nguồn, cảnh chồng hoặc thiếu hình. Nếu thay phim/SRT/giọng/mốc hoặc dữ liệu cảnh thay đổi, có thể phải phân tích lại; không thể hứa luôn giữ cache cũ. Phân tích mới dùng tọa độ vùng phim và bộ nhận diện cảnh mới nên cache cảnh/ảnh/lời theo đầu vào cũ có thể cần tái tạo, kể cả khi giữ nguyên cache trên đĩa.

## Gemini Auto và log mới

Giữ khám phá model mới nhất theo API và thứ tự từ mới đến cũ. Hạn mức 0/ngày và quyền model vẫn xử lý theo chính sách quota hiện có. Trong preset Auto, nếu model lỗi máy chủ/mạng hai lần, hoặc timeout một lần, cho model nghỉ 180 giây trong phiên xử lý; khóa lỗi riêng nghỉ 120 giây. Thử model tiếp theo còn khả dụng, quay lại thứ tự mới nhất sau cooldown. SDK được cấp timeout tối đa khoảng 45 giây cho lượt viết/đọc ảnh thông thường; ngân sách khoảng 110 giây một lần định tuyến được kiểm tra giữa các ứng viên, không phải thời hạn cứng của toàn job. Tác vụ phụ lọc đầu/cuối có ngân sách ngắn hơn (30 giây, mỗi lượt tối đa 18 giây, tối đa hai lỗi máy chủ) và nếu không khả dụng sẽ giữ cảnh nguồn có thể chứa nội dung. Không đánh đồng lỗi mạng với lỗi JSON/cảnh; không ghi dấu chia nhóm lâu dài vì lỗi máy chủ. Prompt ưu tiên evidence_id hợp lệ ở chính cảnh để giảm lỗi chép trích dẫn; vẫn kiểm tra trích dẫn và giới hạn số tiếng. Nếu mọi model đều lỗi/quota không đủ, tool vẫn có thể dừng phục hồi; không thể ép dịch vụ AI hoạt động hoặc tăng quota.

Log người dùng ghi nhận Gemini 4 Neon/Carbon hết quota, 4 Hydrogen lỗi máy chủ trên cả 4 khóa, 3.8 Flash có lượt 138.28s và lượt timeout. Chưa có API key của người dùng để kiểm thử mạng thực. Thử nghiệm chuyển model dùng giả lập; không khẳng định thời gian xử lý thực sẽ đạt một mốc cố định.

## Kiểm thử

- Full unittest: 177 mục, 173 đạt, 4 skip có lý do, 0 failure/error (47.933s).
- 7 test mới: xác định viền đen, giữ khung gốc nếu thay đổi tỷ lệ hoặc cảnh tối, di trú chính sách duyệt, mô phỏng 503/timeout/khôi phục model, ngân sách tác vụ lọc, render và đọc ảnh cùng vùng nội dung.
- Test 54 cảnh cũ chạy lại với trạng thái manual từ phiên bản cũ; giữ lời và WAV, không gọi AI/TTS lại, không tự duyệt cảnh.
- Điều chỉnh fixture test duyệt thủ công để biểu thị opt-in 7.23; kiểm tra vị trí script dialog dùng cache-buster mới `v=723`. Không thay đổi kỳ vọng duyệt thủ công khi người dùng chủ động chọn.
- Chromium: kiểm tra tên preset, thời lượng Auto, di trú strict, gửi request tiếp tục Auto, hộp duyệt và tạo lại bằng AI giả lập, không lỗi JS.
- Python compile, JavaScript node --check, CRC ZIP.
- 4 skip gồm 3 test cần Google SDK không có tại môi trường thử và 1 module clone CPU đời 6.1. Chưa chạy trên Windows của người dùng, chưa gọi API/TTS thật, chưa xác nhận độ chính xác lời kể toàn tập hoặc CapCut thực tế. Bộ cài clone 7.22 được giữ nguyên.
