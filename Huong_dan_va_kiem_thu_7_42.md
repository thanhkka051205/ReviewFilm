# Auto Review Studio 7.42

**17/12/2026 · Hướng dẫn cập nhật, xử lý lỗi và kiểm thử**

Bản 7.42 nâng cấp từ mã nguồn 7.41. Màn hình chính tại / có ba chế độ. /tools739 và /classic là giao diện cũ để mở dự án trước đây, vẫn có thao tác lấy lời gốc. Dùng trang chính cho quy trình lấy tiếng Việt bên dưới. Tên các tệp batch741.py, output741.py, đường dẫn API và thư mục dữ liệu _741 được giữ để đọc dữ liệu cũ.

## 1. Sửa ngay trường hợp Kyoufu Collector

1. Đóng Studio và sao lưu thư mục hiện tại. Giải nén vào thư mục mới. Để cập nhật tại D:\auto_movie_review, chép **nội dung bên trong** Auto_Review_Studio_v7_42 vào nơi chứa run_ui.bat. Giữ nguyên .venv, .env, du_an, bộ giọng, mô hình và các thư mục do bạn tự thêm. Tránh giải nén lồng thêm một tầng thư mục.
2. Với máy đang dùng bản trước, chạy **CAI_OCR_742.bat**. Trình cài dùng thư viện trong ZIP cho CPython 3.12 Windows x64 và không sửa môi trường Paddle. Khi cần tạo .venv mới hoặc khi dùng phiên bản Python khác, máy cần mạng. Tệp kiểm tra phải báo đã mở được năm bộ ngôn ngữ và đọc được chữ Việt từ clip thử. Nếu dùng máy mới, cài Python 3.12 x64 và chạy **CAI_OFFLINE_742.bat** khi còn mạng để chuẩn bị thêm các phụ thuộc, Piper và Ollama. TAI_WHISPER_741.bat vẫn dùng khi cần nghe thoại.
3. Mở **run_ui.bat**, vào địa chỉ in trên cửa sổ chương trình, thường là http://127.0.0.1:7860. Nhấn Ctrl+F5 nếu còn giao diện cũ. Có thể dùng lại video đã tải. Khi mở lô 7.41, chương trình yêu cầu kiểm tra lại đầu ra tiếng Việt và giữ các tệp cũ trên đĩa.
4. Trong **Thiết lập**, tên lấy từ bộ phim đầu tiên. Với Film_Kyoufu Collector Tập 1 VietSub HD - Animet.mp4, tên đề xuất là Kyoufu Collector. Bấm **Hồ sơ có sẵn**, kiểm tra thông tin rồi lưu.
5. Để xử lý đúng ảnh lỗi, đặt **Lấy phụ đề → Chữ trên hình · OCR**, **Chữ trên màn hình → Việt**, **Bộ đọc chữ → FFmpeg + Tesseract 7.42**, **Vùng OCR → Phía dưới**. Khi phim có chữ dọc hoặc chữ nằm cao, thử Toàn khung hình. Nếu chữ trên hình thực sự là Nhật, chọn Nhật hoặc Tự dò. Ngôn ngữ thoại và ngôn ngữ chữ có thể khác nhau.
6. Bấm **Lưu thiết lập** rồi **Lấy sub toàn bộ · tiếng Việt**. Không cần chọn OCR và thoại nếu chỉ muốn lấy chữ đã dịch trên phim. Khi muốn nghe đối chiếu cả hai nguồn, chế độ OCR và thoại đòi hỏi cả hai thành công.
7. Mở **Phụ đề** từng tập. So sánh SRT gốc chưa dịch với Vietsub theo mốc phim gốc. Bấm Xem cảnh ở câu nghi sai. Nếu lô cũ lưu thiết lập riêng, mở Nguồn riêng cho tập này và sửa nguồn ở đó. Bấm Lấy lại riêng tập này để thay kết quả nhận dạng của đúng tập đó. Chỉnh một câu Việt và lưu sẽ giữ riêng lời gốc.
8. Bấm **Chạy đến bước duyệt**. Nếu có lỗi, mở tập bị đánh dấu, xử lý nguyên nhân rồi chạy lại. Đến màn hình duyệt, kiểm tra đầu và đuôi, lời đọc, tên, giọng, ảnh bìa, tiêu đề, mô tả, hashtag và thẻ video trước khi xuất.

## 2. Đối chiếu bản cũ và nguyên nhân

Đã so sánh mã 7.39 CIT, 7.40 và 7.41. Năm tệp hardsub731.py, subtitle732.py, vse_bridge732.py, vse_fast734.py và narration739.py giữa 7.39 và 7.41 giống nhau từng byte. Đổi ngược phiên bản vẫn có thể gặp lỗi cũ.

| Phần đã lần theo | Phát hiện | Thay đổi |
| --- | --- | --- |
| script_generator.py, hardsub731.py | Có sẵn đường cắt vùng chữ bằng FFmpeg một lượt, dùng cho OCR cục bộ và đường đọc ảnh Gemini lấy mẫu thưa | Dùng lại cách lấy khung và vùng hình. screen742.py chạy Tesseract trực tiếp, nhận dạng màu sáng, đọc thang xám dự phòng, thử năm bộ chữ và ghi nhớ theo ảnh |
| subtitle732.py, vse_bridge732.py | Khi VSE có mặt, tự động thường ưu tiên VSF. Ảnh báo cả hai bộ giải mã không có dữ liệu và một tập quá hạn. Không có nhật ký gốc để xác định lỗi bên trong tệp EXE trên máy bạn | Bộ đọc mặc định trên giao diện mới bỏ qua VSF. Có thể chọn Paddle trực tiếp. Nếu chọn VSF cũ và nó lỗi, đường mới thử bộ đọc trực tiếp. Phát hiện VSF đứng theo mốc ảnh sau 110 giây mỗi lượt dò. Không tự bỏ qua lỗi giải mã nguồn đã xác nhận |
| vse_fast734.py · SampleReader | Khoảng mẫu cuối dài dưới nửa bước khiến FFmpeg có thể trả ít hơn một ảnh so với phép tính làm tròn lên | Dùng eof_action=pass. Nếu thiếu đúng một ảnh, thử đọc vùng cuối độc lập. Không ghép ảnh giả thay ảnh thiếu. Thiếu nhiều ảnh sẽ báo lỗi |
| workflows739.py, batch741.py | Việc nhận dạng có thể lưu lời gốc Whisper. Bước 1 trước đây chỉ lấy nguồn, bước 4 mới xử lý dịch ở một số chế độ | Bước 1A thu đủ nguồn tất cả các tập, bước 1B kiểm tra và Việt hóa cả lô. Chỉ khi đạt mới mở bước 2. Giữ bản gốc để đối chiếu và tái sử dụng |
| narration739.py, output741.py | Bản 7.39 tách lời theo dấu câu, tạo giọng và đo WAV. 7.41 có thêm căn giọng theo vùng phim | Dùng cách chia câu cũ cho kịch bản chữ. Bản dựng theo lô đo giọng, giữ thứ tự và đồng hồ nguồn khi thuyết minh. Lời Việt được dùng trước khi tạo giọng |
| web/app741.js, movie742.py | Tên file chứa tiền tố, số tập và tên trang. Thiếu màn hình điền hồ sơ có dẫn nguồn | Tách tên, sửa tự do, tra theo tên và năm, chỉ điền trường trống. Liên kết và hồ sơ đi vào Ho_so_phim.txt trong gói xuất |
| editing742.py, storyboard742.py | Thiếu đường dựng trực tiếp từ lời thô và ảnh, đầu ra cũ đổi tốc độ khung hình | Thêm dựng ảnh theo thứ tự tên, viết lại theo cảnh, màu, khung, chuyển động và MKV giữ luồng hình gốc |

### Thứ tự chọn nguồn và biện pháp dự phòng

- Ở chế độ tự động, Studio ưu tiên SRT đã nhập đúng tập và rãnh văn bản nhúng, ưu tiên rãnh Việt. Khi tên phim có Vietsub nhưng rãnh nhúng là ngoại ngữ, chương trình thử tìm chữ Việt trên hình. Thiếu rãnh văn bản, Studio thử OCR rồi mới tới Whisper. Giao diện cảnh báo khi phải thay OCR bằng lời nghe.
- Bộ đọc trực tiếp dùng [Tesseract](https://github.com/tesseract-ocr/tesseract), [tesserocr](https://github.com/sirfz/tesserocr) và [tessdata_fast](https://github.com/tesseract-ocr/tessdata_fast). Bộ dữ liệu năm ngôn ngữ và wheel Windows 3.12 nằm tại vendor/ocr742. Chọn đúng ngôn ngữ nếu có sẵn thông tin. Bản Tự dò so sánh một số khung có khả năng chứa chữ. Khung nhiều chữ nhiều ngôn ngữ, chữ chạy, phụ đề màu, phông cách điệu và hình nền nhiều chi tiết có thể khiến nhận dạng nhầm.
- Với Paddle, cần môi trường [VSE](https://github.com/YaoFANGUK/video-subtitle-extractor) đã cài. Dùng setup_subtitles_offline.bat nếu muốn cài phụ thuộc này. Đường Paddle trực tiếp đọc ảnh qua PaddleOCR, bỏ qua khâu dò bằng VideoSubFinder. Nên chọn ngôn ngữ rõ ràng cho Paddle. Khi buộc dùng Paddle riêng, Tự dò mặc định sang Việt.
- Phụ đề chữ trên hình được ước lượng theo bước 0,75 giây khi chọn Nhanh, 0,5 giây khi Cân bằng và 0,25 giây khi Kỹ. Chữ ngắn hơn khoảng quét có thể lọt. Nên thử vùng có lời thoại thật, câu ngắn và đoạn kết. Tăng chất lượng chỉ ở tập cần thiết. Nhật ký lấy mẫu lưu trong _subtitle732/screen742.json.
- Nếu chữ khó đọc, lấy SRT hợp lệ từ nhà phát hành hoặc chỉnh bằng [Subtitle Edit](https://github.com/SubtitleEdit/subtitleedit), sau đó dùng Nhập SRT / VTT / ASS ở đúng tập. Có thể nạp đồng thời Tap 01.mp4 và Tap 01.vi.srt. Dùng [faster-whisper](https://github.com/SYSTRAN/faster-whisper) khi phim không có chữ. Khi nhập SRT từ bên ngoài, kiểm tra đúng bản phim, phần mở đầu và thời lượng trước khi ghép.


## 3. Dịch đủ tệp và tra cứu phim

### Thiết lập một lần

Trong .env cùng thư mục với run_ui.bat, điền GEMINI_API_KEY nếu sử dụng Gemini và OPENAI_API_KEY nếu sử dụng OpenAI tìm web. Không gửi khóa vào chat hoặc ô kịch bản. Khởi động lại ứng dụng sau khi sửa. Hai tùy chọn mô hình của chức năng mới là GEMINI_SUB_MODEL và OPENAI_LOOKUP_MODEL. Khi chưa đặt, chương trình dùng gemini-3.6-flash và gpt-5.4-mini. Có thể thay bằng mô hình hỗ trợ chức năng tương ứng mà tài khoản được phép dùng. API có thể phát sinh phí. Hai kết nối mới dùng khóa đầu tiên trong biến tương ứng. Việc chọn AI viết kịch bản Review trong bảng điều khiển cũ vẫn có thiết lập xác nhận hạn mức riêng.

### Khi sub có ngoại ngữ

1. Chọn **Khi có ngoại ngữ → Gemini · toàn bộ SRT theo tập** và bật **Cho phép gửi SRT**. Lưu thiết lập cho lô. Không có khóa hoặc chưa cho phép thì bước dịch dừng rõ lý do và giữ nguồn. Bạn vẫn tải được SRT gốc để đối chiếu. Có thể chọn Ollama hoặc M2M100 đã cài để dịch cục bộ.
2. Ở bước 1B, viet742.py nhận diện ngôn ngữ trên chính lời thu được. Bản Việt được giữ, một số nhãn phổ biến như nhạc và giới thiệu tập sau được chuẩn hóa cục bộ. Dòng cực ngắn hay một tên nước ngoài không tự làm mất cảnh. Câu cần dịch được yêu cầu theo số thứ tự.
3. providers742.py gửi **toàn bộ văn bản SRT chuẩn hóa của một tập**, bao gồm số câu và mốc, trong yêu cầu Gemini cùng tên phim, danh sách nhân vật và bảng tên. Video, âm thanh và ảnh không được tải lên để dịch phụ đề. Tệp tối đa 1,5 MB sau chuẩn hóa. Đầu ra chia nhóm tối đa 320 câu, nên tệp 278 câu có thể dịch trong một lượt. Nếu cần nhiều lượt, mỗi lượt đều có toàn bộ SRT và có thể tăng chi phí. Phản hồi chạm giới hạn đầu ra được chia nhỏ hơn.
4. Chương trình kiểm tra đủ mã, đúng thứ tự, không trống và dấu hiệu sót ngoại ngữ, sau đó gắn lại mốc đã đọc từ máy. Nhóm thành công được lưu riêng. Sửa chữ Việt không yêu cầu gửi lại cả phim. Thay dữ liệu nguồn, mô hình, tên phim hoặc bảng tên có thể cần dịch lại để giữ nhất quán. Dịch hoàn tất về kỹ thuật chưa đảm bảo đúng ngữ nghĩa, cần đối chiếu xưng hô, tên và những câu then chốt.
5. Giữ riêng SRT_goc_chua_dich.srt và Vietsub_theo_nguon.srt theo phim gốc. Sub có hậu tố _theo_ban_dung.srt theo thành phẩm sau cắt. Thông tin bộ lọc trailer và vùng cắt làm việc trên mốc nguồn.

### Các nút hồ sơ phim

- **Hồ sơ có sẵn** dùng dữ liệu kiểm tra trước về Kyoufu Collector và các tên tương đương. Có một hồ sơ đi kèm. Bối cảnh, nhân vật Fushigi Senno, Jimmy và Himitsu được đối chiếu với [NHK – Fushigi](https://www.nhk-character.com/chara/kyoufucollector/character?id=fushigi), [NHK – Jimmy](https://www.nhk-character.com/chara/kyoufucollector/character?id=jimmy), [NHK – Himitsu](https://www.nhk-character.com/chara/kyoufucollector/character?id=himitsu) cùng [thông tin tác phẩm](https://www.designwave-inc.jp/archives/kyoufucollector/).
- **Google qua Gemini** gọi Gemini có công cụ tìm kiếm Google. **OpenAI · tìm web** sử dụng Responses API có web_search. Chỉ gửi tên và năm bạn đang tra, kèm hướng dẫn lấy hồ sơ. Có thể dùng tên tiếng Nhật hoặc tiếng Anh khi phim trùng tên. Mở các nguồn trước khi lưu. Các trường đã nhập không bị ghi đè, kể cả khi đổi tên phim. Khi chuyển sang một phim khác, hãy dùng lô mới hoặc xóa các trường của phim cũ trước khi tra.
- **Google AI Mode** mở trang tìm kiếm trong trình duyệt. Nút này không tự đọc nội dung trang hay tài khoản của bạn. Tự điền dùng hai nút API hoặc hồ sơ cục bộ.
- Chỉ chấp nhận kết quả có tên hoặc bí danh khớp, năm tương thích khi đã nhập và có nguồn trả về. Kiểm tra này không xác minh độc lập từng chi tiết của AI. Dữ liệu thiếu có thể để trống. Khi xuất nhiều phim khác nhau, nên lập lô riêng cho từng bộ vì bảng tên và bối cảnh được dùng chung.

Tài liệu kết nối gồm [Gemini generateContent](https://ai.google.dev/api/generate-content), [Google Search](https://ai.google.dev/gemini-api/docs/google-search), [đầu ra có cấu trúc](https://ai.google.dev/gemini-api/docs/structured-output) và [OpenAI web search](https://developers.openai.com/api/docs/guides/tools-web-search/).

## 4. Kịch bản, dựng phim và thuyết minh

| Mục đích | Cách thực hiện | Kết quả |
| --- | --- | --- |
| Tạo từ lời thô và ảnh | Thuyết minh video → Dựng phim từ kịch bản và ảnh của bạn → nhập lời và ảnh đánh số theo thứ tự → Tạo video nguồn từ ảnh → Mở bàn dựng | Nguồn 1280 × 720 ở 24 fps. 1–120 ảnh tĩnh PNG, JPEG hoặc WebP, tối thiểu một câu mỗi ảnh. Ghép ảnh theo nhóm câu, chưa tự sinh cảnh quay mới |
| Dùng lời mới với video | Kịch bản → Nhập kịch bản thô hoặc SRT lời đọc → Dùng kịch bản cho tập này | Bản văn bản chia câu và phân bổ theo số từ. SRT dùng mốc đã chỉ định. Lời trước lưu trong lịch sử phụ đề. Xem kỹ mốc nhận được trước khi dựng |
| Viết lại theo nhịp drama | Chọn Thuyết minh hoặc Review. Bật xác nhận quyền dùng nguồn và chọn Ollama hoặc Gemini ở Chỉnh lời theo nhịp drama | Từng nhóm tối đa 8 cảnh có lời hiện tại, dẫn chứng và ngữ cảnh trước. Giữ số dòng, không đổi mốc. Câu trích không có trong dữ liệu tương ứng bị từ chối. Nếu dùng Gemini, cần bật quyền gửi lời. Model vẫn có thể hiểu sai nhân vật |
| Giữ hình 1:1 | Thuyết minh hoặc Vietsub → xuất riêng → xác nhận quyền dùng nguồn → 1:1. Giữ màu và khung gốc, cắt thẳng, tắt che chữ, không loại khoảng nào | FFmpeg chép luồng hình vào MKV, trộn âm theo thiết lập, thêm rãnh SRT Việt có thể tắt và tệp SRT riêng. Có thể viết lại lời rồi giữ hình gốc. Âm thanh và vỏ tệp được tạo lại. Đây không phải công cụ tái quay phim bằng AI |
| Dựng MP4 | Chọn giữ trọn khung hoặc cận trái, giữa, phải, tiến chậm. Chọn tông ấm, lạnh hoặc đen trắng. Ở Review có thể đổi riêng trong từng câu ở Kịch bản | Màu và bố cục được áp dụng trong bản thử 360p và khi xuất MP4. Nguồn có chữ cứng có thể cần dải che ở cuối hình. Crop có thể cắt nhân vật nên duyệt từng cảnh |
| Review bộ phim | Đặt tên và vai trò, chọn thể loại, ghép tập và thời lượng mục tiêu. Chạy đến bước duyệt | Lọc tình tiết, chọn tuyến, viết, tạo giọng, căn timeline, kiểm tra kết quả. Dùng Trích lời nguồn để thử khi chưa có model viết |

## 5. Việc đã thử và giới hạn

Bộ kiểm thử Python có **651 bài, 650 đạt và 1 bỏ qua** trong 123,608 giây. Bài bỏ qua là mô-đun clone CPU 6.1 cũ. Toàn bộ 17 bài của tests/test_batch742.py đạt. Các phép thử thực hiện trên Linux CPU, Python 3.12, FFmpeg, tesserocr, Piper VAIS và Chromium. Hai ảnh lỗi là dữ liệu tham chiếu. Không có ba tập gốc, vse.log hoặc vse_vsf734.log trên PC nên chưa xác định được nguyên nhân cụ thể khiến bộ giải mã Windows thoát mã 4294967295.

| Tình huống đã chạy | Kết quả |
| --- | --- |
| Lỗi 3.006/3.007 | Tạo video 24 fps khoảng 1.503,042 giây. Bộ lọc cũ trả 3.006 ảnh. Bộ đọc mới lấy được 3.007 ảnh và đọc được ảnh cuối. Thử thiếu nhiều ảnh vẫn báo lỗi |
| OCR dài qua giao diện máy chủ | Tệp thử 448 × 252 trong hơn 25 phút có một câu Việt lặp lại 301 lần. Nhận đủ 301 lần, đến giây 1.503,042. Bước 1 mất 6,541 giây, lần hai 0,007 giây. Có tới 3.000/3.007 ảnh trùng được dùng lại, nên tuyệt đối không lấy con số này làm dự báo phim thật |
| Chữ trên hình năm ngôn ngữ | Năm clip ngắn cố định, không có phụ đề nhúng, nhận được chữ Việt, Nhật, Hàn, Trung giản thể và Anh bằng OCR trực tiếp. Một số dấu câu có khoảng trắng khác nguồn |
| Chặn sai ngôn ngữ và dịch cả tệp | Mô phỏng phản hồi API gồm đúng câu, sai mã, thiếu dòng, trả nguyên chữ Nhật. Thử tệp 321 dòng, cả hai lượt nhận đủ 321 dòng nguồn. Sửa một dòng Việt không gọi lại nhà cung cấp. Khóa trống hoặc chưa cho phép không được đánh dấu xong |
| Dựng và kiểm tra 1:1 | Năm clip ở chế độ thuyết minh, Piper thật, API dịch mô phỏng. Tất cả mã băm SHA-256 của chuỗi khung hình sau giải mã khớp nguồn. Có thêm bài thử tạo phim từ hai ảnh và xuất MKV |
| Giao diện | Chromium nhận 10 video và 10 SRT ngược thứ tự, thử sửa, duyệt, tải lại, kiểm tra chiều rộng 393 px. Luồng thứ hai nhập ảnh và lời, tra hồ sơ, giữ nguyên ô đã điền, sửa Vietsub, xuất MKV và mở lại thành công |
| Xuất MP4 có hiệu ứng | Thử tông ấm và tiến chậm. Hình 4,083333 giây, âm thanh 4,083 giây |
| Review 12 clip thử | Tổng 216 giây đầu vào, SRT có sẵn, trích lời và tạo giọng Piper. Xuất MP4 22,667 giây, kiểm tra 15 liên kết và giải mã. Máy đồng thời chạy kiểm thử khác. Chi tiết thời gian ở KET_QUA_KIEM_THU_7_42.json |

Chưa kiểm thử trực tiếp Windows BAT, GPU, bộ Paddle/VSF trên máy đích, Gemini hoặc OpenAI bằng khóa thật, chất lượng viết dài bằng Ollama hay tốc độ trên một mùa phim thật. Dữ liệu API trong kiểm thử được giả lập, không có tệp của bạn gửi đến các API này. Trình cài OCR có bài thử mở cả năm bộ chữ và đọc video mẫu trên chính máy đích. Chạy KIEM_TRA_742.bat sau khi cài đủ FFmpeg, Piper và OCR.

## 6. Lộ trình tiếp theo

| Ưu tiên | Vấn đề | Hướng xử lý | Tình trạng |
| --- | --- | --- | --- |
| P0 | VSF chậm và thiếu ảnh cuối | Dùng luồng trực tiếp, kiểm tra ảnh cuối, đối chiếu thời lượng, lưu theo ảnh | Đã triển khai. Khi hình thay liên tục mức dùng lại ảnh sẽ thấp |
| P0 | Thu thoại gốc nhưng chưa dịch | Giữ hai bản, dùng trọn ngữ cảnh SRT, chặn kết quả sai số câu, kiểm tra trước thuyết minh | Đã triển khai. Gửi lại toàn văn mỗi nhóm tốn thêm token với tập dài |
| P1 | Tên riêng và vai vế không nhất quán | Hồ sơ có nguồn, bảng tên, không ghi đè ô đã chỉnh | Đã triển khai. Cần người duyệt tác phẩm trùng tên |
| P1 | Dựng lại toàn bộ hình khi chỉ thay lời | Chép luồng hình khi đủ điều kiện, lưu giọng và đoạn đã tính theo dữ liệu dùng để dựng | Đã triển khai. MKV cần trình phát hỗ trợ sub mềm |
| P2 | Chữ động, viền mỏng, nhiều lớp chữ | Lấy mẫu thật từ nhiều tập, đo tỉ lệ lỗi ký tự và sai số mốc trước khi thêm mô hình phát hiện dòng chữ | Cần video mẫu và bản chép đúng để đo. Chưa tự xóa chữ gốc bằng AI |
| P2 | Ước lượng thời gian trên laptop | Đo riêng từng công đoạn với một tập thật và hai lượt chạy lại, ghi CPU, RAM, VRAM, số ảnh mới và câu dịch | Đã có lịch sử từng bước. Chưa có số đo trên laptop đích |

