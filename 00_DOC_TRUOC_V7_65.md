# Auto Review Studio 7.65 cho Windows

Đây là bản đầy đủ dựa trên 7.64 RC. Đã đối chiếu các tệp của bản vá RC với bản đầy đủ trước khi sửa. Có sẵn mã nguồn, giao diện, dữ liệu OCR, các gói cài đặt kèm theo, hướng dẫn và bộ kiểm thử. Lần cài đầu cần mạng để tải thư viện và mô hình giọng nói. Gói không kèm khóa Gemini hay lịch sử dự án cá nhân.

## Bắt đầu

1. Dùng Windows 64 bit và Python 3.12 x64 để khớp các gói OCR và nhận diện nhạc đi kèm. Giải nén hoàn toàn vào thư mục mới, chẳng hạn `D:\AutoReview765`. Giữ lại thư mục cũ nếu còn công việc đang làm. Không chép đè môi trường `.venv` hay dữ liệu phiên cũ.
2. Mở thư mục có `BAT_DAU_765.bat` rồi chạy tệp này. Lần đầu, chương trình cài thư viện, kiểm tra FFmpeg và ffprobe, cài OCR, bộ nhận diện nhạc, giọng Piper và Whisper Small nếu chưa có. Các lần sau mở bằng `CHAY_STUDIO.bat`.
3. Chọn **Review phim**. Thêm các tập theo đúng thứ tự. Nếu có SRT, đặt cùng tên với video tương ứng. Lô mới dùng mẫu Anime YouTube. Với cấu hình cũ, chọn **Áp dụng Anime YouTube · 16:9 · tự tính thời lượng** rồi kiểm tra lại giọng và mô hình.
4. Trong **Dịch & AI**, nhập khóa Gemini rồi bấm **Dùng khóa tạm**. Khóa tạm dùng chung trong phiên Studio trên máy. Nếu cần lưu lâu dài, điền `GEMINI_API_KEY` trong `.env` riêng trên máy và mở lại Studio. Không chia sẻ tệp đó.
5. Chọn đúng loại dự án và xác nhận tương ứng. Nhấn **Kiểm tra danh sách Gemini của khóa**, giữ **Auto** nếu có mô hình phù hợp. Chương trình lọc danh sách theo khóa, cấu hình chi phí và giới hạn dòng Gemini đến 3.6 cho dịch, viết và kiểm tra trong luồng Review. Danh sách mô hình không xác nhận được số dư, hạn mức hoặc cước thực tế. Chỉ xác nhận trả phí nếu chủ động dùng dự án tính phí.
6. Với luồng Gemini, bật quyền gửi nội dung phụ đề và **Cho phép Gemini nhận ảnh lấy mẫu**. Gemini có thể nhận toàn bộ SRT từng tập, tên phim, bảng tên, dữ kiện cảnh, lời kể và các ảnh JPEG được chọn. Chế độ Kỹ dùng thêm ảnh, tốn nhiều yêu cầu hơn. Nếu cần giữ ảnh trên máy, phải có bộ kiểm tra cục bộ tương thích và đủ bằng chứng để qua các bước bắt buộc.
7. Nếu lấy chữ trên hình tiếng Việt, chọn **Chữ trên màn hình** là tiếng Việt và **Chất lượng nhận dạng** là **Kỹ** để lấy mẫu mỗi 0,25 giây. Giữ **Piper CPU**, chọn Whisper đã tải, khung 16:9, 1080p, cân âm lượng và kiểm tra tại máy ở mức Kỹ. Chọn mức chi tiết tùy tập. Bấm **Lưu thiết lập** rồi **Tự sửa và xuất cả lô**. Nút **Dừng sau bước 7** dành cho trường hợp chủ động muốn dừng.
8. Khi kiểm tra đạt, tải bản xuất trong **Duyệt & xuất**. Có thể chọn thư mục lưu bản sao trên trình duyệt hỗ trợ. Ảnh minh họa đi kèm chụp trạng thái chờ trước khi chạy.

![Bảng kiểm tra và trạng thái khóa xuất trước khi chạy](Giao_dien_Buoc_7.png)

## Bản này kiểm tra những gì?

| Công đoạn | Cách xử lý |
| --- | --- |
| 1. Lấy phụ đề | Lấy nguồn cho cả lô, giữ mã câu và mốc gốc. Đối chiếu bản Việt với ngữ cảnh, bảng tên, OCR và lời nghe nếu có. Kiểm số, từ phủ định, tên riêng. Đề xuất sửa phải qua lượt xác minh tiếp theo. Giữ kết quả đã xác minh khi thử lại. |
| 2–3. Đầu đuôi và cảnh | Xem xét nhạc, đoạn giới thiệu, cảnh và thoại. Một câu ngắn hoặc chữ ngoại ngữ chưa đủ để kết luận là trailer. Khi bật gửi ảnh, Gemini nhận 1 hoặc 3 ảnh mỗi cảnh nguồn để mô tả và chấm mức quan trọng. |
| 4. Kịch bản | Ưu tiên diễn biến chính, nguyên nhân, cao trào và hậu quả. Mục tiêu là không đọc nguyên thoại. Chặn khi phát hiện quá 5 lượt sao chép hoặc tỷ lệ tiếng ở câu bị đánh dấu vượt 5%. Kiểm cả video ghép. Chỉ tính một lần khi nhiều dòng OCR giống nhau cùng khớp một lần đọc. |
| 5–6. Giọng và timeline | Nghe lại WAV bằng Whisper, so từ, kiểm thời lượng và khớp phụ đề với mốc từ, tốc độ phát, khoảng hình và giới hạn cảnh. Kiểm tra phụ đề không chồng giờ và tốc độ tối đa 18 ký tự mỗi giây. |
| 7. Kiểm tra trước xuất | So lại dữ liệu hiện hành, kiểm tra ảnh các đoạn đã chọn khi có quyền. Nếu sửa được, đưa lỗi về bước tạo ra nó rồi chạy lại các bước phụ thuộc. Không cần bấm duyệt để chuyển sang bước 8 khi chạy tự động. |
| 8. Xuất | Dựng vào thư mục tạm. Kiểm MP4, tiếng, SRT và hình mẫu. Kiểm giọng đã xuất với lời dự kiến và đo sai lệch mốc, ngưỡng 150 ms. Nếu một tập không đạt thì giữ khóa thành phẩm mới của cả lô. |

## Tăng tốc xuất video

**Dựng nhanh** được bật mặc định cho video review. Ứng dụng gom những cảnh liền nhau thành nhóm nhỏ theo độ phân giải và RAM, gắn phụ đề theo đồng hồ của cả video, mã hóa hình một lần rồi ghép với tiếng. Khi tắt âm gốc, ứng dụng bỏ qua việc mã hóa rãnh tiếng nguồn ở các nhóm cảnh. Chế độ giữ âm gốc có xử lý rãnh tiếng riêng theo mốc hình. Kiểm tra số hình, thời gian từng gói hình và kiểm duyệt thành phẩm vẫn được giữ.

- Với lô Review mới từ giao diện chính, Studio thử bộ mã hóa GPU nếu có, rồi dùng CPU khi không tìm được GPU phù hợp. Tắt **Thử mã hóa GPU** nếu cần cố định CPU. Thiết lập này chỉ áp dụng cho mã hóa video.
- Nếu lỗi trong quá trình dựng nhanh, chương trình thử cách dựng tương thích trên CPU một lần. Bấm dừng sẽ hủy tác vụ. Lỗi kiểm duyệt nội dung sau dựng vẫn khóa xuất.
- Chạy lại cùng bản dựng có thể dùng lại các nhóm hình còn đúng mã kiểm tra. Đổi hình, hiệu ứng hay phụ đề gắn lên hình khiến nhóm có dữ liệu thay đổi phải dựng lại. Không cần xóa bộ nhớ đệm để chạy lần sau.

### Đo tốc độ trên cùng một máy CPU

Nguồn thử là tệp mẫu đi kèm. Bản dựng dùng 12 cảnh, hiệu ứng mờ dần, gắn chữ, ghép sóng âm thử và chuẩn hóa âm lượng. Đầu ra H.264 1920 × 1080, 24 hình mỗi giây. Dùng FFmpeg thật, không dùng bộ mã hóa GPU. Mỗi lượt đầu dùng bộ nhớ đệm trống của ứng dụng.

| Cách dựng | Lượt 1 | Lượt 2 | Lượt 3 | Trung vị |
| --- | ---: | ---: | ---: | ---: |
| Cũ | 39,792 s | 35,466 s | 31,819 s | 35,466 s |
| Dựng nhanh | 16,357 s | 15,464 s | 15,796 s | 15,796 s |

Trung vị nhanh khoảng 2,25 lần. Khi dùng lại đủ 12 cảnh, một lần chạy mất 3,337 giây. Cả hai cách đều cho 522 hình, thời lượng hình và tiếng cùng 21,75 giây và âm lượng sau mã hóa đạt yêu cầu. Có thêm lượt thử với 25% âm gốc ở 360p. Dữ liệu đo nằm trong `KET_QUA_RENDER_765.json`.

Số đo chỉ tính phần dựng, gắn chữ, ghép tiếng, cân âm lượng và kiểm tra kỹ thuật bên trong hàm xuất. Thời gian lấy phụ đề, gọi Gemini, tổng hợp giọng, kiểm duyệt nội dung, đóng gói và ghi bản sao nằm ngoài số đo. Tốc độ thay đổi theo phim, ổ đĩa, CPU, RAM và GPU.

## Khi chưa thể xuất

- **Tự sửa có giới hạn.** Phần soát phụ đề có tối đa 3 lượt, nhóm nhỏ dần. Vòng sửa theo bước thử lại tối đa 2 lần cho mỗi tập và bước liên quan, dừng sớm nếu dữ liệu lỗi không thay đổi. Khi hết cách sửa có căn cứ, hệ thống giữ khóa xuất và nêu lý do. Không đổi trạng thái thiếu kiểm chứng thành đạt.
- **Gemini giới hạn yêu cầu.** Với thời gian chờ hợp lệ tối đa 180 giây và không phải hạn mức ngày, chương trình có thể chờ và tiếp tục tối đa 2 lần ở bước bị ảnh hưởng. Khi thiếu quyền hoặc hết hạn mức, xử lý nguyên nhân rồi chạy tiếp với phần đã lưu. Không đổi sang trả phí để lách lỗi.
- **Thiếu bằng chứng.** OCR quá mờ, tên khó nhận dạng, Whisper nhận sai hoặc thiếu mô hình, cảnh liên tục quá dài hay âm thanh thành phẩm sai đều có thể khiến bản xuất bị chặn. SRT gốc sạch và bảng tên giúp giảm lỗi từ vựng. Với lỗi nguồn, bổ sung nguồn đúng vào tập liên quan rồi chạy tiếp.
- **Giới hạn kiểm tra hình.** Giải mã video tại máy giúp phát hiện lỗi kỹ thuật. Gemini xem ảnh mẫu của cảnh nguồn, các đoạn chọn và các điểm ở đầu, cuối, giữa từng câu trên bản dựng. Cách này có thể bỏ sót chi tiết giữa hai điểm lấy mẫu. Kiểm tra độ dài cảnh không xác nhận quyền sử dụng phim.

## Kết quả kiểm thử ngày 20/12/2026

**797 bài đạt, 1 bài bỏ qua, không có bài thất bại.** Chạy bộ kiểm thử hiện hành trên 4 bản giải nén độc lập. Mục bỏ qua là mô-đun nhân bản giọng CPU đời 6.1 đã ngừng dùng. Các bài OCR tiếng Việt có chạy. Riêng nhóm thử nhanh 7.65 đạt 18/18, đã tính trong tổng trên.

- **Kiểm tra nhanh** bằng `KIEM_TRA_765.bat` sau khi cài. Chạy toàn bộ bằng `test_studio.bat`. Bộ hiện hành nằm trong `tests`. Một số dữ liệu giả lập và kết quả mong đợi của bản cũ đã được cập nhật theo quy tắc xác nhận mô hình, kiểm bằng chứng và định dạng phụ đề. Các bài lưu trữ trong `legacy_tests_original` không thuộc lượt chạy này.
- Dùng Linux và Python 3.12 để chạy kiểm thử. Đã kiểm cú pháp Python và JavaScript. Đã phân giải được 115 gói chính cho Windows x64 với Python 3.12 và kiểm riêng nhóm FFmpeg, OCR, nhận diện nhạc. Chưa cài trực tiếp trên Windows và chưa kiểm chứng phần cứng GPU thật. Đã thử lỗi bộ mã hóa giả lập, hủy tác vụ, bộ nhớ đệm hỏng và mốc thời gian sai.
- Đã chạy FFmpeg, ffprobe, Tesseract với dữ liệu tiếng Việt đi kèm và Chromium thật. Giao diện ở 1366 và 390 pixel lưu đúng mẫu, mức chi tiết và quyền gửi ảnh. Bảng kiểm tra không tràn ngang trong hai kích thước này.
- Thử bộ OCR tích hợp trực tiếp trên video 7 giây. Trước khi sửa, bộ đọc làm sai chữ “đi” thành “ởi”. Sau khi sửa, cả ba mức nhận đúng “Đừng đi vào rừng.” và “Cậu nhìn thấy gì?”. Cân bằng và Kỹ cho các khoảng 0–3 và 4–7 giây. Nhanh lấy câu sau từ 3,75 giây do bước lấy mẫu lớn hơn. Đây là video chữ rõ, không đại diện cho mọi kiểu phụ đề. Nếu dự án cũ đã lưu phụ đề sai, dùng **Lấy lại riêng tập này** để tạo nguồn mới. Sao lưu chỉnh sửa tay trước khi lấy lại.
- Đã chạy xuyên suốt với MP4 thử nghiệm và SRT, chủ động cho trả về câu chép sub, xác nhận tự viết lại rồi dựng được MP4. Khi lặp lỗi, chương trình dừng trước bước tạo giọng. Khi tập 2 lỗi ở bước xuất, cả hai tập đều chưa được phát hành. Gemini, giọng tổng hợp và kết quả nhận dạng giọng được mô phỏng trong bài này.
- Tệp OCR mẫu Kyoufu có 314 dòng và 16 cặp dòng kề nhau trùng văn bản. Cố ý chép sáu câu từ tệp này cho ra sáu lượt và bị chặn. Mẫu cũ `mau744/Tong_hop.mp4` giải mã được 537 khung hình, dài 22,375 giây. SRT đi kèm có 2 chỗ chồng 1 ms và 11/12 câu vượt 18 ký tự mỗi giây. Giữ nguyên các tệp mẫu làm dữ liệu đối chiếu. Đây là đầu vào kiểm thử cũ.
- Ba bộ sự kiện giả định cùng nguồn 23 phút, trừ 3 phút đầu đuôi, mức cân bằng, cho mục tiêu khoảng 5 phút 29 giây, 7 phút 49 giây và 11 phút 04 giây. Đây là dự kiến theo mật độ nội dung. Thời lượng cuối còn phụ thuộc lời nói và hình thực tế.
- Chưa dùng khóa Gemini cá nhân, chưa thử một tập anime dài với Piper và Whisper thật từ đầu đến cuối. Chất lượng dịch, cách kể và mức khớp hình phụ thuộc nguồn và mô hình thực tế. Không bảo đảm mọi đầu vào đều tự xử lý thành công.

`MANIFEST_765.sha256` chứa mã kiểm tra từng tệp của bản phát hành. Các tài liệu mang số phiên bản cũ chỉ dùng để tra cứu.
