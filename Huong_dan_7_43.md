# Auto Review Studio 7.43

**Bàn giao ngày 18/12/2026** · Mã đầy đủ dựa trên Auto_Review_Studio_Full_v7_42_Vietsub.zip. Đã đối chiếu thêm bản 7.39 và 7.41.

## 1. Chạy trên Windows

1. Đóng Studio. Sao lưu thư mục cũ, đặc biệt là .env, du_an, các bản thu và dự án đang dựng. Giải nén vào thư mục riêng, ví dụ D:\Studio743. Dùng Python 3.12 x64. Không chạy trực tiếp trong cửa sổ giải nén.
2. Chạy **BAT_DAU_743.bat**. Lần đầu cần Internet và dung lượng trống để cài Python packages, FFmpeg khi thiếu, Piper VAIS và Whisper Small nếu chưa có model. Gói có dữ liệu OCR năm ngôn ngữ, wheel OCR Windows 3.12 x64 và bộ nhận diện nhạc. Tệp cài cũ có số 740, 741, 742 vẫn là thành phần đang được gọi. Không đổi tên chúng.
3. Muốn dùng lại cấu hình thì chép .env cũ trước khi khởi động, giữ khóa riêng trên máy. Kiểm tra GEMINI_SUB_MODEL vì tệp cũ có thể vẫn ghi model khác. Sao chép du_an sang bản mới nếu cần mở lại lô. Giữ riêng bản sao cũ vì lần mở đầu có chuyển cấu hình. Không sao chép môi trường Python .venv giữa đường dẫn khác nhau.
4. Các lần sau mở **CHAY_STUDIO.bat**. Trình duyệt phải hiện 7.43. Nếu còn giao diện cũ, kiểm tra cửa sổ máy chủ đang chạy và nhấn Ctrl+F5. Dùng **KIEM_TRA_743.bat** để thử bộ viết, OCR, giọng Piper và xuất một lô video mẫu. Khi thiếu model, chạy lại bộ cài sau khi có mạng. Muốn đổi cỡ Whisper, chạy TAI_WHISPER_741.bat rồi chọn đúng mẫu trong Thiết lập.
5. Khi muốn viết hoàn toàn trên máy, cài Ollama cùng qwen2.5vl:3b hoặc qwen2.5vl:7b. Có thể dùng CAI_OFFLINE_736.bat. Dịch cục bộ bằng M2M100 cần bộ cài CAI_DICH_CPU_739.bat. Mỗi model có điều kiện sử dụng riêng. Không cần chạy hai máy chủ GitHub để dùng phần viết tích hợp.

## 2. Lấy phụ đề đúng nguồn

| Video đầu vào | Cách chọn |
|---|---|
| Có SRT, VTT hoặc ASS chuẩn | Chọn cùng video. Đặt trùng phần tên trước đuôi tệp hoặc vào Phụ đề, chọn tập rồi nhập riêng. Ưu tiên phụ đề đã kiểm tra. |
| Phim Nhật có chữ Việt trên hình | Chọn Chữ trên hình, ngôn ngữ chữ Tiếng Việt, vùng Phía dưới, bộ Tự động. Không ép giọng Nhật thành tiếng Việt trong Whisper. Nếu chữ ở trên, chọn Toàn khung. |
| Lồng tiếng Việt | Chọn Nghe thoại, ngôn ngữ nguồn Tiếng Việt. Chọn rãnh tiếng theo số từ 0 và model đã tải. Tự động nhận thêm dấu hiệu Lồng tiếng, Thuyết minh, Vietdub từ tên file. |
| Vừa có chữ vừa có thoại | Chọn OCR và thoại khi cần kiểm tra chéo. Cả hai phải hoàn tất. Tự động có thể dùng nguồn dự phòng khi OCR lỗi. |
| Chữ trên hình là ngoại ngữ | Chọn đúng chữ nguồn hoặc tự dò. Sau khi thu nguồn cho cả lô, Studio chuyển sang bước Việt hóa. Với Gemini, cả SRT của từng tập được gửi ở dạng văn bản, kèm yêu cầu dịch các mã câu tương ứng. Video không được gửi qua đường dịch này. |
| OCR rác như mẫu | Bật Phục hồi SRT Việt khi nhập bản hỏng. Xem bản trước và nhật ký ở Phụ đề. Khi cần trở lại, bỏ chọn phục hồi, lưu, rồi nhập bản trước. Ưu tiên đọc lại hình gốc khi còn phim. |

**Cấu hình Gemini** trong .env ở thư mục gốc, lưu rồi khởi động lại.

```dotenv
GEMINI_API_KEY=
GEMINI_SUB_MODEL=gemini-3.5-flash-lite
REVIEW_AI_RPM=6
```

Điền khóa riêng vào cuối dòng đầu. Chỉ đánh dấu xác nhận trong Thiết lập khi dự án thật sự thuộc Free Tier, chưa bật thanh toán và bạn đồng ý gửi dữ liệu phim cần thiết. Bản nâng cấp bỏ xác nhận cũ vì phạm vi gửi thêm dữ kiện cảnh. App không thể xác minh hóa đơn của tài khoản. Kiểm tra hạn mức tại [AI Studio](https://aistudio.google.com/rate-limit) và [bảng giá Google](https://ai.google.dev/gemini-api/docs/pricing). Các nút tra cứu web là thao tác riêng, có thể phát sinh phí. Không dán khóa vào nội dung phim.

Khi cần dịch 321 câu trở lên, mỗi yêu cầu vẫn có toàn bộ SRT nhưng lấy kết quả theo nhóm tối đa 320 mã. Cách này tăng lượng token đầu vào. Giới hạn văn bản hiện là 1,5 MB. Tệp vượt giới hạn bị báo rõ. Dữ liệu đã dịch được lưu theo nội dung, model, bảng tên và tập. Nếu quota chưa phục hồi, chọn dịch cục bộ đã cài hoặc nhập SRT Việt. Khi chưa đủ tiếng Việt, bước kế tiếp bị chặn. Dự phòng trích dẫn chỉ dành cho **viết review**.

## 3. Xử lý một bộ phim

1. Chọn một trong ba chế độ. Nạp đủ video rồi mở bàn dựng. Thẻ bên trái hiện thứ tự tự nhiên, cho phép lên xuống, xem trước và chọn từng tập. Kiểm tra SRT gắn đúng tên tập. Tên phim lấy theo tên tệp và sửa được.
2. Chọn xuất riêng hoặc ghép. Với 12 tập có thể đặt 60, 90 hoặc 120 phút cho cả bản tổng hợp. Đây là mục tiêu mềm. Khi đặt 0, công cụ dùng kế hoạch thời lượng của dự án. Lưu thiết lập.
3. Chọn **Lấy sub toàn bộ** nếu chỉ muốn xử lý đến bản tiếng Việt hoặc **Chạy đến bước duyệt** để đi tiếp tự động. Cả lô phải xong lượt thu nguồn rồi mới dịch, kiểm tra đầu đuôi, phân tích, viết, tạo giọng, dựng và kiểm tra. Số tập xử lý đồng thời từ 1 đến 3 tùy bước và tài nguyên. Viết nối tập được tuần tự hóa để giữ mạch.
4. Khi lỗi, xem tập báo đỏ, thay nguồn riêng nếu cần, lưu và chạy tiếp. Các bước hợp lệ dùng lại kết quả. Chỉ dùng Lấy lại riêng tập này khi muốn bỏ kết quả nguồn hiện tại. Sửa khoảng chọn trong tab Phụ đề để tránh chạy lại cả tập. Đổi thứ tự hoặc sửa nội dung có thể làm thay đổi ngữ cảnh của các tập sau.
5. Ở Đầu & đuôi, xem cả hình, âm thanh, lời trước và sau. Chỉ những khoảng có căn cứ rõ mới được đánh dấu cắt trong Review. Một câu ngắn, chữ nước ngoài hay khoảng trống sau câu cuối không tự tạo lý do cắt hết đuôi. Kiểm tra phần nối tập, sau credit và cảnh kết mở. Có thể chỉnh và khôi phục vùng cắt. Vùng tự động là quyết định dựng có thể đổi, tệp phim gốc được giữ.
6. Ở Kịch bản kiểm tra tên, lời đọc, nguồn đối chiếu, từ nghi ngờ và cảnh nháp. Chọn Cảnh để đổi phần giữ. Xem Timeline để kiểm tra mốc và nghe giọng. Ở Đăng video kiểm tra ảnh bìa, tiêu đề, mô tả, hashtag và thẻ video riêng. Lưu từng phần, chạy cập nhật trước khi xác nhận trong Duyệt & xuất.
7. Chọn xuất video có chữ, SRT hoặc cả hai. SRT tải trong Phụ đề theo nguồn. SRT đầu ra theo timeline đã dựng. Khi ghép, kiểm tra thứ tự tập trước khi duyệt. Thuyết minh giữ mạch hình, không có bước chọn tình tiết như Review. Vietsub bỏ tạo giọng. Nếu phim có chữ cứng cũ, có tùy chọn che dải dưới và chỉnh cỡ, viền, màu và lề. Kiểm tra để tránh che mặt hoặc thông tin trong cảnh.

## 4. Bộ viết và giọng đọc

| Lựa chọn | Phần thực thi |
|---|---|
| Tự động · AI Content Studio | Mặc định với lô mới. Chấm nhịp cảnh bằng Clip Intelligence và dùng generate_script của ExplainerEngine với bộ gọi model của Studio. Điểm ACS là gợi ý cục bộ dựa vào nhịp và diễn biến. |
| Movie Narrator | Dùng mô-đun mở rộng tình tiết thành lời kể bản 1.7.0, gồm góc kể, nhân vật trọng tâm và nhịp. Tình tiết đầu vào lấy từ phân tích của Studio. |
| Kết hợp | Dùng điểm cảnh và khung giải thích của ACS cùng lời nhắc mở rộng từ Movie Narrator trong một lượt sinh cho mỗi nhóm. |
| Studio 7.42 | Đường viết trước đây với bộ chuẩn hóa phản hồi bổ sung. Tùy chọn trích nháp và chuyển Ollama tự động chỉ dành cho các bộ tích hợp mới. |

Chọn mô hình độc lập với bộ viết. Ưu tiên Gemini trên lô mới. Khi bị giới hạn hoặc chưa cấu hình và đã bật dự phòng, Studio tìm Ollama cục bộ. Nếu không có kết quả đạt kiểm tra, tùy chọn trích nháp đưa câu nguồn vào đúng cảnh và đánh dấu. **Câu trích chưa phải kịch bản AI hoàn chỉnh.** Tắt tùy chọn trích nháp nếu muốn dừng khi còn thiếu câu. Nút viết lại cảnh trích nguồn dùng kết quả đạt kiểm tra đã lưu. Khi đổi bằng chứng hoặc đoạn nối trước đó, nhóm phụ thuộc có thể phải viết lại.

Sử dụng Piper VAIS để thử nhanh. Trong Thiết lập chọn Voicebox, bấm Nạp danh sách giọng, xem tên, mã, bộ máy và ngôn ngữ rồi chọn giọng Việt. Nhập một câu có tên nhân vật và bấm Nghe thử giọng. Không tự chọn hồ sơ đầu tiên. Voicebox cần setup_voicebox_offline.bat và model của hồ sơ đã tải. Danh sách có thể chứa nhiều giọng ngoại ngữ và hồ sơ chưa có trọng số. Chưa có giọng Việt thì dùng Piper hoặc VieNeu.

Chỉ các thành phần nêu trong bảng đã được tích hợp từ [AI Content Studio](https://github.com/naqashafzal/AI-Content-Studio) và [Movie Narrator](https://github.com/zcbacxc/movie-narrator). Phần tải video, đăng tự động, máy chủ riêng, chạy đua nhiều bản, bắt chước mẫu và hệ sinh cảnh của hai dự án không nằm trong bản tích hợp này. Xem vendor/SOURCES_743.md về nguồn và giấy phép. Tính năng xuất 1:1 giữ luồng gốc cho nội dung được phép sử dụng. Không bổ sung model tạo phim SD, H3, Happ hoặc Wan trong đợt sửa này.

## 5. Báo cáo kiểm tra và phần đã sửa

| Ưu tiên | Vấn đề và vị trí | Xử lý trong 7.43 |
|---|---|---|
| P0 | 7.39 chọn VSE nếu có, dự phòng Tesseract. 7.41 còn chung nhánh này. 7.42 thêm đọc trực tiếp nhưng screen742.py gom nhiều cụm sáng vào một vùng chữ. | screen742.regions, read_frame và ocr743.isolate tìm dòng chữ, giữ dấu và phần dưới của ký tự, ưu tiên chữ trắng. Dòng màu khác và nền phức tạp vẫn có thể sai. VSE là lựa chọn riêng. |
| P0 | Mẫu 935 mục lẫn rác và bản lặp. Phát hiện ngoại ngữ có thể kích hoạt dịch không cần thiết. | ocr743.recover và batch741.get_source thêm lọc theo cụm, số mảnh ngắn và ký tự lạ. Bản phục hồi lưu bản nguồn và nhật ký tách biệt. Không dùng kết quả loại mảnh để cắt video. |
| P0 | Dữ liệu Whisper hỏng, cắt câu giữa cụm từ, cảnh báo theo cả vùng dài. | subtitle732.listen_cached kiểm tra cấu trúc từng cửa sổ, tự nghe lại cửa sổ hỏng, lưu từ có độ tin cậy dưới 52%. script_generator._cues_from_word_segments điều chỉnh chỗ ngắt. audit741.alignment đưa cảnh báo vào câu giao nhau. |
| P0 | Cần mảng segments ở season_review730.write_selected. Có model trả mảng gốc, trường text, hoặc lồng script trong data. | writers743.normalize, render_prompt, run, season_review730.py. Kiểm tra ID, dẫn chứng, giới hạn chữ, số và trích dẫn. Lưu câu hợp lệ, sửa lỗi cấu trúc có giới hạn, không gán cảnh theo thứ tự đoán. Xác thực định dạng và đối chiếu nguồn không chứng minh mọi diễn giải đều đúng. |
| P0 | HTTP 429 trên đường Gemini của khâu dịch và viết. | providers742.post giãn nhịp, chờ theo Retry-After hoặc thông tin phản hồi, khóa các lần gọi mới trong khoảng chờ. Không tự chuyển trả phí. viet742.full_file giữ toàn bộ văn bản khi xin lại phần thiếu. |
| P1 | workbench_jobs739.py chuyển tiến trình thành chuỗi rồi studio_models.safe_error lại coi chuỗi như ngoại lệ. | Phân biệt thông báo tiến độ với lỗi và ẩn mẫu khóa. Thêm thông báo trường thiếu, tệp và dòng mã cho KeyError. Bổ sung kiểm tra tỉ lệ source, mã OCR và bộ nhớ đệm. Không có traceback gốc để quy lỗi KeyError trong ảnh cho duy nhất một trường. |
| P1 | web/app739.js nối trực tiếp các đối tượng. web/app741.js chỉ dùng danh mục tĩnh. | voicebox_local.voices chuẩn hóa hồ sơ, giao diện cũ hiện tên và giao diện chính chọn ID thực, nghe thử qua /api/check/sample. |
| P1 | Nhiều tập và dữ liệu cũ | batch741.run giữ hàng rào từng công đoạn. Mã 7.43 tách nhận dạng khỏi dịch, bổ sung khóa cache cho bộ viết và khởi tạo lại phiếu duyệt khi mở bản cũ. |
| P1 | Điểm cắt đuôi | Giữ kiểm tra audit741.audit và perform đã có, thêm cảnh báo mức tin cậy ASR. Kiểm thử giữ thoại sau credit, tên riêng và câu ngắn. Ngữ cảnh thiếu cần người duyệt quyết định. |

## 6. Kết quả đã chạy

Môi trường Linux CPU, Python 3.12, FFmpeg, Tesseract, Whisper Small, Piper VAIS. Không gửi file của người dùng tới dịch vụ AI. Đã đối chiếu mã cũ, ảnh lỗi và SRT. Chưa có video phim gốc, tệp log VSE hoặc traceback trên Windows.

- **664 ca** trong unittest, 663 đạt, 1 bỏ qua do bộ clone 6.1 cũ không nằm trong mã hiện tại. Thời gian 128,123 giây. 13 ca mới trong tests/test_batch743.py gồm lỗi 429, trả thiếu trường, thiếu câu, dừng khi không cho phép gửi, bộ nhớ đệm lỗi, giọng, khôi phục và tải bản trước.
- **Giao diện Chromium** nhận ba tệp theo thứ tự 10, 2, 1 rồi hiển thị 1, 2, 10, gắn SRT, đổi ba bộ viết và lưu Kết hợp qua tải lại. Dùng danh mục Voicebox mô phỏng 63 hồ sơ. Đã gọi Piper thật từ nút nghe thử và nhận WAV 24 kHz.
- **OCR và thoại** thử trên hai MP4 tự tạo. OCR tự dò đọc đúng bốn câu trên nền chuyển động, giữ “Ừ.”. Đã xuất cả video và SRT qua chế độ Vietsub. Với giọng Việt tổng hợp, Whisper Small nhận nhầm “chiếc chìa khóa” thành “trước chiều khóa”. Sau sửa, cụm “căn phòng” không còn bị tách giữa hai dòng thời gian. Luôn nghe lại tên và từ khóa, kể cả từ có điểm tin cậy cao.
- **Review** chạy 12 tập giả lập, mỗi tập 18 giây, SRT riêng. Chế độ nháp, không gọi LLM, có tạo giọng và xuất MP4 640 × 360. Kiểm tra 15 liên kết, giải mã hết video bằng FFmpeg, thời lượng hình và âm thanh đều 22,5 giây trong lượt cuối. Không suy rộng tỉ lệ rút gọn này sang phim thật.
- **Thuyết minh** chạy 2 video giả lập tổng cộng 36 giây. Đầu ra hình và tiếng đều 36 giây. Có giọng và kiểm tra giải mã.
- **Tình huống mô phỏng** gồm phản hồi Gemini hợp lệ, dạng mảng và dạng bọc, HTTP 429, chuyển sang Ollama, thiếu mã dịch, dùng lại kết quả có sẵn, dữ liệu hồ sơ Voicebox. Các thành phần GitHub được thực thi bằng Python. Chất lượng sinh văn của dịch vụ thật chưa được đo.
- **Chưa xác minh** cài đặt Windows, Voicebox thực, Gemini và Ollama thực, máy người dùng, tập Kyoufu dài 25:03, VSE và mốc cắt chính xác. Trên máy đích chạy KIEM_TRA_743.bat, sau đó thử một video chữ Việt và một video lồng tiếng, kiểm tra đầu giữa cuối, giọng, tên và vị trí chữ trước khi chạy cả mùa.

### SRT được gửi kèm

Mẫu có 935 mục. Qua API nhập tệp cục bộ với thời lượng giả lập 1.503 giây, kết quả tự động có 314 câu ứng viên. 459 mục được tách để xem lại, 162 mảnh được gộp vào nhóm. Lượt chạy lại dùng cache. File **mau743/Kyoufu_Collector_Tap_01_nhap_can_doi_chieu.srt** là bản biên tập bổ sung bằng tay, 220 câu, UTF-8 có BOM, đã đọc lại bằng trình phân tích SRT. Có 26 câu dưới một giây. Đã sửa một số từ theo ngữ cảnh nên cần so với hình thật. Bản này có khoảng trống và dừng ở 23:06,500. Không dùng mốc này để chốt điểm kết thúc. Kiểm tra riêng phần 22:39 trở đi. File gốc trong cuộc trò chuyện vẫn được giữ nguyên.

### Số đo và ưu tiên tối ưu

| Công đoạn trong lượt Review 12 tập mẫu | Giây |
|---|---:|
| Nhập nguồn và chuẩn bị tiếng Việt | 0,064 |
| Đầu và đuôi | 4,380 |
| Phân tích cảnh | 9,671 |
| Trích nháp | 0,027 |
| Tạo Piper | 3,677 |
| Timeline | 0,025 |
| Chuẩn bị bản duyệt | 0,767 |
| Xuất cuối, chưa tính các bước kiểm tra lại cache | 5,922 |

| Mức | Nút thắt | Biện pháp và trạng thái | Lợi ích và chi phí |
|---|---|---|---|
| P0 | OCR đọc lại nhiều nền hình | Đã sửa vùng dòng, bộ nhớ đệm từng ảnh và phát hiện rác. Tiếp theo thử giữ nhóm khung ổn định trên chính phim. | Ít rác và ít lượt dịch. Cần thêm dung lượng cache, có thể bỏ sót chữ kiểu lạ. |
| P0 | Gọi AI trùng và giới hạn dịch vụ | Đã lưu câu hợp lệ, chặn gọi dồn và cho phép dự phòng. Tiếp theo đo quota thực từng dự án. | Ít lần xin lại toàn nhóm. Gửi cả SRT vẫn tốn token, Ollama cần RAM. |
| P1 | Phân tích cảnh lâu nhất trên lô có SRT | Đã giữ cache và nhịp quét nhanh. Tiếp theo đo độ bỏ sót cảnh ngắn khi thay nhịp lấy mẫu trên phim thật. | Giảm đọc lại. Quét thưa có thể bỏ qua chuyển động nhanh. |
| P1 | Mã hóa và giọng đọc | Đã dùng lại WAV, thử GPU tùy chọn và giữ CPU dự phòng. Tiếp theo so sánh GPU với CPU trên máy đích. | Giảm thời gian nếu có phần cứng phù hợp. Phải kiểm tra chất lượng và lệch âm. |
| P1 | Tiếng Việt lẫn sai từ | Đã gắn cảnh báo và sửa theo khoảng. Tiếp theo đo sai số theo từ bằng bản chép đối chứng và model lớn. | Cần bộ nhớ và thời gian kiểm định, hạn chế nhầm tên và động cơ. |

Tham khảo [Tesseract](https://github.com/tesseract-ocr/tesseract), [faster-whisper](https://github.com/SYSTRAN/faster-whisper), [Subtitle Edit](https://github.com/SubtitleEdit/subtitleedit), [giới hạn Gemini](https://ai.google.dev/gemini-api/docs/rate-limits) và [đầu ra có cấu trúc](https://ai.google.dev/gemini-api/docs/structured-output). Subtitle Edit có thể dùng ngoài Studio để rà lại sub, sau đó nhập SRT đúng tập.
