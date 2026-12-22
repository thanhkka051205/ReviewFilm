# Auto Review Studio v7.24 CIT — Mẫu review anime TikTok

## Nâng cấp
- Giữ mã preset cũ để đọc dự án cũ. Tên hiển thị Mẫu review anime TikTok, thời lượng Auto theo lời đọc, 3:29 chỉ là mẫu tham chiếu. Không ép thời lượng, giữ tốc độ hình nguồn 1x và model mới nhất trước.
- Tự tìm vùng hình thực tế, bỏ viền đen ổn định; dùng vùng này trong tìm cảnh, đọc ảnh và render. Giữ thêm ảnh nguồn khi cần chữ ngoài khung.
- Quét ứng viên đổi góc 12 FPS, lọc mốc quá sát và chuyển động camera có độ tương đồng cao. Chọn ảnh theo góc, không phải chỉ chia đều thời gian. Mốc là ứng viên, không phải kết quả nhận dạng ngữ nghĩa chắc chắn.
- AI được yêu cầu chọn hình mở đầu theo hành động/thoại có căn cứ ở cửa sổ đầu; không đảo sang tình tiết tương lai. Nếu thiếu căn cứ, giữ đoạn liên tục.
- Một câu có thể ghép 2–3 góc thật trong cửa sổ nguồn đã gán. Mỗi góc phải khớp mốc và trích dẫn ảnh đã đọc, thứ tự tăng, đủ hình theo WAV. Một WAV/SRT liên tục. Không mượn hình ngoài cảnh. Thiếu căn cứ thì giữ cách ghép liên tục. CSV ghi các khoảng nguồn thực tế. CapCut ghi từng khoảng hình nhưng crop vùng nguồn trong project CapCut chưa áp dụng; chưa thử import CapCut thật.
- Tự phân tích dấu hiệu nguồn đã biên tập/thuyết minh, phụ đề và viền; kết quả là đánh giá theo dấu hiệu, không tự kết luận chỉ theo tên file và không tự bỏ phụ đề hợp lệ.
- Tự nghe lại WAV bằng faster-whisper cục bộ nếu model đã có. Tối đa 6 lượt đọc lại câu lỗi nặng cho phần TTS mới tạo, cùng giọng và nguyên văn; chỉ nhận bản cải thiện và giữ đồng hồ cũ. WAV đã lưu/bản thu nhập chỉ kiểm tra, không thay. Không tải model lớn ngầm. Nếu thiếu ASR, ghi trạng thái chưa kiểm tra; không chặn xuất. ASR không xác minh được sự thật cốt truyện hoặc mọi cách đọc tên.
- QA sau render: kiểm tra kích thước, số frame, chênh lệch A/V, vùng hình hoạt động/viền đen lồng nhau, ứng viên khung lặp và tối/đứng hình, thứ tự nguồn. Lỗi kỹ thuật thật sẽ báo, file lỗi có hậu tố _loi_QA. Cảnh báo nội dung không tự biến thành đã duyệt. QA kỹ thuật không chứng minh lời kể đúng phim.
- Auto không yêu cầu duyệt từng câu/cảnh; vẫn cho phép bật duyệt thủ công chủ động. Giữ cơ chế quota/cooldown, không xóa dữ liệu cũ.

## Cài đặt
1. Dừng Studio/CMD, sao lưu toàn bộ thư mục. Giải nén PATCH vào thư mục v7.23, ghi đè file chương trình. Hoặc giải nén FULL vào thư mục mới, cài bằng setup_windows.bat.
2. Giữ .env, .venv, du_an, phim, WAV, cache. Không ghi đè môi trường clone riêng. Chạy test_studio.bat, CHAY_STUDIO.bat, Ctrl+F5.
3. Chọn Mẫu review anime TikTok, Auto thời lượng, Auto model, đúng thể loại. Bật đọc hình. Tắt Chặn xuất khi còn cảnh cần duyệt nếu muốn tự chạy.
4. Với dự án cũ: xuất theo bản thu giữ WAV/timeline cũ và áp dụng crop/QA mới. Muốn dùng phân cảnh và ghép nhiều góc mới: sao lưu dự án rồi tạo lại kịch bản và timeline; không tự thay các đoạn đã duyệt.
5. Xem báo cáo shot_map724.json, source_analysis724.json, video_qa724.json, báo cáo ASR và bảng dựng trong dữ liệu dự án nếu bước tương ứng đã chạy.

## Kết quả kiểm thử và giới hạn
190 mục có kết quả tổng hợp từ các lượt chạy riêng: 186 đạt, 4 skip (3 SDK Gemini thiếu, 1 clone CPU v6.1 cũ). Lượt chạy toàn bộ bị giới hạn thời gian; không phải 190 mục chạy một lần trên mã cuối. 13 test mới chạy lại sau chỉnh sửa cuối: 13 đạt. Xem KIEM_THU_7_24.log.
Nguồn Frieren thật: vùng 576x324 tại x=0,y=350 trong khung 576x1024. Quét có 83 ứng viên thô, 79 mốc sau lọc mốc sát nhau, 66 cửa sổ dữ liệu. Không coi số này là nhát cắt thật tuyệt đối.
Render minh họa hai góc (75.869–77.669s và 78.581–79.281s) từ nguồn thật: 2.5s, 75 frame 30fps, 1280x720, vùng hình đo 99.84%, lệch A/V khoảng 0.444ms. Dùng tín hiệu âm thử, không phải lời bình thật. Clip minh họa gửi riêng đã bỏ âm thử. Không có kiểm thử API Gemini/TTS/ASR thật hoặc trình duyệt Windows thực tế trong lượt này; hook và kế hoạch nhiều góc được thử bằng dữ kiện/AI giả lập. Chưa xác nhận chất lượng toàn tập hay chính xác tên và cốt truyện. Không cam kết hết mọi lỗi.
