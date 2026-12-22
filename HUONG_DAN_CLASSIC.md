# Auto Review Studio 3 · Kịch bản review theo thể loại

Dùng **Tạo nhanh bản nháp** cho một phim, **Timeline** để kiểm tra từng câu và **Hàng đợi** cho 1–20 video. Ứng dụng chạy trên PC. Android mở giao diện trên trình duyệt cùng mạng.

## Khởi động

1. Cài Python 64 bit và FFmpeg có cả ffprobe. Khuyên dùng Python 3.11 hoặc 3.12. Trong Terminal, kiểm tra bằng lệnh `python --version`, `ffmpeg -version` và `ffprobe -version`.
2. Giải nén ZIP vào thư mục mới có quyền ghi, ví dụ `D:\ReviewStudio`. Giữ dự án cũ ở thư mục riêng.
3. Nháy đúp **run_classic.bat**. Lần đầu ứng dụng gọi **setup_windows.bat** để cài thư viện. Nhấn phím bất kỳ khi cài xong. Nếu trình duyệt chưa mở, vào http://127.0.0.1:7860 khi cửa sổ báo sẵn sàng.
4. Mở **Cài đặt** và nhập API key. Mặc định Gemini viết kịch bản, đọc hình và đọc lời bằng giọng Charon. Nếu dùng cùng dịch vụ, chỉ cần nhập một lần khi tài khoản có quyền truy cập cả hai model. Có thể lưu cấu hình riêng trên máy vào tệp `.env` được tạo từ `.env.example`. Không gửi tệp chứa khóa cho người khác.
5. Chọn phim, chọn giọng, sang **4. Tạo giọng** và nghe thử một câu trước khi chạy cả lô. Khi dùng nhiều dịch vụ, điền riêng khóa của dịch vụ đọc.
6. Xem **Kết quả** để tải từng tệp. MP4 chứa hình và âm thanh. SRT cùng tên chứa đúng lời gửi sang bộ đọc. TXT dùng để biên tập. Trên PC có thể dùng nút lưu vào thư mục. Trên điện thoại, chạm trực tiếp vào danh sách tệp.

Trên Linux hoặc macOS, tạo môi trường Python riêng, cài `python -m pip install -r requirements.txt`, sao chép `.env.example` thành `.env` và chạy `python classic_ui.py`. Dòng lệnh hỗ trợ `python main.py --help`.

## Kịch bản mới trong bản 3

Đã có sẵn hướng dẫn trong `Prompt_AI_review_phim_4_the_loai.txt`. Giữ tệp này cùng thư mục với ứng dụng. Bốn truyện minh họa được giữ trong tài liệu để đọc tham khảo và được tách khỏi nội dung gửi cho AI.

1. Chọn **Tự nhận diện theo phim** nếu phim pha nhiều thể loại. Có thể chọn riêng **Ngôn tình**, **Anime & hoạt hình**, **Kiếm hiệp** hoặc **Hành động & võ thuật**. Ngôn tình nhấn vào chi tiết đổi nghĩa và phản ứng. Anime làm rõ luật, giới hạn và lựa chọn. Kiếm hiệp giữ vai vế, lời hứa và vật chứng. Hành động làm rõ vị trí, trở ngại và hậu quả.
2. Bấm **Viết kịch bản** để áp dụng hướng dẫn mới, kể cả khi bạn có bản nháp cũ. Chạy **Dựng video** riêng sẽ giữ lời đã biên tập. Nếu cần giữ bản cũ, sao lưu thư mục dự án trước khi viết lại.
3. Mở **3. Lời bình** để duyệt lời đọc, tải bảng dựng và xem phiếu kiểm tra. Có thể chỉnh trường `narration_text` trong phần JSON nâng cao. Dùng **Timeline** khi cần nghe lại hoặc sửa từng câu. Những đoạn đổi góc trong cùng câu có chung mã câu và khác số dòng.
4. Xuất video và lấy các tệp cùng tên. Trước khi xuất, nghe lại lời đọc, kiểm tra tên riêng, khung hình, khoảng lặng và những cảnh gắn cờ. Gợi ý âm thanh trên bảng dựng dành cho biên tập viên. Ứng dụng không tự thực hiện mọi chuyển âm nêu trong gợi ý.

| Tệp | Cách dùng |
| --- | --- |
| A · `.txt` | Lời đọc sạch, tách đoạn bằng dòng trống. |
| B · `_B_Bang_dung.csv` | Mở bằng Excel hoặc ứng dụng bảng tính. Xem mã câu, nguyên văn, mốc phim gốc, mốc bản dựng, từ khóa đổi hình và khoảng nghỉ. Nếu Excel gom chung một cột, chọn nhập CSV mã hóa UTF-8 và dấu phẩy. |
| C · `_C_Kiem_tra.txt` | Thể loại, cách gọi nhân vật, câu hỏi mở, cảnh thiếu hình và các điểm cần đối chiếu. |
| D · `.srt` | Chỉ xuất sau khi đo giọng và dựng. Kiểm tra chữ và dấu câu với phần A, thứ tự và giới hạn thời gian trong video. |

Bản thảo mang tên `Loi_doc_du_kien`. Mốc bản review trong bảng này chưa căn giờ. Nếu chỉ có dữ liệu phụ đề, phần hình vẫn cần xem lại. Sau khi xuất MP4, dùng các tệp đi kèm MP4 để lấy mốc đã đo. Đối với phim dài, ứng dụng chuyển tên, bí danh đã ghi nhận, đoạn cuối, câu hỏi và sự kiện còn bỏ ngỏ sang phần tiếp. Việc rà soát giữa các nhóm cảnh có thể phát sinh thêm một lượt gọi AI. Khi ghép bộ, bảng dựng trọn bộ dùng thời gian cộng dồn và giữ mốc nguồn của từng tập.

## Một phim

- Chọn đúng thể loại. Dùng **Theo mạch truyện và lời đọc**. Phim 25 phút dự trù khoảng 8–9 phút. Phim một giờ dự trù khoảng 15–20 phút. AI chọn tình tiết theo vai trò trong câu chuyện. Các con số này chỉ dùng để dự trù. Số giây thực tế phụ thuộc kịch bản, nhịp đọc và khoảng nghỉ. Chỉ chọn chế độ thủ công khi thực sự cần thời lượng do bạn đặt.
- Có thể tải SRT gốc UTF-8. Nếu không có, ứng dụng tìm luồng phụ đề dạng chữ trong phim, sau đó mới thử nghe bằng Whisper. Tệp phụ đề dạng hình cần bản SRT rời hoặc nhận dạng từ tiếng nói. Whisper tải model ở lần dùng đầu. Dùng SRT chuẩn để giảm lỗi tên và tăng tốc.
- Trong bảng nhân vật, nhập tên đã xác nhận và ghi vai trò, biệt danh hoặc quan hệ. Tên trùng, tên dịch khác nhau, cảnh thiếu dữ kiện và cảnh hồi tưởng đều cần được kiểm tra. Bật model đọc hình nếu cần diễn tả hành động. Mỗi đoạn ứng viên được lấy tối đa ba khung hình có mốc thời gian. Kịch bản dài được viết theo từng nhóm cảnh, mang theo tên và đoạn chuyển tiếp. Dữ liệu hình ảnh, thoại và câu đọc có thể được gửi tới các dịch vụ AI bạn chọn, có thể phát sinh phí.
- Ở **Xóa QC**, chế độ tự động dùng dữ kiện đầu và cuối phim để nhận biết trailer, credit hoặc giới thiệu tập sau. Khi chưa đủ dữ kiện, ứng dụng có thể giữ lại một đoạn. Có thể nhập thủ công khoảng cần bỏ, ví dụ `0-48, 1420-1498`. Xem `skip.json` trong dự án để đối chiếu.
- Ở **Crop Sub**, bật dò và để hai thanh bằng 0. Ứng dụng kiểm tra dải chữ lặp lại trên nhiều khung hình. Nếu phim có chữ lạ, dùng nút dò rồi chỉnh riêng mép dưới và trên, xem thử trước khi dựng. Tắt hẳn Crop Sub để giữ nguyên vùng hình. Cắt viền làm mất phần hình ở đó. Mặc định MP4 không gắn phụ đề mới và không giữ luồng phụ đề gốc. Chế độ 9:16 có thể giữ toàn cảnh trên nền mờ hoặc cắt theo vùng mặt. Khả năng dò mặt phụ thuộc thư viện và hình ảnh.
- Chọn 720p để thử nhanh hoặc 1080p để xuất. Các tùy chọn bố cục dùng cho phim bạn có quyền sử dụng. Chúng không bảo đảm tránh khiếu nại bản quyền.

## Duyệt từng câu, từng cảnh

1. Bấm **Viết kịch bản** hoặc tạo nháp. Trong **Timeline**, bấm **Tạo hoặc cập nhật timeline**. Mỗi câu có tệp âm thanh, mốc trên phim gốc và mốc trên video review. Câu quá dài có thể tách ở cấp cụm lời.
2. Chọn một dòng. Nghe thử, sửa tên hoặc lời và bấm **Đọc lại câu đã sửa**. Ứng dụng dùng lại tệp âm thanh trùng nội dung và cấu hình. Thay đổi độ dài câu có thể dịch các mốc phía sau.
3. Chọn cảnh khác hoặc chỉnh điểm vào và ra theo giây trên phim gốc. Dùng **Xem thử**, **Lưu điểm cắt** hoặc **Lưu & render riêng đoạn**. Chọn khoảng đủ dài và tránh chồng lên câu liền kề. Khi bị báo thiếu hình, có thể rút gọn câu hoặc chọn vùng hình khác.
4. Mở **Đối chiếu giọng đọc và kịch bản** để Whisper nghe lại phần lời. Các từ bị đánh dấu chỉ là gợi ý nghe lại. Không tự sửa tên nhân vật theo kết quả nhận dạng. Tính năng này tốn thêm thời gian và RAM.
5. Bấm **Xuất MP4 + SRT**. Cảnh thiếu căn cứ phải được duyệt khi xuất từ Timeline. Chạy nhanh có thể xuất tệp mang đuôi `_nhap` để kiểm tra. Câu được AI gợi ý vẫn cần xem lại về ngữ nghĩa. Nếu đổi phim, hãy phân tích lại.

SRT dùng thời điểm đọc theo WAV của từng câu hoặc cụm, có thể ngắt dòng để dễ đọc. Khoảng nghỉ có thể làm mốc cuối SRT sớm hơn điểm hết video. Ứng dụng đối chiếu từng từ và dấu câu của SRT với lời đã chuẩn hóa. TTS có thể phát âm sai dù chữ trong tệp đúng. Không có căn thời gian độc lập cho từng âm tiết.

## Giọng đọc và clone

| Lựa chọn | Cấu hình |
| --- | --- |
| Gemini TTS | Thử Charon cho nhịp kể rõ, Puck cho tiết tấu nhanh, Fenrir cho cao trào. Khởi điểm 1,08–1,14×. |
| OpenAI | Khóa OpenAI và tên giọng, mặc định marin. Ô model cho phép đổi giữa Realtime và Speech nếu tài khoản hỗ trợ. |
| ElevenLabs | Nhập API key, Voice ID dùng được với tiếng Việt và model, mặc định eleven_flash_v2_5. |
| Edge | Giữ Nam Minh làm phương án dự phòng có mạng. |
| Piper | Mở Cài đặt → Gói & Model, cài Piper và giọng Việt. Có thể chỉ định đường dẫn .onnx kèm .onnx.json cùng tên. |
| OmniVoice Clone | Sau khi cài studio, chạy setup_clone.bat. Kiểm tra PyTorch và torchaudio phù hợp với phần cứng. Model tải riêng trong lần chạy đầu. CPU có thể rất chậm. |
| API Server | Dùng máy chủ tương thích POST /api/tts, trả nội dung âm thanh. |

Để clone, chọn **OmniVoice Clone**, mở **4. Tạo giọng**, ghi hoặc tải một mẫu sạch của bạn dài 5–12 giây, một người nói, không nhạc. Nhập đúng từng chữ trong mẫu để giảm sai lệch. So sánh tiếng gốc và bản thử, đặc biệt dấu thanh, tên riêng, cách ngắt câu và tốc độ. Tệp thay đổi sẽ tạo mẫu nhận diện mới. Mức độ giống tùy mẫu và model, chưa có điểm đo phần trăm. Dữ liệu mẫu, âm thanh và bộ nhớ đệm clone được giữ trên PC. Chỉ dùng giọng của bạn hoặc giọng đã được cho phép.

## Phim riêng và phim bộ

Mở **Hàng đợi**, tải tối đa 20 video và SRT cùng tên, hoặc nhập đường dẫn tuyệt đối trên PC, mỗi dòng một phim. Mỗi phim có thư mục riêng gồm `script.json`, `cast.json`, `scene_evidence.json`, `timeline.json` và các tệp xuất. Với nguồn trên PC, có thể đặt `Tap01.srt` và `Tap01.characters.json` bên cạnh `Tap01.mp4`. Ví dụ tệp tên nhân vật

```json
[{"name":"Lan","role":"Chủ căn nhà"},{"name":"Minh","role":"Em trai của Lan"}]
```

- **Phim riêng** cho phép chọn 1–20 tác vụ, mặc định 2. Nên dùng 1–3 khi chưa biết khả năng máy và hạn mức dịch vụ. Từng khâu có giới hạn riêng cho FFmpeg, TTS và nhận dạng để tránh quá tải. Mỗi phim dùng bảng tên riêng từ tệp nếu có.
- **Ghép thành một bộ** sắp theo tên và số tập, nên đặt tên như Tap01, Tap02, Tap10. Ứng dụng xử lý lần lượt để nối đuôi lời kể và các tên đã xác nhận. Khi đủ các tập sẽ có MP4, TXT và SRT trọn bộ với thời gian liên tục. Chỉ ghép bản đầy đủ khi tất cả tập có đầu ra.
- Để duyệt trước, bỏ chọn xuất nháp. Mở dự án từ hàng đợi, sửa, lưu rồi chạy lại cùng nguồn, thư mục và cấu hình. Đường dẫn trên PC ổn định hơn tệp tải tạm khi tiếp tục dự án dài.

## Android và kiểm tra máy

Chạy `.venv\Scripts\python.exe classic_ui.py --lan` trên PC và giữ cửa sổ này mở. Kết nối điện thoại cùng Wi-Fi, xem IPv4 của PC bằng `ipconfig`, mở `http://IP-cua-PC:7860`, đăng nhập theo cửa sổ lệnh. Chỉ dùng trên mạng nội bộ tin cậy. Trình duyệt có thể hạn chế micro qua HTTP, khi đó dùng ứng dụng ghi âm rồi tải tệp. Đây là giao diện web, PC thực hiện việc dựng.

Chạy **test_studio.bat** để tự kiểm tra hoặc dùng `python -m unittest discover -s tests -v`. Không cần khóa thật cho các bài kiểm thử tự động. Xem **KIEM_THU.md** để biết phạm vi đã thử. ZIP cung cấp mã nguồn, giao diện, bộ cài phụ thuộc và các bài test. Python, FFmpeg, trọng số model và khóa dịch vụ cần được cài hoặc cấu hình trên máy.
