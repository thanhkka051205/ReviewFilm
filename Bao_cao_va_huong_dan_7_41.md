# Auto Review Studio 7.41

**Báo cáo kiểm tra, hướng dẫn sử dụng và kết quả đo · 17/12/2026**

Đã sửa trên bản sao của Auto Review Studio 7.40 Offline. Bản chính mới mở thẳng vào ba chế độ và chạy theo lô. Giao diện nâng cao trước đây còn ở /tools739 và /classic để tra cứu dự án cũ. Hai giao diện cũ vẫn dùng cơ chế tác vụ cũ. Hãy dùng trang chính ở / cho quy trình theo công đoạn dưới đây.

## 1. Cài đặt và cập nhật

1. Đóng Studio, sao lưu thư mục hiện tại. Giải nén ZIP vào một thư mục mới để thử riêng. Khi nâng cấp tại D:\auto_movie_review, chép nội dung bên trong Auto_Review_Studio_v7_41 vào đúng thư mục chứa run_ui.bat. Giữ nguyên .env, .venv, du_an, mô hình và kho giọng cá nhân.
2. Khuyến nghị Windows 64 bit và Python 3.12 x64. Khi còn mạng, chạy CAI_OFFLINE_741.bat. Nếu môi trường cũ thiếu thư viện, chạy setup_windows.bat rồi chạy lại trình cài. Gói kèm mô hình nhận diện nhạc INT8 và wheel Sherpa ONNX cho Python 3.12 Windows x64. Python, FFmpeg, Piper, Ollama, Qwen và trọng số Whisper cần được cài hoặc tải riêng khi thiếu.
3. Nếu có SRT đúng tập hoặc phụ đề văn bản nhúng, ưu tiên dùng chúng. Với video cần nghe thoại, chạy TAI_WHISPER_741.bat một lần khi có mạng rồi chọn đúng mẫu trên trang Thiết lập. Tiny thích hợp để thử kết nối. Trong bài thử tiếng Việt, Tiny có lúc nghe “Lan” thành “Lần”. Hãy kiểm tra tên bằng lời gốc, OCR hoặc bản sub đáng tin cậy.
4. OCR cần bộ đọc chữ và ngôn ngữ tương ứng. Có thể dùng VSE/Paddle hoặc Tesseract như bản trước. Muốn dịch ngoại tuyến, mở Ollama với mô hình đã tải, hoặc cài M2M100 bằng CAI_DICH_CPU_739.bat. Gemini là lựa chọn có mạng, cần khóa trong .env và xác nhận Free Tier tương ứng ở phần kết nối nâng cao.
5. Mở run_ui.bat và dùng địa chỉ được in trong cửa sổ, thường là http://127.0.0.1:7860. Bấm Ctrl+F5 nếu còn trang cũ. Có thể chạy KIEM_TRA_741.bat để thử bộ kiểm tra mới và dựng 12 nguồn ngắn bằng giọng Piper mà không gọi AI viết bài. Dùng run_android.bat khi muốn truy cập từ điện thoại trong mạng riêng.

### Thành phần ngoại tuyến và mã nguồn tham khảo

- [FFmpeg](https://github.com/FFmpeg/FFmpeg) đọc rãnh, quét hình, dựng MP4 và kiểm tra luồng. [faster-whisper](https://github.com/SYSTRAN/faster-whisper) đọc lời khi chưa có phụ đề phù hợp. Có SRT sạch thì dùng trực tiếp để tiết kiệm thời gian.
- [Sherpa ONNX](https://github.com/k2-fsa/sherpa-onnx) chạy bộ phân loại âm thanh. [Ollama](https://github.com/ollama/ollama) chạy mô hình viết và dịch cục bộ. [Piper](https://github.com/OHF-Voice/piper1-gpl) tạo giọng trên máy. Từng mô hình và giọng có điều kiện sử dụng riêng.
- Mẫu ảnh và nội dung đăng minh họa nằm ở Mau_YouTube_740 trong ZIP. Mẫu có sẵn từ bản trước. Chưa xác minh trực tiếp hình ảnh và nhịp dựng của video tham khảo trên YouTube ở đợt này.
- Tệp KET_QUA_KIEM_THU_7_41.json lưu danh sách bài kiểm tra mới và số đo từ lượt dựng thử. SHA256_741.txt chứa mã kiểm tra từng tệp trong gói.

## 2. Quy trình nhanh cho 10–12 tập

### Chọn mục đích và nạp nguồn

| Chế độ | Cách xử lý | Điều cần lưu ý |
| --- | --- | --- |
| Review phim | Xếp hạng tình tiết theo chứng cứ từng cảnh, viết lời, tạo giọng, chọn đoạn hình và lập timeline | Chọn Ollama cho kịch bản mới. “Trích lời nguồn” dựng từ câu có sẵn để tự biên tập. Chế độ này không tự viết lại văn phong |
| Thuyết minh video | Đọc lời nguồn, lời dịch hoặc lời đã chỉnh theo mốc. Giữ cảnh, khoảng lặng và thứ tự gốc ngoài những vùng bạn chủ động cắt | Nhãn nhạc và nhãn giới thiệu thuần túy được lược khỏi phần đọc. Nếu câu quá dài so với cửa sổ thoại, xem cảnh báo tốc độ |
| Dịch sub / Tạo Vietsub | Dịch, chỉnh và xuất chữ. Bỏ qua giọng và chọn tuyến review | Khi sub đã là tiếng Việt, chọn đúng tiếng Việt. “Giữ lời nguồn” chỉ chép lời để sửa, không thực hiện dịch |

- Nạp từ 1 đến 20 video. Có thể chọn video và SRT cùng lượt. Dùng các cặp tên như Tap 01.mp4 và Tap 01.srt. Khi có tên mơ hồ, chương trình báo để gắn thủ công. Các dự án cũ nằm trong phần dùng lại video ở cửa sổ chọn tệp.
- Kiểm tra số tập, thời lượng và thứ tự ở cột bên trái. Thẻ có nút xem, lên, xuống và bỏ khỏi lô. Bỏ thẻ giữ lại dự án gốc. Chọn **Mỗi tập một bộ tệp** hoặc **Ghép theo thứ tự**. Mặc định, nhiều video ở chế độ Review được ghép, hai chế độ còn lại xuất riêng.
- Điền tên phim, ngôn ngữ nguồn và rãnh tiếng. Chỉ số rãnh đầu tiên là 0. Nếu các tập khác ngôn ngữ hoặc cần cách nhận dạng khác nhau, chỉnh nguồn riêng trong tab **Phụ đề** của tập đó.
- Với 12 tập ghép chung, thử 90 phút trước. 60, 90, 120 phút tương ứng trung bình 5, 7,5 và 10 phút mỗi tập. Khi xuất riêng, số phút áp dụng cho từng thành phẩm. Đặt 0 để lấy gợi ý từ nguồn. Thời lượng còn phụ thuộc cảnh dùng được, số chữ và giọng. Không ép lặp hình để bù mục tiêu.
- Trong **Thiết lập**, chọn thể loại, ghi tên chính xác và vai trò, mỗi dòng một người. Nhập tên và tình tiết ưu tiên, phân cách bằng dấu phẩy. Với sub Nhật hoặc Trung nên thêm cả cách viết tên trong nguồn. Khi cần hiểu cảnh không lời, chọn đọc ảnh tự động hoặc đầy đủ và mở mô hình thị giác Ollama. Chế độ dựa trên sub nhanh hơn nhưng thiếu ngữ nghĩa hình ảnh.
- Lưu thiết lập. Nút **Chạy đến bước duyệt** đưa cả lô từ dữ liệu hiện tại tới bước 7. Nút **Lấy sub toàn bộ** dừng chủ động sau bước 1 và **Kiểm tra đầu/đuôi** dừng sau bước 2 để bạn có thể biên tập sớm.

### Kiểm tra và sửa

| Nơi thao tác | Dữ liệu và tác dụng |
| --- | --- |
| Phụ đề | Xem, sửa chữ và mốc nguồn. Tải SRT theo phim gốc. Có thể nạp SRT, VTT, ASS, yêu cầu lấy lại một tập hoặc chọn câu đầu và cuối để nghe hay OCR riêng phạm vi bị lỗi |
| Đầu & đuôi | Xem ±3 giây quanh đoạn đề xuất, đọc lý do, độ chắc chắn, câu trước và sau, thông tin hình và âm nếu có. Sửa hai mốc của khoảng sẽ loại, thêm khoảng, giữ lại một phần hoặc khôi phục tất cả. Bấm lưu để cập nhật |
| Kịch bản hoặc Bản dịch | Sửa từng dòng, nghe giọng nếu đã tạo và đối chiếu với cảnh gốc. Đổi mốc bằng giây nguồn. Có ô chữ hiển thị độc lập và độ lệch đầu cuối theo giây đầu ra |
| Cảnh | Với Review, xem cả cảnh giữ và lược cùng dẫn chứng, thay lựa chọn để viết lại tuyến liên quan. Cần ít nhất một cảnh mỗi tập |
| Timeline | Xem mốc nguồn, đồng hồ bản dựng từng tập, cảnh báo, nghe riêng từng câu. Nút **Thử 360p** tạo đoạn xem nhanh tối đa 45 giây với kiểu chữ thật và giọng nếu có. Trộn âm, chuyển cảnh đầy đủ thực hiện khi xuất |
| Đăng video | Sửa tiêu đề, chữ trên ảnh, khung bìa, mô tả, hashtag và thẻ video. Dùng 2@82.5 để lấy khung ở giây 82,5 của tập 2 trong cảnh được giữ. Để trống để tự chọn. Hashtag viết #Anime #Review, thẻ video viết anime, review phim |
| Duyệt & xuất | Kiểm tra từng thẻ tập, cảnh báo, chữ, bìa, thông tin đăng, kiểu xuất và lịch sử thời gian. Tích xác nhận cho lô rồi bấm xuất. Khi sửa dữ liệu cần cập nhật, xác nhận trước đó hết hiệu lực |

Nếu một tập lỗi, tiến trình dừng ở công đoạn hiện tại. Các tập đang chạy cùng bước có thể hoàn tất. Xem thông báo tại từng thẻ, sửa nguyên nhân rồi **Chạy lại phần lỗi**. Các bước đã xong được đối chiếu trước khi dùng lại. Nếu khâu xuất lỗi, duyệt lại để tiếp tục phần còn thiếu. Lệnh dừng giữ kết quả đã hoàn tất. Nếu Studio bị đóng giữa chừng, mở lại lô từ trang chính. Không cần tải lại các tập thành công.

### Chọn đầu ra

- **Video có chữ + SRT** xuất cả MP4 gắn chữ và SRT ngoài. **Chỉ video có chữ** bỏ SRT ngoài. **Chỉ SRT** bỏ render MP4. Các tài liệu kiểm tra và thông tin đăng vẫn đi kèm. Review và Thuyết minh có thể cần tạo giọng ngay cả khi chỉ lấy SRT, vì phải đo thời gian nói thực.
- Tập riêng có tên Tap_01, Tap_02. Bản ghép dùng Tong_hop. Sub đi kèm có hậu tố _theo_ban_dung.srt. SRT_nguon.srt trong tab Phụ đề theo đồng hồ đầu vào, không gắn vào bản ghép.
- Mỗi đầu ra có ZIP độc lập, Kich_ban.txt, Kich_ban_chi_tiet.txt, Timeline.csv, Kiem_tra.txt, Thumbnail.jpg, Tieu_de.txt, Mo_ta.txt, Hashtag.txt, The_video.txt. Khi ghép nhiều tập có thêm Chuong.txt. Tệp WAV ở chế độ có giọng kèm video là giọng đã căn trước khi trộn nhạc nền.
- Khi xuất ghép, kết quả nằm ở tập đầu. Khi xuất riêng, mỗi thẻ có liên kết riêng. Mục đăng chỉ tạo tệp trên máy. Chưa có thao tác đăng tự động.
- Phụ đề mặc định nằm dưới hình. Chỉnh cỡ chữ và khoảng cách đáy theo chiều cao tham chiếu 720, màu, viền, nền. Nếu có chữ gốc, có thể bật che 22% dưới hình. Tính năng này phủ dải màu, có thể che cả chi tiết cảnh. Xem thử trước khi xuất.
- Bộ nhớ dự án lưu trạng thái lô trong thư mục _batches741 và dữ liệu riêng trong thư mục _741 của từng tập. Các bản xuất cũ được giữ. Cần theo dõi dung lượng trống, nhất là khi dựng cả mùa.

## 3. Hiện trạng phát hiện và thứ tự sửa

| Ưu tiên | Vị trí đã rà soát | Vấn đề ở 7.40 | Hành vi ở 7.41 |
| --- | --- | --- | --- |
| P0 | cleanup740.py · analyze | Một nhãn giới thiệu có thể kéo vùng xóa từ dòng sub đến hết phim | Giới hạn theo dòng và chuỗi nhãn rõ ràng. audit741.py kiểm tra các đoạn còn hình và lời sau credit |
| P0 | studio_server.py · work và single, season_review730.py · render_episode | Tác vụ độc lập chạy tới cuối từng tập. Bản tổng hợp trộn tạo giọng và dựng hình trong một bước | batch741.py · run kết thúc toàn bộ bước trước khi mở bước sau. Lỗi chặn công đoạn kế tiếp. Các tập có trạng thái, thời lượng và kết quả riêng |
| P0 | workflows739.py · extract, subtitle732.py · extract, subtitle_workbench739.py · Workbench | Đã có lưu SRT riêng lẻ, thiếu cơ chế xuyên suốt theo bước của lô. Tùy chọn Tiny/Base bị đổi thành Small | get_source kiểm tra dấu nhận diện nguồn, ngôn ngữ, thiết lập, phiên bản, nội dung. script_generator.py giữ mẫu người dùng chọn ở luồng ASR. repair741.py chỉ thay vùng được chọn khi đọc thành công |
| P0 | review_timeline.py, narration739.py, subtitle_workbench739.py | Đồng hồ nguồn, giọng và bản ghép đi theo nhiều lối khác nhau | output741.py · timeline và joined dùng số khung, giọng đo từ WAV và mốc dịch sau khi cắt. Đối chiếu thời lượng luồng phim và tiếng trước khi công bố |
| P1 | route740.py, season_review730.py · write_selected | Cần tăng trọng số động cơ, thay đổi quan hệ và giải thích quan trọng giữa đoạn thoại dài | Thêm dấu hiệu động cơ và quan hệ, giảm điểm đoạn tán gẫu, giữ tuyến lân cận, kế thừa tên và phần kết trước. Cảnh có thể sửa thủ công |
| P1 | web/app739.js, publish740.py | Năm lối vào, các mục cắt, duyệt và xuất tách rời. Thiếu trường từ khóa đăng tách biệt | web/app741.html, app741.js, app741.css có ba chế độ, thẻ video nguồn, điểm cắt, kịch bản, cảnh, timeline và bộ đăng theo đầu ra |
| P1 | studio_server.py · index và register, batch741.py · edit | Thay đổi dữ liệu có thể làm kết quả cũ không còn đúng | Kiểm tra phiên bản khi lưu, ràng buộc lượt duyệt với dữ liệu. Thay chữ, giọng, mốc hoặc kiểu xuất làm mất hiệu lực duyệt cũ. Đổi riêng dữ liệu đăng dùng lại MP4 |

### Nguyên tắc kiểm tra điểm cắt

Bộ lọc tìm ký tự lạ, ngoại ngữ đột ngột, dòng ngắn, lời rời rạc, tốc độ đọc cao, mốc chồng, dấu hiệu quảng cáo, giới thiệu, tóm tắt và danh đề. Nó đối chiếu một phần lời ở các tập kề nhau. Nếu có track thoại đã lưu và đúng nguồn, hệ thống so mốc, so chữ khi cùng tiếng. Mức Cao, Vừa, Thấp là phân loại theo quy tắc, chưa phải xác suất đã hiệu chuẩn.

Tối đa 12 vùng ưu tiên mỗi tập được lấy mẫu ảnh trước, giữa và sau cùng mức âm. Phân loại nhạc Sherpa dùng cửa sổ tối đa 245 giây hoặc 25% mỗi đầu nếu phim đủ dài. Chữ ngoại ngữ, “Ừ”, khoảng lặng, thay đổi hình hoặc thời điểm kết thúc sub cuối không đủ để cắt riêng rẽ. Những trường hợp thiếu căn cứ được giữ kèm cảnh báo. Review có thể tự bỏ nhãn xác định rõ và vùng chương phù hợp nhạc khi không có thoại. Mẫu đã xác nhận từ ảnh 278 câu có quy tắc riêng đối chiếu thời gian và chữ Nhật để nhận ra 15 câu đầu. Có thể khôi phục tại Đầu & đuôi. Thuyết minh và Vietsub mặc định không cắt hình theo gợi ý.

Bộ kiểm tra kỹ thuật không thể tự khẳng định cảnh hậu danh đề hay một tên nhân vật hoàn toàn đúng nghĩa. Đặc biệt nên xem lại khung im lặng quan trọng, câu trích dẫn và tên riêng khi ASR hoặc dịch tự động có chất lượng thấp.

## 4. Kết quả kiểm thử thực tế

Môi trường Linux CPU với Python 3.12, FFmpeg, Piper VAIS, Tesseract tiếng Việt và Chromium. Không có bộ phim thật 10–12 tập do người dùng cung cấp. Video dùng trong các bài đo là dữ liệu tổng hợp để kiểm tra kỹ thuật.

| Tình huống đã chạy | Kết quả quan sát |
| --- | --- |
| Upload ngược thứ tự 10 video và 10 SRT cùng tên | Chromium hiển thị 10 thẻ đúng thứ tự số, nhận đủ 5 câu mỗi tập. Ba lựa chọn trên trang chính. Kiểm tra cả chiều rộng 393 px |
| Lấy sub một lần | Hai MKV có SRT nhúng được trích 2 lần cho 2 tệp. Chạy lại, cắt, xuất, đổi thông tin đăng và xuất lại vẫn chỉ có 2 lần gọi trích |
| Lỗi tập 2 ở bước kiểm tra | Thử 3 tập với lỗi chủ động. Không có tập nào sang bước phân tích. Sau sửa chỉ thêm một lượt kiểm tra đúng tập lỗi |
| Câu ngắn, ngoại ngữ, credit và hậu cảnh | Thử “Ừ”, tên Harry, chữ Hán, nhãn Nhật và lời sau credit. Câu hợp lệ và phần sau nhãn được giữ để duyệt. Thử nhạc trùng chương có thoại cũng giữ lại |
| Sửa riêng một đoạn OCR | Tesseract thật đọc “Cậu nhìn thấy gì?” tại 4–7 giây, giữ hai câu cạnh bên và toàn bộ mốc ngoài vùng chọn |
| Thử Whisper Tiny tại máy | Nghe giọng Piper tiếng Việt, dùng lại kết quả và nhận dạng lại riêng câu 1 thành công về kỹ thuật. Có lỗi nhận dạng tên và từ. Đây không phải kiểm chứng độ chính xác ASR |
| Mạch truyện | Kiểm tra chấm điểm đối đáp ngắn so với tình tiết có quyết định và phát hiện. Thuật toán chọn cảnh có thể lấy sự kiện đủ 12 tập trong thử nghiệm mô phỏng. Chất lượng văn phong AI dài chưa đo trên phim thật |
| Sửa lời, mốc, tốc độ | Hai tệp thử ở chế độ Review. MP4 dài 3,542 giây, sửa lời và điểm vào tập 1 thành 4,875 giây, đổi tốc độ giọng sang 1,19 thành 4,625 giây. SRT mới chuyển câu ở 2,875 giây và kết ở 4,625 giây. Đã tạo được bản thử 360p |
| Xuất MP4 và SRT ghép | Cắt hai vùng ở tập 1, kiểm tra mốc đầu tập 2 bằng thời lượng mới của tập 1, so hai luồng âm/hình và giải mã MP4. Đạt |
| Thông tin đăng | Đổi hashtag và từ khóa riêng, lưu rồi mở lại. Thử đổi tiêu đề và bìa, nội dung MP4 trước và sau giống nhau từng byte |
| Ba chế độ | Review dùng câu trích nguồn và Piper thật, Thuyết minh đọc lời Việt, Vietsub giữ lời Việt. Đã xuất ghép, xuất riêng và thử SRT không render. Test dịch phần thay đổi dùng hàm dịch giả lập, chưa chấm mô hình dịch thật |

Bộ kiểm thử Python ghi nhận **634 mục, 633 đạt và 1 bỏ qua**. Mục bỏ qua là mô-đun clone CPU 6.1 đã ngừng áp dụng. Có 15 bài trong tests/test_batch741.py. Bộ kiểm tra logic web cũ có 19 bài đạt. Hai kiểm thử cũ được cập nhật để phản ánh trang chính 7.41 và hành vi mới của nhãn cuối phim. Giao diện 7.40 được kiểm tra ở đường dẫn nâng cao. Kết quả trên áp dụng cho đúng môi trường thử.

### Thời gian của một lượt xử lý 12 nguồn ngắn

Mỗi tệp 18 giây, tổng cộng 216 giây, hình mẫu 640 × 360, tốc độ 24 khung/giây, SRT đã có 5 câu mỗi tập. Chế độ Review trích lời nguồn, giọng Piper thật, bật chuyển mờ và che dải chữ. Bộ ghi hình libx264 chạy trên CPU. Phép đo bắt đầu sau khi nạp video và gắn SRT.

| Công đoạn | Thời gian | Phạm vi |
| --- | ---: | --- |
| Dùng lại phụ đề | 0,039 giây | Kiểm tra dữ liệu đã có, không gồm nhận dạng giọng |
| Kiểm tra đầu và đuôi | 3,928 giây | Lấy mẫu vùng nghi ngờ. Nguồn ngắn chưa đạt ngưỡng chạy phân loại nhạc |
| Phân tích cảnh | 9,380 giây | Tìm mốc chuyển và dẫn chứng |
| Chọn lời | 0,020 giây | Trích nguồn, không gọi AI viết bài |
| Tạo giọng | 4,612 giây | Piper VAIS |
| Timeline | 0,035 giây | Tính mốc theo khung và giọng |
| Tạo bản duyệt | 0,732 giây | Bìa, nội dung và kiểm tra |
| Đối chiếu lại sau duyệt | 0,151 giây | Kiểm tra trạng thái 7 bước trước |
| Xuất | 5,807 giây | Mã hóa, kiểm tra tệp và đóng gói |

Tổng thời gian tác vụ **24,704 giây**. Luồng hình dài 22,833333 giây, luồng tiếng 22,833 giây. Đã kiểm tra 14 liên kết tải và giải mã toàn bộ MP4 mẫu. Không tính thời gian người dùng xem, chọn hay tải tệp. Dữ liệu thử chỉ đủ làm clip ngắn. Không thể suy ra thời gian dựng phim dài, độ chính xác cắt toàn bộ trailer hoặc chất lượng kịch bản của một mùa từ kết quả này.

## 5. Ưu tiên tối ưu tiếp theo

| Mức | Vấn đề và căn cứ | Cải thiện | Lợi ích dự kiến | Chi phí và ảnh hưởng | Tình trạng |
| --- | --- | --- | --- | --- | --- |
| P0 | Nhãn cuối từng kéo theo phần còn lại | Bảo toàn vùng chưa chắc, thêm kiểm tra đoạn sau, đối chiếu nguồn và xem ±3 giây | Giảm mất kết mở | Tăng số đoạn phải xem thủ công | Đã làm |
| P0 | Lấy lại và xử lý lặp khi lỗi | Lưu kết quả theo công đoạn và dấu nguồn. Chỉ nhận dạng lại khoảng đã chọn | Giảm đọc lại video, không buộc tải lại cả lô | Tốn đĩa cho lịch sử và kết quả trung gian | Đã làm |
| P1 | Tách cảnh chiếm 9,38 giây ở lần đo | Ghi nhớ cảnh theo nguồn, quét nhanh 6 khung/giây, có thể tắt để quét kỹ | Giảm đọc cảnh nhiều lần | Có thể bỏ sót chuyển cực nhanh khi quét thưa | Đã làm |
| P1 | Xuất tốn 5,807 giây | Dùng lại đoạn hình và MP4 khi phù hợp, mã hóa GPU tùy chọn, thử 360p | Giảm thời gian chỉnh bìa và dò chữ | Đoạn trung gian chiếm đĩa. Đổi nội dung vẫn cần ghép và có thể phải mã hóa lại bản cuối | Đã làm, GPU cần thử trên máy đích |
| P1 | Piper tốn 4,612 giây | Lưu âm từng câu. Giới hạn một đến ba tập chuẩn bị song song theo CPU và RAM | Giảm tạo lại toàn bài | Có thể thiếu RAM khi nhiều mô hình chạy đồng thời | Đã làm |
| P1 | Tiny nghe sai tên trong bài giọng Việt | So sánh các mẫu lớn hơn với vài phút phim có bản chép chuẩn, lập bảng tên theo tập | Giảm sửa tên thủ công | Cần RAM và thêm thời gian chạy | Đã có chọn mẫu, cần đo sai số trên phim |
| P2 | Chưa có bằng chứng về viết và dịch dài | Đo riêng thời gian Ollama, M2M100, số lượt sửa theo nhóm cảnh và mức nhất quán qua 3 tập liên tiếp | Chọn cấu hình phù hợp cấu hình máy, tránh rút bớt ngữ cảnh mù quáng | Cần tải đúng mô hình và có bộ phim thực để đối chiếu | Đề xuất tiếp theo |
| P2 | Phim dài sinh nhiều dữ liệu trung gian | Thêm màn hình dung lượng từng lô và dọn có chọn lọc bản cũ sau xác nhận | Giảm đầy đĩa | Xóa bộ nhớ đệm làm lần sau phải dựng lại | Chưa tự xóa dữ liệu |

## 6. Giới hạn và cách xác minh trên máy đích

- Chưa chạy trực tiếp tệp BAT trên Windows, GPU NVENC/QSV/AMF, Ollama hoặc Gemini viết dài, M2M100 dịch thật hay giọng clone trên laptop của bạn. Các phần này phụ thuộc bộ cài, trình điều khiển, model và tài nguyên tại máy đích.
- Cách kiểm tra nhanh sau khi cài là chạy KIEM_TRA_741.bat. Tiếp theo tạo lô 2 tập, ưu tiên một tập có cảnh hậu credit và một tập có chữ Nhật hoặc Trung xen trong sub Việt. Thử đổi một câu, nghe thử, duyệt và kiểm tra dòng đầu tập sau trong SRT ghép. Mở lịch sử từng bước để so lần đầu và lần chạy lại.
- Khi thử AI, dùng 2–3 tập liên tiếp có tên nhân vật chuẩn. Đối chiếu trực tiếp câu mở đầu, trích dẫn quan trọng, quan hệ nhân vật và cảnh cuối. Tên chưa có nguồn cần người biên tập xác nhận trước khi đăng.
- Dùng trạng thái lô mới ở trang chính. Các thao tác trong trình nâng cao cũ không đồng bộ toàn bộ lịch sử biên tập của lô mới. Sau khi đổi nguồn hoặc phụ đề ở đó, quay lại lô và cập nhật bản duyệt.
- Lần tạo các thẻ sau upload dùng ảnh tĩnh từ video. Nếu trình duyệt không phát được định dạng gốc, Studio có thể dựng đoạn xem tạm 360p. Đầu ra lô mới được chuẩn hóa 24 khung/giây. Dùng bản thử trước khi chốt cỡ chữ nếu video nguồn có khung dọc hoặc chữ gốc cao.
