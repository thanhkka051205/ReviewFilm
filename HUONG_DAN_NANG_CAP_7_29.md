# Auto Review Studio 7.29 – Story Flow

## Cập nhật

Bản PATCH dành cho thư mục đang chạy đúng 7.28. Tắt cả Studio và tiến trình CMD, sao lưu toàn bộ thư mục, giải nén PATCH ghi đè file chương trình. Không xóa .env, .venv, model, phim, dự án hoặc cache. FULL là gói cài mới. Mở CHAY_STUDIO.bat, Ctrl+F5; kiểm tra logo 7.29 và log “Studio 7.29 · Gemini tối đa 3.6 · Mạch sự kiện · TTS theo đoạn”.

- Chọn Mẫu review anime TikTok, đúng thể loại, thời lượng Auto, bật đọc hình; chọn model/nhóm chi phí và giọng như trước.
- Sao lưu dự án cũ. Tạo lại kịch bản để áp dụng cách viết mới, rồi tạo giọng và dựng. Cache đọc hình/thoại phù hợp vẫn được tận dụng. Không chỉ bấm Xuất MP4 từ timeline v7.28 nếu muốn lời và ngữ điệu mới.
- Tùy chọn Chặn xuất khi còn cảnh cần duyệt mặc định tắt cho preset. Thiết lập duyệt cũ trước 7.29 được chuyển về Auto; bật lại nếu thật sự muốn duyệt. Các cảnh chưa xác minh vẫn được đánh dấu trung thực, không tự duyệt. Lỗi thiếu hình/WAV, điểm cắt không hợp lệ vẫn dừng đúng đoạn.

## Thay đổi thực tế

1. Sau bước đọc ảnh và thoại, gom tối đa 3 cửa sổ liền kề, không vượt 14 giây (hoặc giới hạn cảnh thấp hơn), không nối qua khoảng trống, cảnh thiếu căn cứ hay mâu thuẫn. Giữ ID và mốc từng cửa sổ. Đây là vùng sự kiện ứng viên, không phải bộ nhận diện ngữ nghĩa hoàn hảo.
2. Prompt mới viết 1–3 câu liền ý/vùng, cho phép bỏ vùng thừa; mở thẳng sự kiện, nối nguyên nhân–phản ứng–hệ quả. Dùng lời thoại và mã dẫn chứng D/V; yêu cầu không suy tên, người nói, vai trò từ ngoại hình. Không bắt gọi tên nếu cách gọi trung tính có căn cứ. Tên, thuật ngữ và phát âm vẫn phải đối chiếu nguồn.
3. Dùng ngân sách lời mềm cho cả đoạn, trần an toàn lớn hơn; những đoạn vượt trần được đưa vào một yêu cầu biên tập theo nhóm. Không cắt cụt theo số tiếng. API lỗi hoặc đoạn chưa có căn cứ hợp lệ vẫn có thể dừng để giữ dữ liệu. Không cam kết thời gian xử lý cố định.
4. Một đoạn nhiều câu được giữ làm đơn vị TTS. VieNeu Turbo/Nano và clone cũng nhận đoạn liên tục trong giới hạn ký tự; các engine có thể tự chia bên trong. Giữ giọng và tốc độ cấu hình, không sao chép giọng tác giả mẫu. Không dùng WAV câu cũ khi nội dung/kiểu đọc thay đổi.
5. Căn hình từ mốc dẫn chứng ngay trong vùng sự kiện, bỏ lượt AI rematch từng câu với kịch bản event mới. Dùng 1–3 góc có mốc hợp lệ; nếu không có đủ góc, chọn đoạn liên tục trong vùng đã gán. Vẫn giữ tốc độ hình 1.0x, mốc thực tế theo WAV, không tự mượn hình ngoài vùng. Khi giọng dài quá hình, cơ chế căn kỹ thuật cũ vẫn áp dụng giới hạn; nếu không đủ hình hợp lệ thì dừng báo chính xác đoạn cần chỉnh. Không có cam kết không phải chỉnh lại bất kỳ đoạn nào.
6. Giọng: báo cáo WAV kiểm tra khoảng RMS dưới -46 dBFS từ 350ms, vị trí âm lượng gần đỉnh; đây là mốc ứng viên nghe lại, không chứng minh nói lắp hoặc sai tên. Whisper cục bộ nếu có được dùng kiểm tra lời; chỉ dùng mốc từ thật khi ASR khớp nội dung. Thiếu model hoặc không khớp, vẫn dùng mốc nội bộ ước lượng, ghi rõ tình trạng. Không khẳng định giọng đã tự nhiên khi chưa nghe bản thật.
7. Giữ crop ổn định, Gemini tối đa 3.6, bộ lọc chi phí, giữ model thành công, quản lý giọng, các luồng Classic và preset khác.

## Tệp kiểm tra trong dự án

- event_map729.json: mốc vùng kể và cửa sổ gốc, dữ kiện được gán.
- story_qa729.json: cảnh báo hook/dẫn chứng thoại và trạng thái chưa xác minh ngữ nghĩa.
- audio_qa729.json: thời lượng, khoảng năng lượng thấp, đỉnh âm thanh theo WAV.
- speech_audit724.json / speech_check.json: kết quả ASR nếu có model cục bộ; không phải chứng nhận phát âm.
- video_qa724.json, bảng dựng, MP4/SRT theo cơ chế xuất hiện hành.

## Phạm vi và kiểm thử

Phân tích thật video Pháp sư tiễn táng tập 1: 311,467 giây, vùng phim 576x324 tại x=0, y=350, 80 khoảng góc máy, 66 cửa sổ nguồn. Thử gom hình học với giả định mỗi cửa sổ có dữ kiện dùng được cho 27 vùng ứng viên, vẫn bao phủ 311,467 giây. Không phải số đoạn AI chắc chắn sẽ viết. Nếu mỗi nhóm gồm tối đa 5 vùng, trường hợp giả định này có khoảng 6 lượt viết cơ sở; lượt sửa/lỗi mạng và dữ liệu thật làm con số thay đổi.

Bài thử dựng thật FFmpeg dùng phim và âm thanh tổng hợp với 2 đoạn lời giả lập; xác nhận kế hoạch, thời lượng, MP4/SRT, không gọi lại AI rematch. Mock kiểm tra TTS đoạn cả engine VieNeu; chưa gọi model giọng thật. Chưa kiểm chứng API Gemini, ASR tiếng Việt và chất lượng nghe trên Windows. Không chèn tự động đoạn âm thanh nhân vật gốc vào bản review: lời thoại được khai thác để viết lời bình. Không khẳng định khớp hoàn toàn video TikTok mới (không truy cập được) hay cốt truyện, tên nhân vật đã đúng toàn tập.

Kiểm thử phiên bản 7.29 xem KIEM_THU.md và KIEM_THU_7_29.log. Test thay đổi chính sách duyệt và cache-busting được cập nhật theo phiên bản 29; legacy giữ lại.
