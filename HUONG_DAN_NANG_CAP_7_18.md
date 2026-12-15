# Auto Review Studio 7.18 CIT — Kể nối cảnh

Bản đầy đủ, nâng cấp trực tiếp từ mã nguồn Auto_Review_Studio_Full_v7_17_CIT do người dùng cung cấp. Preset mới có tên **Kể nối cảnh · mẫu 3:29**; chế độ Legacy tiếp tục có sẵn. Giao diện web là giao diện chính; Classic giữ nguyên.

## 1. Cài mới hoặc nâng cấp

- Thoát Studio và dừng các tác vụ đang chạy. Sao lưu toàn bộ thư mục v7.17, đặc biệt `.env`, `.venv`, `du_an`, âm thanh đã tạo, thư mục dự án và phim gốc. Không di chuyển phim nguồn nếu còn timeline đang dùng.
- Giải nén ZIP. Nếu nâng cấp, chép **nội dung bên trong** thư mục `Auto_Review_Studio_Full_v7_18_CIT` vào đúng thư mục hiện có `run_ui.bat`, cho phép thay thế các file chương trình. Không xóa `.env`, `.venv` hoặc dự án. ZIP không có `.env` thật và không chứa dữ liệu dự án đang làm.
- Chạy `CHAY_STUDIO.bat` (hoặc `run_ui.bat`). Nếu cài mới, trình khởi chạy dùng `setup_windows.bat`; cần Python/FFmpeg và mạng để cài những thành phần chưa có. Chọn nhà cung cấp AI/TTS và khóa của bạn. Không chia sẻ khóa.
- Mở trình duyệt, kiểm tra tiêu đề 7.18, nhấn Ctrl+F5 để tải lại CSS/JS. Có thể dùng `run_classic.bat` để mở giao diện Classic cũ.
- Nếu gặp lỗi, chạy `test_studio.bat` và gửi dòng báo lỗi, không gửi khóa API.

## 2. Dùng preset mới

1. Tạo hoặc chọn dự án, nhập phim và SRT đúng phiên bản nếu có. Chọn thể loại, ngôn ngữ, nhà cung cấp AI và model có khả năng đọc hình. Khai báo tên/quan hệ nhân vật khi biết chắc. Không dùng bài review bên ngoài thay cho bằng chứng phim.
2. Chọn **Kể nối cảnh · mẫu 3:29**. Mặc định giao diện mới: 16:9, 30 fps, khoảng nghỉ 120 ms. Có thể thay khung hình, độ phân giải, giọng đọc, tốc độ và phụ đề. Chọn đúng nguồn tiếng phim hoặc tiếng thuyết minh.
3. Viết kịch bản. Preset chèn chỉ dẫn kể theo sự kiện, hành động → đối tượng → phản ứng → hệ quả, không bịa tên/chiêu thức/tâm lý. Từng cửa sổ bằng chứng được phân tích bằng hình và thoại. Mốc thời gian nguồn khác với mốc của bài review. 14 định hướng thể loại nằm trong `reference_review_profile.json`.
4. Duyệt các câu có cảnh báo. Nếu phát hiện sai dữ kiện, sửa lời hoặc phân tích lại. Không xác nhận một câu chỉ để vượt qua chốt kiểm tra.
5. Tạo giọng và timeline; ứng dụng tính khung hình từ WAV thật. Khi đoạn hình không đủ thời lượng lời, rút lời hoặc chọn cảnh đúng nội dung; không tự zoom, lặp hay lấy đoạn ngoài căn cứ để giấu thiếu hình. Xem thử và duyệt cảnh theo yêu cầu.
6. Xuất MP4, SRT, kịch bản chi tiết và timeline. Có thể dùng xuất nháp CapCut nhưng cần kiểm tra lại trong ứng dụng CapCut và đường dẫn media. Không hứa tương thích mọi phiên bản CapCut.

**Dự án cũ:** nếu chưa từng lưu preset sẽ mở ở chế độ Legacy để giữ cách dựng trước đó. Khi muốn chuyển sang chế độ mới, nên viết lại kịch bản từ nguồn rồi tạo lại giọng/timeline; không mặc định coi timeline cũ đã dùng preset. Nếu chọn lại Legacy, tùy chọn hiệu ứng được mở lại, bạn tự điều chỉnh giá trị mong muốn. Không xóa dữ liệu cũ trước khi sao lưu.

## 3. Những thay đổi có trong mã

- `reference_profile.py` và `reference_review_profile.json`: cấu hình chạy thật, 14 nhóm thể loại. Nhịp tham khảo chỉ là gợi ý, không ép cắt đều.
- `config.py`, `review_prompt.py`, `script_generator.py`, `scene_extractor.py`: áp dụng chỉ dẫn bám sát hình/thoại và cho phép các đoạn nguồn liền nhau, không ép khoảng cách nguồn tối thiểu 8 giây trong preset.
- `studio_models.py`, `review_timeline.py`, `video_assembler.py`: không áp sàn nghỉ 500 ms của chế độ cũ, tính mốc theo frame/WAV; kiểm tra mốc nguồn, vùng bỏ qua, phần hình thiếu và số frame xuất. Giữ khung hình, cắt thẳng, không tự thêm zoom/chuyển cảnh/intro/outro trong preset.
- `studio_server.py`: lưu preset, khóa bộ nhớ đệm theo thiết lập; không tự đánh dấu kiểm duyệt AI thất bại là đạt; dừng Auto khi cần xác nhận; sửa việc khôi phục tác vụ, tạo lại câu và duyệt đoạn. Không âm thầm đổi nhà cung cấp giọng trong preset mới.
- `web/index.html`, `web/studio.css`, `web/studio.js`: bố cục mới, màu sáng xanh navy, chỉ báo các bước, thẻ preset và mô tả lựa chọn theo thể loại; vô hiệu hóa các tùy chọn xung đột; cải thiện giao diện trên màn hình hẹp. Giữ tính năng và chế độ cũ.

## 4. Kiểm thử và phạm vi xác minh

- 36/36 test của bản gốc đạt trước khi sửa; 44/44 test tự động đạt sau khi tích hợp, gồm 8 test mới trong `tests/test_reference718.py`.
- `python -m compileall -q .`, `node --check web/studio.js`: đạt.
- API `/api/init` chạy trên môi trường Linux thử nghiệm và trả phiên bản 7.18, cấu hình 14 thể loại.
- Render FFmpeg kiểm thử bằng đoạn phim mẫu có trong ZIP và hai WAV giả lập: 640×360, 30 fps, 120 frame; video và audio cùng 4,0 giây. SRT hai câu, các mốc 0–1,9s và 2–3,9s. Đây là thử nghiệm kỹ thuật, không phải bài review hoàn chỉnh do AI viết và đọc.
- Chưa chạy gọi AI/TTS trực tuyến bằng tài khoản/khóa thật, chưa kiểm thử cài đặt trên Windows hoặc nhập dự án vào CapCut/CIT thực tế. Chromium môi trường thử nghiệm chặn truy cập localhost nên chưa xác minh trực quan giao diện trong trình duyệt; HTML/CSS/JS đã được chỉnh từ mã nguồn.
- Không bảo đảm tái tạo chính xác 100% video tham chiếu. Mẫu trước đó có trung vị khoảng đổi hình ước lượng 1,83 giây; đây không phải số đo hoàn hảo từng điểm cắt. Chưa xác minh đầy đủ giọng, nhạc hoặc tốc độ nói của tác giả. Preset giữ cấu trúc biên tập và bám dữ kiện, không sao chép lời/giọng.
- Đây không phải chứng nhận phần mềm không còn lỗi. Thử một tập ngắn, xem kỹ lời và timeline trước khi chạy nhiều phim.

## 5. Tài liệu và test

`reference_review_profile.json` là cấu hình được tool đọc; không dùng làm file import dự án. Tài liệu tham chiếu ban đầu và video mẫu thử trong ZIP gốc được giữ nguyên. `README.md` giữ các ghi chú lịch sử, có liên kết hướng dẫn hiện tại ở đầu.

Chạy test Windows: `test_studio.bat` hoặc `.venv\Scripts\python.exe -m unittest discover -s tests -v` từ thư mục chương trình. Nếu lỗi, giữ nguyên dự án và gửi log đã loại bỏ khóa API.
