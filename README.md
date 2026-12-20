# Auto Review Studio 7.44

**[Hướng dẫn chạy, báo cáo lỗi và kết quả thử](Huong_dan_7_44.md)**

Nếu đã có 7.43, xem phần cập nhật để mở lại lô cũ. Máy mới chạy BAT_DAU_744.bat. Mở lại bằng CHAY_STUDIO.bat. Bàn dựng có nút Dịch & AI, bảng sửa sub, Shotcraft và trình phát sau xuất. Video thử ở thư mục mau744. Dùng KIEM_TRA_744.bat để kiểm tra tại máy.

Các mục phía dưới dành cho phiên bản cũ.

## Lịch sử 7.43

**[Bắt đầu với 7.43, báo cáo sửa lỗi và kiểm thử](Huong_dan_7_43.md)**

Windows 64-bit, ưu tiên Python 3.12. Dùng BAT_DAU_743.bat cho lần đầu, CHAY_STUDIO.bat để mở lại. Dùng KIEM_TRA_743.bat để thử OCR, bộ viết và xuất video mẫu trên máy. Mở mau743 để nghe thử Piper và lấy bản phụ đề nháp. Giữ riêng bản gốc trước khi cập nhật.

## Lịch sử 7.42

**[Hướng dẫn cập nhật và kiểm thử 7.42](Huong_dan_va_kiem_thu_7_42.md)**

Máy đã cài Studio chạy CAI_OCR_742.bat rồi run_ui.bat. Máy mới dùng CAI_OFFLINE_742.bat khi có mạng. Để lấy chữ Việt trên hình, chọn Chữ trên hình · OCR → Việt → FFmpeg + Tesseract 7.42. Để dịch toàn bộ SRT, đặt GEMINI_API_KEY trong .env, bật quyền gửi SRT và lưu thiết lập. Chức năng mới nằm ở trang chính.

## Lịch sử 7.41

Đọc [báo cáo kiểm thử và hướng dẫn sử dụng 7.41](Bao_cao_va_huong_dan_7_41.md) trước khi chạy. Trên Windows, cài bằng CAI_OFFLINE_741.bat khi có mạng, mở run_ui.bat rồi dùng trang chính. Chọn Review phim, Thuyết minh video hoặc Dịch sub / Tạo Vietsub. Chọn đủ video và SRT, kiểm tra thứ tự, lưu thiết lập rồi bấm **Chạy đến bước duyệt**. Khi cần dừng ở bước phụ đề, dùng **Lấy sub toàn bộ**.

Các mục từ 7.40 trở xuống là tài liệu lịch sử. Bản nâng cao cũ ở /tools739 dùng quy trình cũ.

## Lịch sử 7.40 • Phim bộ và công cụ offline

Đọc [hướng dẫn 7.40](DOC_TRUOC_740.md) và [kết quả kiểm thử](KET_QUA_7_40.md). Trên Windows, chạy CAI_OFFLINE_740.bat một lần khi có mạng, sau đó mở run_ui.bat. Muốn dựng 12 tập, chọn Phim bộ → Thiết lập → 90 phút → Ollama trên PC + Piper. Các hướng dẫn phiên bản cũ bên dưới được giữ để tra cứu.

## Lịch sử 7.39 — PC & Android

Mở `run_ui.bat` trên PC, hoặc `run_android.bat` để dùng từ Android cùng mạng. CPU trên PC thực hiện xử lý.

Năm loại dự án: **Thuyết minh · Vietsub · Review phim · Phim bộ · Giọng → SRT**. Mỗi loại có setup riêng, bốn bước làm việc và nút **Lưu tất cả**. Vietsub giữ lời gốc/bản dịch riêng, sửa từng mốc, dịch offline, xuất SRT/VTT/ASS và video sub mềm/gắn chữ. SRT của giọng do Studio tạo lấy từ số mẫu WAV thực tế.

- Nâng cấp và sử dụng: [HUONG_DAN_NANG_CAP_7_39.md](HUONG_DAN_NANG_CAP_7_39.md).
- Kết quả thực kiểm thử và giới hạn: [BAO_CAO_KIEM_THU_7_39.md](BAO_CAO_KIEM_THU_7_39.md).
- Kiểm tra bộ lõi trên PC: `KIEM_TRA_739.bat`.
- Cài model dịch CPU tùy chọn một lần: `CAI_DICH_CPU_739.bat`.
- Timeline và công cụ chuyên sâu cũ: **Trình dựng nâng cao** tại `/classic`.

Gói FULL chứa mã ứng dụng, giao diện và trình cài; model nhiều GB và môi trường Python cần cài/tải riêng nếu máy chưa có. Không có cam kết nhận dạng/dịch đúng 100%, không có benchmark phim 23 phút trên máy của bạn. Thông tin các phiên bản bên dưới là lịch sử; ưu tiên hướng dẫn 7.39 khi dùng giao diện mới.

## Lịch sử 7.38 — CPU Parallel Engine

**V7.38:** Xem `HUONG_DAN_NANG_CAP_7_38.md`. Mặc định CPU, điều phối tác vụ theo số luồng và RAM trống. Chỉ AI viết lời/biên tập kịch bản dùng API; đọc ảnh Qwen2.5-VL qua Ollama cục bộ, OCR VSE/Tesseract, ASR Whisper, TTS local, dựng FFmpeg. Cài/tải model một lần, chạy `KIEM_TRA_OFFLINE_736.bat` trước khi dựng. Không bảo đảm nguồn hỏng hoặc mọi cấu hình Windows.

**V7.35:** Xem `HUONG_DAN_NANG_CAP_7_35.md`: lưu thiết lập PC và dự án, nhớ xác nhận Free Tier theo bộ khóa đã xác nhận, bố cục linh hoạt, thử decoder VSE khác và OCR lấy mẫu dự phòng (mốc gần đúng).

**V7.34:** Xem `HUONG_DAN_NANG_CAP_7_34.md`: bỏ hàng đợi OCR VSE cũ, VideoSubFinder ghi log trực tiếp, tiến độ theo khoảng chữ, cache và giới hạn chờ. Cân bằng dùng detector nhẹ trên CPU. Không cần cài lại VSE đã cài hợp lệ.

**V7.33:** Xem `HUONG_DAN_NANG_CAP_7_33.md`: kiểm tra tệp và rãnh nguồn, hiển thị lỗi FFmpeg chi tiết, trích JPEG dự phòng và từ chối kết quả giải mã thiếu.

**V7.30:** Xem `HUONG_DAN_NANG_CAP_7_30.md`. Review từng tập, nối tiếp, tổng hợp cô đọng cả mùa/trọn bộ theo sự kiện và giữ chế độ ghép bộ cũ. Tối đa 20 tập/lượt; mốc nguồn riêng, kịch bản tổng hợp không ghi đè tập lẻ. Đã tích hợp Hotfix Auto v7.29.

**V7.29:** Xem `HUONG_DAN_NANG_CAP_7_29.md`. Mạch sự kiện, lời kể theo đoạn, TTS liên tục trong giới hạn bộ giọng, căn mốc từ dẫn chứng, báo cáo giọng và kiểm tra nội dung. Muốn áp dụng cách viết mới cho dự án cũ, sao lưu rồi tạo lại kịch bản và giọng; giữ cache hình/thoại.

**V7.28:** Xem `HUONG_DAN_NANG_CAP_7_28.md` và `NGUON_VIET_KICH_BAN_7_28.md`. Prompt viết gọn theo thể loại, rút riêng câu vượt giới hạn, không chia nhóm liên tục khi API lỗi, giữ checkpoint và giới hạn Gemini tối đa 3.6. Mẫu review anime TikTok vẫn tự căn thời lượng.

**V7.26:** Xem `HUONG_DAN_NANG_CAP_7_26.md`. Auto giữ model và khóa vừa thành công trong một lượt phim, không thử lại model mới hơn khi model hiện tại vẫn hoạt động. Bỏ kết nối CIT Desktop API; Voicebox dùng backend cục bộ riêng và cần tải model một lần. VieNeu, VibeVoice và các giọng khác vẫn giữ nguyên.

**Lịch sử v7.25:** Xem `HUONG_DAN_NANG_CAP_7_25.md`. Bộ lọc Miễn phí / Trả phí / Tất cả từ danh sách API đang hỗ trợ; xác nhận dự án Gemini Free Tier trước khi gọi. Giữ các nâng cấp dựng phim v7.24, thời lượng Auto, không ép 3:29.

Đọc `HUONG_DAN_NANG_CAP_7_27.md`. Cập nhật PATCH trực tiếp vào thư mục Studio 7.26 đã sao lưu. Giữ `.env`, `.venv`, `du_an`, cache, phim nguồn và `timeline_audio`. Tắt tiến trình trước khi cập nhật. Mở lại bằng `CHAY_STUDIO.bat`, Ctrl+F5 và tiếp tục dự án đã lưu.

Preset Kể nối cảnh mặc định tự động xuất bản nháp khi còn cảnh chưa xác minh nhưng timeline hợp lệ. Không tự xác nhận các cảnh đó. Chỉ bật Chặn xuất khi còn cảnh cần duyệt nếu muốn duyệt thủ công. Dừng đúng câu khi không đủ hình/âm thanh hợp lệ. Các bản thu người dùng không tự đổi tốc độ.

Clone OmniVoice là tùy chọn: chỉ cài bằng `setup_clone_cpu.bat` hoặc `setup_clone.bat` vào `.venv_omnivoice`, mở bằng `CHAY_STUDIO_CLONE.bat`. Không cài OmniVoice chung với VibeVoice trong `.venv`. `KHOI_PHUC_VIBEVOICE.bat` là thao tác sửa môi trường cũ có xác nhận, không cần thiết khi chỉ xuất WAV đã lưu. Chưa kiểm chứng cài clone trên Windows thực tế.

## Lịch sử v7.21 — Sửa hộp duyệt lời ở 55%

Xem `HUONG_DAN_NANG_CAP_7_21.md`.

## Lịch sử v7.20 — Sửa phục hồi kịch bản và kiểm thử hợp nhất

Xem `HUONG_DAN_NANG_CAP_7_20.md` để cài mới hoặc cập nhật tại chỗ. Giữ toàn bộ preset Reference Edition của v7.18, Auto mới nhất trước của v7.19.

# Auto Review Studio 7.18 CIT

**Bản nâng cấp từ v7.17.** Xem [hướng dẫn nâng cấp và preset mới](HUONG_DAN_NANG_CAP_7_18.md) trước khi sử dụng. Các ghi chú 7.2 bên dưới là tài liệu lịch sử.

# Review Studio 7.2 cho Windows

## MỞ LẠI DỰ ÁN DỪNG Ở 1%

Tắt Studio và sao lưu D:\auto_movie_review. Chép nội dung thư mục Auto_Review_Studio trong ZIP vào đúng nơi có run_ui.bat. Giữ .env, .venv, du_an, từng thư mục timeline_audio và phim gốc tại chỗ.

Chạy run_ui.bat. Kiểm tra cửa sổ hiện Review Studio 7.2 rồi nhấn Ctrl+F5 trong trình duyệt. Bản 7.1 trước đây in nhầm số 6.

Mở Dự án → chọn tập → Xuất video → Xuất theo bản thu. Nút này dùng âm thanh thực đã lưu, giữ điểm cắt và bỏ mục tiêu thời lượng đặt tay cho lần xuất này. Thẻ mở và kết nếu bật vẫn được cộng thêm.

Nếu chưa có timeline, bấm Tạo giọng và timeline từ kịch bản đã lưu. Nếu thiếu WAV, khôi phục hoặc thay bản thu của câu được báo. Khi muốn đổi toàn bộ giọng, bấm Tạo giọng và timeline. Tránh bấm Chạy tự động nếu cần giữ nguyên lời cũ.

Chọn Xuất MP4 và SRT để áp dụng kiểm tra mục tiêu thời lượng đặt tay. Cả hai cách xuất đều kiểm tra phim, lời, WAV và các mốc. Studio vẫn giữ lựa chọn chặn xuất khi còn cảnh cần duyệt.

## CHÉP TIẾNG GỐC

Chọn ngôn ngữ thoại, ví dụ Trung, Nhật hoặc Việt. Chọn large-v3 để ưu tiên chất lượng hoặc large-v3-turbo để thử nhanh. Mở Chép tiếng gốc thành SRT, chọn số rãnh từ 1 theo thứ tự âm thanh trong phim và bấm Chép tiếng gốc. Lần đầu có thể cần tải model. Lưu ý dung lượng ổ đĩa trống cho tệp PCM tạm, khoảng 230 MB mỗi giờ.

Tải loi_thoai_goc.srt ở ngay dưới nút. Lần chép sau thay tệp này. Chỉ bấm Thêm SRT khi muốn dùng bản chép làm nguồn viết lại. Lấy SRT chuẩn là luồng cũ có ưu tiên phụ đề nhúng và có thể thay SRT dự án.

Kiểm tra tên riêng, đoạn nhạc lớn và câu nhiều người nói cùng lúc. Whisper không đảm bảo chính xác tuyệt đối.

## KỊCH BẢN VÀ GÓC KỂ

Một tập dùng Viết kịch bản. Chọn góc kể trong phần Kịch bản, nhập tên trọng tâm nếu chọn Theo nhân vật. Ghi tên đúng và tên gốc trong bảng nhân vật. Studio nhóm những cảnh đã viết thành từng phần để giữ mạch. Các phần cũ chỉ làm ngữ cảnh.

Nhiều tập đặt tên có số thứ tự rõ ràng và tải lên từ 2 đến 20 tập. Chọn AI rồi bấm Chỉ viết kịch bản cả mùa. Hãy sao lưu trước vì tác vụ sẽ viết lại các tập đã chọn. Mở dự án tập đầu để tải Kich_ban_ca_mua.txt trong Trọn bộ. Mỗi tập vẫn có lời và bảng dựng riêng. Muốn tự viết và dựng từ đầu, chọn Ghép bộ theo tên tập rồi Chạy tự động.

## GÓI YOUTUBE

Từ kịch bản đã lưu, bấm Tạo gói từ lời đã lưu. Tải YouTube.txt và Bia_A.jpg, Bia_B.jpg, Bia_C.jpg. Ảnh dùng khung hình phim gốc. Xem lại quyền sử dụng, tên và câu chữ trước khi đăng. Chọn Kèm gói YouTube khi xuất để đưa vào Thanh_pham.zip của từng tập. Chạy lại sau khi thay lời.

Mẫu cục bộ dùng được khi không có API. Tùy chọn AI gửi một số câu và mã cảnh tới dịch vụ viết đã chọn, có thể mất phí. Nếu thiếu khóa hoặc dịch vụ lỗi, Studio dùng mẫu cục bộ.

Để đối chiếu từ khóa, bật YouTube Data API v3 trong Google Cloud, đặt YOUTUBE_API_KEY trong .env trên PC rồi khởi động lại. Hạn chế khóa cho đúng dịch vụ. Chỉ bật Đối chiếu khi đồng ý gửi tối đa 3 cụm tìm kiếm mỗi video. Studio so độ trùng cụm trong tối đa 25 tiêu đề mỗi truy vấn. Ít trùng có thể do ít người quan tâm. Không có số liệu về lượng tìm kiếm hoặc kết luận cạnh tranh thấp. Studio không đăng lên kênh.

## Khôi phục lượt Gemini đang tạm dừng

Mở **Dự án** sau khi nâng cấp. Chọn đúng tập, giữ nguyên phim, SRT, thể loại và nội dung đã nhập. Trong bảng tạm dừng, bấm **Tiếp tục với Auto**. Studio tìm lại dữ liệu hình, các nhóm đã chia nhỏ và phản hồi cũ khớp yêu cầu, kể cả khi chuyển từ một mã Gemini cụ thể sang Auto. Nếu muốn giữ lựa chọn model trước, dùng **Tiếp tục viết**. Dữ liệu cũ đã mất hoặc thay đổi đầu vào có thể khiến một số bước phải chạy lại.

- Khi viết, Studio chấp nhận mã số ở một số định dạng JSON tương đương. Nếu thiếu mã, cần một trích dẫn gốc chỉ khớp một cảnh của nhóm hoặc một mã dẫn chứng hợp lệ của cảnh duy nhất. Studio từ chối mã sai cảnh, mã mâu thuẫn và trích dẫn không khớp. Khi sửa một cảnh riêng, Studio giữ mã nguồn và yêu cầu AI chỉ trả lời dẫn với mã bằng chứng. Khi vẫn thiếu bằng chứng, ứng dụng giữ bản nháp để tránh ghép sai.
- **Kết nối AI → Auto · mới nhất trước** áp dụng cho Gemini viết lời và đọc hình. Phiên bản được so theo số, không theo thứ tự chữ hoặc ngày công bố. Danh sách lấy theo từng khóa, qua các trang API có model hỗ trợ generateContent. Studio làm mới khi cần sau 5 phút hoặc ngay khi bấm **Nạp danh sách**. Nếu không truy vấn được, Studio thử danh sách gần nhất hoặc dự phòng. Khả năng chạy và phí phụ thuộc quyền thực tế từng tài khoản. Xem [danh sách model Google](https://ai.google.dev/gemini-api/docs/models) và [API danh sách](https://ai.google.dev/api/models).
- **Thời gian xử lý** cập nhật theo từng dự án và từng bước. Ban đầu dùng phỏng đoán theo kích thước, số cảnh và nhịp API. Sau đó dùng thời gian đo trên nhóm đã thực hiện. Lượt lấy từ bộ nhớ đệm được phân biệt với lượt AI mới. Khi đang giãn nhịp có đồng hồ chờ riêng. Nếu một lượt quá lâu, giao diện hiện thời gian từ lần có tiến triển gần nhất.
- **Độ dài video** có số dự trù theo nguồn, số dự kiến theo lời đã lưu với tiếng Việt hoặc Anh, mốc đo theo tiếng khi đã dựng và số đo MP4 sau khi xuất. Số đo MP4 là của lần xuất đó, kể cả khi bạn vừa đổi thông số và chưa xuất lại.

## Nâng cấp dự án đang làm

Đọc **BAT_DAU_V7.txt** trước khi chạy. Sao lưu thư mục cũ rồi chép các tệp vào đúng nơi có **run_ui.bat**. Giữ nguyên `.env`, `.venv`, `du_an` và đường dẫn phim. Lần đầu chạy V7 sẽ cài thư viện. Mở **Dự án** và chọn bản đã lưu. Muốn giữ lời hiện tại, dùng **Tạo giọng và timeline**. Chỉ bấm **Chạy tự động** khi muốn thực hiện lại cả quy trình.

**AI duyệt lại bản đã lưu** lấy bằng chứng từ `scene_evidence.json` và lưu bản lời trước đó dưới `lich_su`. Nếu dự án cũ thiếu bằng chứng, vẫn có thể dùng lời hiện có để tạo giọng. Muốn AI kiểm tra lại theo cảnh thì cần phân tích phim lại. Sao lưu trước khi bấm **Viết kịch bản**.

## Chọn giọng đọc

| Nhu cầu | Cách dùng |
| --- | --- |
| Đọc tiếng Việt trên CPU | Chọn **Giọng có sẵn**, thử Turbo INT8 với Thiện Minh. So sánh với Nano bằng cùng một câu. |
| Nghe phong cách theo thể loại | Chọn một trong 14 mẫu trong **Giọng đọc**. Đổi giọng, tốc độ và khoảng nghỉ sau khi chọn thể loại. |
| Nhân bản trên máy | Chọn **Nhân bản**, tải hoặc thu giọng được phép dùng, 3–15 giây, tốt nhất 3–8 giây. Bấm **Tạo mẫu mới** và nghe lại trước khi dựng cả phim. |
| Voicebox Offline | Chạy `setup_voicebox_offline.bat` một lần, tải model, tùy chọn nhập profile Voicebox ZIP. Chọn Voicebox Offline rồi Khởi động & nạp giọng. Không cần mở ứng dụng desktop. |
| Đã thu lời cả bài | Chọn một tập và **Bản thu ngoài**. Tải âm thanh kèm SRT của chính lời kể. Kịch bản cần trùng với bản thu. Nếu thiếu SRT, Studio chạy Whisper trên máy. |
| Chỉ sai một câu | Chọn câu trong timeline, sửa và đọc lại hoặc thay tệp âm thanh. Nếu thời lượng quá khác, hãy thu lại câu hoặc điều chỉnh cảnh. Kiểm tra bản xem trước, xuất lại MP4 sau khi thay. |

Mẫu nghe là câu minh họa hư cấu. Chỉ nút **Tạo mẫu mới** mới kiểm tra việc tổng hợp giọng trên chính máy đang chạy. Turbo có 25 lựa chọn và Nano có 11, một số tên trùng giữa hai bộ. Studio chuẩn hóa âm thanh về 24 kHz để xử lý. Nhịp nghỉ đặt trong khoảng 500–1.000 ms. Tốc độ phát, nhịp tự nhiên của người đọc và việc căn câu có thể làm khoảng im lặng nghe được khác giá trị cài đặt.

Lõi Python của [CIT Voice Studio](https://github.com/Cuongyd196/cit-voice-studio/tree/40bd72ccea8e7d78aacce83789980382f85a1120) đã được đóng gói tại `vendor`, kèm giấy phép và thông báo nguồn. Lần đầu dùng cần tải trọng số giọng. Hai chế độ VieNeu cục bộ chạy độc lập với giao diện CIT Desktop và không cần khóa TTS. Nếu cài lỗi, đóng ứng dụng và chạy **setup_cit_vieneu.bat**. Chỉ cần **setup_clone.bat** khi chọn OmniVoice. Xem điều khoản từng model và quyền dùng giọng trước khi đăng video.

## Kiểm tra tên, cảnh và lời

1. Chọn **Tiếng thoại gốc** theo âm thanh của bản phim. Nếu phim Trung đã thuyết minh tiếng Việt, chọn tiếng Việt để nhận dạng lời đang phát. Cung cấp SRT cùng bản cắt, so mốc đầu, giữa và cuối. Dùng dữ liệu hình ảnh khi cần xác minh chữ hiện trên phim.
2. Ghi mỗi nhân vật một dòng trong ô **Tên gốc | Tên hiển thị | Cách đọc**. Ví dụ `王林 | Vương Lâm` hoặc `五条悟 | Gojo Satoru | Gô jô Sa tô ru`. Cột ba tùy chọn và chỉ dùng cho phát âm. Trong ô nhân vật đã xác nhận, thêm vai trò hoặc quan hệ có căn cứ. Kiểm tra tên mới do AI gợi ý.
3. Trong **Kết nối AI**, kiểm tra cả khả năng trả JSON và nhận ảnh. Khi dùng Gemini có thể thử mã `auto` và nạp danh sách của tài khoản. Việc xác thực khóa thành công chưa xác nhận quyền sử dụng mọi model.
4. Bật **AI duyệt từng câu và sửa câu thiếu ý** để soát lại theo nhóm sau khi viết. Những câu ngắn, thiếu ngữ cảnh hoặc không đúng tên được xem xét cùng lời thoại và thông tin hình ảnh. Hệ thống yêu cầu sửa lại câu chưa đạt, giữ câu gốc và đánh dấu nếu thiếu bằng chứng hoặc không nhận được câu trả lời hợp lệ. Chế độ tự động dừng ở bản nháp nếu còn câu chờ duyệt. Dịch vụ AI có thể tính phí cho các lượt này.
5. Đọc `kich_ban_chi_tiet.txt` để so lời và mốc nguồn. Sau khi tạo giọng, kiểm tra mốc đầu ra, tên riêng và cảnh chuyển. Tệp SRT lời kể lấy giờ theo tiếng đã dựng. Với bản thu ngoài, mỗi câu nên có một mốc. Nếu nhiều câu chung mốc, điểm tách giữa các câu là ước lượng.
6. Chọn phụ đề Việt, Trung, Nhật hoặc thêm Anh theo tùy chọn. Dịch cần AI đã cấu hình, dùng chung mốc với lời kể. Rà lại tên riêng và thuật ngữ trước khi đăng. Âm thanh gốc dùng để phân tích, bản xuất có lời kể và nhạc riêng nếu bạn thêm.

Không ép mọi tập về cùng số phút hay tỷ lệ. Kết quả phụ thuộc vào lượng lời phù hợp với nguồn, giọng và nhịp đọc. Nếu đã có bảng dựng JSON, mỗi dòng trong `scenes` cần `id`, `source_file`, `source_in_ms`, `source_out_ms` và `narration`. Kiểm tra tên phim và mốc mili giây, sau đó nhập bảng dựng và tạo giọng trực tiếp.

## Mở ứng dụng trên Windows

1. Giải nén toàn bộ ZIP vào thư mục mới, đường dẫn ngắn, có quyền ghi. Nên dùng ổ còn trống đủ chứa bản sao phim, âm thanh, bộ nhớ đệm và tệp xuất.
2. Dùng Python 64 bit. Đã thử mã bằng Python 3.12 và 3.14 trên Linux. Chạy **CHAY_STUDIO.bat**. Lần đầu cần Internet để cài thư viện Python. Nếu không tìm thấy FFmpeg hoặc ffprobe, trình cài sẽ thử cài cả hai vào môi trường riêng của ứng dụng. Nếu bước đó thất bại, cài FFmpeg gồm ffprobe vào PATH rồi chạy **setup_windows.bat**.
3. Giữ cửa sổ lệnh mở. Trình duyệt sẽ mở địa chỉ trên PC. Nếu cổng 7860 đang bận, dùng địa chỉ ứng dụng in ra. Có thể chạy lại bằng **run_ui.bat**.
4. Để dùng Android, chạy **run_android.bat** trên PC. Đăng nhập từ trình duyệt điện thoại trên cùng mạng Wi-Fi riêng bằng tài khoản và mật khẩu hiển thị trên PC. PC vẫn cần mở suốt lúc dựng. Không đưa cổng này ra Internet. Kết nối nội bộ sử dụng HTTP. Nên đặt khóa trong .env trên PC và chỉ dùng với thiết bị tin cậy. Nếu trình duyệt chặn micro, ghi âm bằng ứng dụng điện thoại rồi tải lên.
5. Linux và macOS cần Python cùng FFmpeg có ffprobe. Cài thư viện bằng `python -m pip install -r requirements.txt` trong môi trường riêng rồi dùng `python app_ui.py`. Tùy chọn `--port` đổi cổng, `--no-browser` tắt tự mở trình duyệt.

## Thử một đoạn không cần khóa trả phí

Mở **Giọng đọc**, nghe các bản có sẵn, rồi bấm **Tạo mẫu mới** để thử chính kết nối trên máy. Edge Nam Minh cần mạng. Với Piper, dùng nút tải VAIS một lần, khoảng 63 MB. Ứng dụng kiểm tra mã SHA-256 của cả hai tệp trước khi cài. Piper hoạt động trên CPU khi đã có dữ liệu. Tệp thử WAV có thể tải về ngay.

Mở **Dựng phim**, chọn một video, chọn **Tự nhập lời** và dán vài câu. Chọn 360p để thử. Bấm **Dùng lời đã nhập**, **Tạo giọng và timeline**, rồi chọn một câu để nghe, xem khung đầu và cuối, đổi cảnh và lưu. Bấm **Xuất MP4 và SRT**. Cảnh cho lời nhập tay được phân bổ theo thứ tự rồi chờ bạn duyệt. Nếu cần bám nghĩa tự động, dùng chế độ viết bằng AI và bật đọc hình. Khi chưa duyệt hết, bản xuất có hậu tố `_nhap`. Có thể bật chặn xuất ở mục Xuất video.

## Kết nối dịch vụ

- **Kết nối AI** có Gemini, OpenAI, OpenRouter, Mistral, Groq, Ollama và máy chủ tương thích OpenAI. Nhập khóa của đúng dịch vụ. Dùng **Nạp danh sách** hoặc nhập mã model cụ thể. Chọn riêng model đọc hình cùng nhà cung cấp nếu model viết chỉ hỗ trợ chữ. Ollama cần máy chủ đang chạy và model đã tải. Với máy chủ tùy chọn, đặt `LLM_BASE_URL` trong .env, gồm hậu tố /v1 nếu máy chủ yêu cầu. Nhập local cho trường khóa nếu máy chủ nội bộ không kiểm tra khóa.
- **Kiểm tra kết nối** yêu cầu model trả một đối tượng JSON hợp lệ. Khi bật đọc hình, ứng dụng kiểm tra thêm một ảnh màu. Cảnh báo về ảnh có nghĩa là phần chữ có thể dùng được nhưng khả năng đọc ảnh chưa được xác nhận. Nạp được danh sách chỉ chứng minh đã đọc được danh mục.
- **Giọng đọc** còn có Edge, Gemini, OpenAI, ElevenLabs, Azure Speech, Piper, OmniVoice trên PC và OmniVoice API. Đổi model sẽ đổi danh sách giọng. OpenAI và Gemini cho phép chọn phong cách đọc. ElevenLabs cần Voice ID hoặc nạp giọng tài khoản. Azure cần khóa Speech và vùng tương ứng. Giọng có thể khác theo vùng, tài khoản và ngôn ngữ. Hãy thử tên nhân vật và một câu có dấu câu khó.
- Tạo mẫu luôn tổng hợp âm thanh mới và kiểm tra tệp WAV, thời lượng, mức âm lượng, tần số 24 kHz. Câu thử và tác vụ AI có thể phát sinh phí. Khi dựng tiếng Việt, nếu dịch vụ giọng API lỗi trong lúc tạo giọng, Studio có thể gửi lời sang Edge. Nếu Edge tiếp tục lỗi và đã có Piper, Studio chuyển toàn bài sang VAIS. Theo dõi log để biết giọng thực dùng. Với lời riêng tư, chọn Piper ngay từ đầu.
- Khi dùng OmniVoice cục bộ, chạy **setup_clone.bat** trước. Tải bản thu một người, dài 2,5–30 giây, nhập nguyên văn và xác nhận có quyền dùng. Khuyến nghị 5–12 giây, không nhạc, không vọng. Máy có GPU phù hợp sẽ thuận lợi hơn. Mô hình, PyTorch và thư viện nhân bản được cài riêng. Mức độ giống giọng tùy mẫu và thiết bị.
- Khóa nhập trực tiếp chỉ dùng trong phiên trang. Tệp .env có thể sao chép từ .env.example. Luôn giữ riêng tệp chứa khóa. Khi dùng dịch vụ đám mây, phần lời, ảnh mẫu hoặc dữ liệu âm thanh tương ứng được gửi tới dịch vụ bạn chọn. Chỉ dùng tư liệu và giọng có quyền khai thác. Cho khán giả biết khi dùng giọng tổng hợp.

## Bám sát từng cảnh

- Giao diện mới ưu tiên SRT đính kèm, sau đó tới phụ đề chữ nhúng và cuối cùng là nhận dạng giọng trên máy bằng Whisper. Chấp nhận UTF-8 hoặc UTF-16 có BOM. Phụ đề nguồn được dùng để hiểu phim. SRT xuất đi được tạo từ chính lời review mới, giữ chính tả của lời đã gửi đọc. Nếu thay SRT nguồn, hãy tạo lại kịch bản AI.
- Mỗi khoảng nguồn được đối chiếu với lời có thời gian giao nhau. Khi bật đọc hình, chương trình lấy ba ảnh mẫu mỗi khoảng trước thao tác cắt chữ và yêu cầu model ghi lại phụ đề nhìn thấy, bỏ qua logo. Ảnh mẫu có thể bỏ sót chữ ngắn hay chuyển động rất nhanh. Khi model báo xung đột, cảnh đó bị loại ở chế độ bám sát. Nếu toàn bộ nguồn đều thiếu căn cứ, chương trình dừng để tránh tạo lời vô căn cứ.
- AI phải chỉ ra một đoạn bằng chứng từ chính cảnh gán cho từng câu. Chương trình kiểm tra phần trích và thứ tự, cho phép một lần sửa nếu sai cấu trúc hoặc thiếu căn cứ, giới hạn độ dài lời theo số giây của cảnh. Khi chỉ có một mốc xác định, điểm cắt được điều chỉnh để chứa mốc đó. Khi bật phân tích hình, AI được yêu cầu kiểm tra lại nội dung. Câu bị đánh dấu thiếu căn cứ cần sửa hoặc duyệt trước khi xuất. Mở **Đối chiếu lời và cảnh gốc** trên timeline để kiểm tra lời thoại, hình và bằng chứng. Nếu muốn chặn mọi đoạn còn chờ duyệt, bật **Chặn xuất khi còn cảnh cần duyệt**.
- Tùy chọn **Cốt truyện tham khảo** và **Liên kết bài viết** dùng chung trong một lượt. Dán bài viết HTTPS công khai dạng văn bản hoặc HTML. Ứng dụng đọc tối đa 5.500 ký tự của bài, không đăng nhập hay phát video từ liên kết. Trang chỉ hiện sau khi chạy JavaScript, TikTok và trang chặn truy cập có thể không đọc được. Khi đó xóa liên kết và dán nội dung. Thông tin tham khảo được gửi tới dịch vụ viết đã chọn. Không điền liên kết có mã truy cập. Khi để trống và không bật tra tên, Studio dựa vào dữ liệu phim và phụ đề.
- Sự có mặt của một trích dẫn không bảo đảm AI hiểu đúng ý. Nên kiểm tra quan hệ nhân vật, tên Hán Việt, người nói ngoài hình và các cảnh dễ nhầm. Nếu cảnh quá ngắn so với giọng đã đo, rút gọn câu được chỉ ra, lưu rồi tạo lại giọng. Thời lượng tự động lấy theo âm thanh đã đo.

## Edge chậm hoặc dịch vụ báo lỗi

Edge gom các câu ngắn thành nhóm tối đa bốn câu, có tối đa hai lượt đọc song song cho một giọng. Ứng dụng dùng mốc từ khi chúng khớp lời và đọc riêng nhóm thiếu mốc nếu cần. Lượt nhóm có giới hạn chờ 24 giây mỗi lần, câu lẻ khoảng 15 giây mỗi lần. Một số lỗi mạng có thể được thử lại. Giữ cùng giọng để tận dụng những câu có sẵn khi tiếp tục. Thay giọng có nghĩa là đọc lại toàn bài. Muốn tránh mạng ở bước đọc, chọn Piper, tải VAIS và bấm tiếp tục.

Mở **Kết nối AI** để đặt nhịp theo hạn mức tài khoản. Với giới hạn tần suất HTTP 429, Studio xét chỉ dẫn chờ của dịch vụ và giới hạn số lần thử lại. Với hạn mức ngày, số dư hoặc hạn mức bằng 0, kiểm tra tài khoản hoặc chọn model phù hợp. Khi có nút tiếp tục, các phần đã hoàn tất với cùng thông số có thể được dùng lại. Nếu thay nguồn, cốt truyện hoặc yêu cầu viết, chọn viết mới. Giữ số phim đang xử lý thấp trên máy ít RAM.

Mục tiêu cho clip ngắn là 3–5 phút sau cài đặt. Tốc độ phụ thuộc PC, mạng, độ dài, số ảnh, lượt AI và hạn mức. Chọn 720p, 30 hình/giây, một phim mỗi lượt, SRT đúng giờ, Piper và tắt dịch thêm nếu ưu tiên tốc độ. Lần đầu cài thư viện hoặc tải giọng có thể lâu hơn. Xem kết quả thực nghiệm ở KIEM_THU.md.

## Dựng cả phim

1. Nhập video và SRT UTF-8, tốt nhất cùng tên. Nếu không có SRT rời, ứng dụng tìm phụ đề chữ nhúng rồi mới dùng Whisper. Whisper tải model lần đầu. Khi không có dữ liệu hình, cảnh sẽ được đánh dấu để xem lại.
2. Chọn **Tự nhận diện** hoặc thể loại cụ thể. Studio 7 áp dụng các quy tắc từ hai hướng dẫn V2 kèm theo cho ngôn tình, anime Nhật Bản, kiếm hiệp, hành động và HH3D Trung Quốc. Mẫu anime chỉ để đọc tham khảo. Nhập nhân vật theo mẫu mỗi dòng một tên và vai trò, ví dụ “Minh: anh của Lan”.
3. Chọn tỷ lệ và độ phân giải. Mở **Khung hình, màu và phụ đề gốc** khi cần chỉnh cắt, nền mờ, màu hoặc lấy nét. Dò phụ đề có thể nhầm cảnh nhiều chữ hoặc hoa văn. Đặt con trỏ phát trên phim gốc, bấm **Xem thử bố cục** để kiểm tra trước khi xuất. Mục **Nhận dạng lời thoại và bỏ đoạn thừa** cho phép bỏ trailer hoặc chỉ rõ mốc giây. Kiểm tra để tránh cắt mất cảnh mở hoặc cảnh sau phần danh đề.
4. Dùng **Chạy tự động** để viết lại và dựng trọn lượt. Khi muốn duyệt trước, dùng **Viết kịch bản**, sửa trực tiếp các đoạn lời, **Lưu lời đã sửa** rồi **Tạo giọng và timeline**. Thời lượng tự động căn theo lời và khoảng nghỉ. Không có mốc 4 phút hoặc tỷ lệ giữ lại bắt buộc.
5. Trong timeline, chọn câu, sửa lời, **Đọc lại lời đã sửa**, kiểm tra hình. Chọn cảnh khác hoặc nhập giây vào và ra. Tránh chồng đoạn, giữ tốc độ hình trong giới hạn hiển thị. **Lưu và dựng riêng** chỉ tạo lại đoạn chọn. Sau khi sửa, bấm **Xuất MP4 và SRT** để ghép lại. Bản dựng tận dụng đoạn cũ khi cấu hình khớp.
6. Trong **Dự án**, mở lại hoặc tải từng tệp. ZIP thành phẩm gồm MP4, SRT, lời đọc TXT, `kich_ban_chi_tiet.txt`, bảng dựng CSV và phiếu kiểm tra TXT. Các tệp bổ sung tùy thiết lập. SRT khớp từng câu hoặc cụm đã đo, có kiểm tra trùng chữ, dấu câu, chồng thời gian và điểm cuối. Dùng Whisper để rà riêng cách phát âm. Các gợi ý từ AI vẫn cần kiểm tra, đặc biệt với tên riêng và đoạn phim thiếu hình.

## Hàng đợi và lưu trữ

Chọn tối đa 20 video. Phim lẻ xử lý đồng thời theo mức chọn, nên bắt đầu với 1–3 để tránh hết bộ nhớ và hạn mức. Chọn ghép bộ để sắp tập theo số, truyền thông tin đã xác lập từ tập trước và cộng dồn mốc SRT. Đặt tên Tập 01, Tập 02… và đặt tên SRT tương ứng. Phim bộ chạy tuần tự, tự tắt thẻ đầu và cuối từng tập. Nếu một tập lỗi, các tập đã xong vẫn còn. Thành phẩm trọn bộ nằm trong dự án tập đầu tiên. Tự nhập lời chỉ dùng cho một phim mỗi lần.

Các dự án nằm trong `du_an` cạnh ứng dụng, hoặc ổ đĩa đặt qua REVIEW_PROJECTS trong .env. Thư mục lưu cả phim đã tải, âm thanh và dự án. Tránh đổi vị trí khi còn dựng. Gỡ một phim khỏi lượt chạy vẫn giữ dự án trên PC. Sau khi sao lưu và kiểm tra thành phẩm, có thể đóng ứng dụng rồi xóa thư mục dự án không cần nữa. Không gửi thư mục này cho người khác nếu có tư liệu riêng tư.

Các công cụ nâng cao cũ và dự án dùng giao diện V3 vẫn có thể dùng qua **run_classic.bat**. Xem HUONG_DAN_CLASSIC.md. Chạy **test_studio.bat** để kiểm tra cài đặt. Xem KIEM_THU.md để biết phạm vi thử nghiệm.



## 7.37 - Adaptive offline vision and stability
See HUONG_DAN_NANG_CAP_7_37.md and KIEM_THU_7_37.log. Auto vision uses a bounded sample, not certified full film coverage. Full vision remains available.

## 7.38 - CPU Parallel Engine
CPU-only Studio, bounded concurrent workers, source preflight, source replacement, strict final decode. See the 7.38 guide and test report.
