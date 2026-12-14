# Review Studio 5

## Bắt đầu nhanh

Giải nén sang thư mục mới. Chạy **CHAY_STUDIO.bat** trên Windows có Python 3.11 hoặc 3.12 bản 64 bit. Giữ lại thư mục cũ để mở dự án đã xuất. Trình cài tạo tệp cấu hình .env từ .env.example ở lần chạy đầu. Chép riêng khóa dịch vụ cần dùng vào cấu hình mới hoặc nhập trong giao diện. Không kèm khóa hay tài khoản.

| Mục đích | Chọn cách dựng | Cần chuẩn bị |
|---|---|---|
| Ưu tiên tốc độ, đọc hình và phụ đề | Nhanh · Gemini + Piper trên PC | Khóa Gemini có quyền đọc hình, tải VAIS một lần |
| Dùng giọng Nam Minh | Gemini + Nam Minh theo nhóm | Khóa Gemini, mạng để Edge đọc lời |
| Thử không mất phí API | Tự nhập lời + Piper | Tải VAIS, dán lời, duyệt lại điểm cắt |
| Viết bằng mô hình cục bộ | Ollama trên PC + Piper | Ollama và model phù hợp, máy đủ RAM, SRT gốc. Cấu hình này mặc định tắt đọc ảnh |
| Dùng giọng API | Gemini đọc hình + Charon hoặc OpenAI + Cedar | Tài khoản hỗ trợ model, có hạn mức. Thử giọng trước, có thể phát sinh phí |

**Với phim gốc**, chọn MP4 và SRT đúng bản phim. Để **Bám sát từng cảnh** và **Đọc hình, chữ trên phim và lời thoại** cùng bật. Có thể điền cốt truyện và tên nhân vật. Kiểm tra kết nối rồi chạy tự động. Khi cần kiểm tra nội dung trước lúc tạo âm thanh, hãy dùng **Viết kịch bản** trước.

**Với bản nháp đã lồng tiếng**, chọn **Bản đã lồng tiếng · bỏ giọng cũ**. Chế độ tự nhận biết dựa vào đuôi tên tệp như _nhap, _nháp hoặc _draft khi bật bám sát. Chọn **Lời thoại gốc** nếu tên tệp gây nhận nhầm. Chỉ đính kèm SRT có giờ khớp với bản cắt đang dùng. Bản nháp có thể đã mất thoại nhân vật hoặc đảo cảnh. Nếu không có phụ đề khớp, ứng dụng sẽ cần đọc hình. Muốn dựng lại đúng cả tập, hãy nhập tập gốc. Bản xuất luôn tắt âm thanh gốc trong giao diện Studio 5.

## Mở ứng dụng trên Windows

1. Giải nén toàn bộ ZIP vào thư mục mới, đường dẫn ngắn, có quyền ghi. Nên dùng ổ còn trống đủ chứa bản sao phim, âm thanh, bộ nhớ đệm và tệp xuất.
2. Cài Python 3.12 hoặc 3.11 bản 64 bit. Chạy **CHAY_STUDIO.bat**. Lần đầu cần Internet để cài thư viện Python. Nếu không tìm thấy FFmpeg hoặc ffprobe, trình cài sẽ thử cài cả hai vào môi trường riêng của ứng dụng. Nếu bước đó thất bại, cài FFmpeg gồm ffprobe vào PATH rồi chạy **setup_windows.bat**.
3. Giữ cửa sổ lệnh mở. Trình duyệt sẽ mở địa chỉ trên PC. Nếu cổng 7860 đang bận, dùng địa chỉ ứng dụng in ra. Có thể chạy lại bằng **run_ui.bat**.
4. Để dùng Android, chạy **run_android.bat** trên PC. Đăng nhập từ trình duyệt điện thoại trên cùng mạng Wi-Fi riêng bằng tài khoản và mật khẩu hiển thị trên PC. PC vẫn cần mở suốt lúc dựng. Không đưa cổng này ra Internet. Kết nối nội bộ sử dụng HTTP. Nên đặt khóa trong .env trên PC và chỉ dùng với thiết bị tin cậy. Nếu trình duyệt chặn micro, ghi âm bằng ứng dụng điện thoại rồi tải lên.
5. Linux và macOS cần Python cùng FFmpeg có ffprobe. Cài thư viện bằng `python -m pip install -r requirements.txt` trong môi trường riêng rồi dùng `python app_ui.py`. Tùy chọn `--port` đổi cổng, `--no-browser` tắt tự mở trình duyệt.

## Thử một đoạn không cần khóa trả phí

Mở **Giọng đọc**, nghe hai bản có sẵn, rồi bấm **Tạo mẫu mới** để thử chính kết nối trên máy. Edge Nam Minh cần mạng. Với Piper, dùng nút tải VAIS một lần, khoảng 63 MB. Ứng dụng kiểm tra mã SHA-256 của cả hai tệp trước khi cài. Piper hoạt động trên CPU khi đã có dữ liệu. Tệp thử WAV có thể tải về ngay.

Mở **Dựng phim**, chọn một video, chọn **Tự nhập lời** và dán vài câu. Chọn 360p để thử. Bấm **Dùng lời đã nhập**, **Tạo giọng và timeline**, rồi chọn một câu để nghe, xem khung đầu và cuối, đổi cảnh và lưu. Bấm **Xuất MP4 và SRT**. Cảnh cho lời nhập tay được phân bổ theo thứ tự rồi chờ bạn duyệt. Nếu cần bám nghĩa tự động, dùng chế độ viết bằng AI và bật đọc hình. Khi chưa duyệt hết, bản xuất có hậu tố `_nhap`. Có thể bật chặn xuất ở mục Xuất video.

## Kết nối dịch vụ

- **Kết nối AI** có Gemini, OpenAI, OpenRouter, Mistral, Groq, Ollama và máy chủ tương thích OpenAI. Nhập khóa của đúng dịch vụ. Dùng **Nạp danh sách** hoặc nhập mã model cụ thể. Chọn riêng model đọc hình cùng nhà cung cấp nếu model viết chỉ hỗ trợ chữ. Ollama cần máy chủ đang chạy và model đã tải. Với máy chủ tùy chọn, đặt `LLM_BASE_URL` trong .env, gồm hậu tố /v1 nếu máy chủ yêu cầu. Nhập local cho trường khóa nếu máy chủ nội bộ không kiểm tra khóa.
- **Kiểm tra kết nối** yêu cầu model trả một đối tượng JSON hợp lệ. Khi bật đọc hình, ứng dụng kiểm tra thêm một ảnh màu. Cảnh báo về ảnh có nghĩa là phần chữ có thể dùng được nhưng khả năng đọc ảnh chưa được xác nhận. Nạp được danh sách chỉ chứng minh đã đọc được danh mục.
- **Giọng đọc** có Edge, Gemini, OpenAI, ElevenLabs, Azure Speech, Piper, OmniVoice trên PC và OmniVoice API. Đổi model sẽ đổi danh sách giọng. OpenAI và Gemini cho phép chọn phong cách đọc. ElevenLabs cần Voice ID hoặc nạp giọng tài khoản. Azure cần khóa Speech và vùng tương ứng. Giọng có thể khác theo vùng, tài khoản và ngôn ngữ. Hãy thử tên nhân vật và một câu có dấu câu khó.
- Tạo mẫu luôn tổng hợp âm thanh mới và kiểm tra tệp WAV, thời lượng, mức âm lượng, tần số 24 kHz. Câu thử và tác vụ AI có thể phát sinh phí. Không có chuyển đổi ngầm sang dịch vụ khác khi model lỗi. Sau khi đổi giọng, tạo lại timeline.
- Khi dùng OmniVoice cục bộ, chạy **setup_clone.bat** trước. Tải bản thu một người, dài 2,5–30 giây, nhập nguyên văn và xác nhận có quyền dùng. Khuyến nghị 5–12 giây, không nhạc, không vọng. Máy có GPU phù hợp sẽ thuận lợi hơn. Mô hình, PyTorch và thư viện nhân bản được cài riêng. Mức độ giống giọng tùy mẫu và thiết bị.
- Khóa nhập trực tiếp chỉ dùng trong phiên trang. Tệp .env có thể sao chép từ .env.example. Luôn giữ riêng tệp chứa khóa. Khi dùng dịch vụ đám mây, phần lời, ảnh mẫu hoặc dữ liệu âm thanh tương ứng được gửi tới dịch vụ bạn chọn. Chỉ dùng tư liệu và giọng có quyền khai thác. Cho khán giả biết khi dùng giọng tổng hợp.

## Bám sát từng cảnh

- Giao diện mới ưu tiên SRT đính kèm, sau đó tới phụ đề chữ nhúng và cuối cùng là nhận dạng giọng trên máy bằng Whisper. Chấp nhận UTF-8 hoặc UTF-16 có BOM. Phụ đề nguồn được dùng để hiểu phim. SRT xuất đi được tạo từ chính lời review mới, giữ chính tả của lời đã gửi đọc. Nếu thay SRT nguồn, hãy tạo lại kịch bản AI.
- Mỗi khoảng nguồn được đối chiếu với lời có thời gian giao nhau. Khi bật đọc hình, chương trình lấy ba ảnh mẫu mỗi khoảng trước thao tác cắt chữ và yêu cầu model ghi lại phụ đề nhìn thấy, bỏ qua logo. Ảnh mẫu có thể bỏ sót chữ ngắn hay chuyển động rất nhanh. Khi model báo xung đột, cảnh đó bị loại ở chế độ bám sát. Nếu toàn bộ nguồn đều thiếu căn cứ, chương trình dừng để tránh tạo lời vô căn cứ.
- AI phải chỉ ra một đoạn bằng chứng từ chính cảnh gán cho từng câu. Chương trình kiểm tra phần trích và thứ tự, cho phép một lần sửa nếu sai cấu trúc hoặc thiếu căn cứ, giới hạn độ dài lời theo số giây của cảnh. Khi chỉ có một mốc xác định, điểm cắt được điều chỉnh để chứa mốc đó. Khi bật phân tích hình, AI được yêu cầu kiểm tra lại nội dung. Câu bị đánh dấu thiếu căn cứ cần sửa hoặc duyệt trước khi xuất. Mở **Đối chiếu lời và cảnh gốc** trên timeline để kiểm tra lời thoại, hình và bằng chứng. Nếu muốn chặn mọi đoạn còn chờ duyệt, bật **Chặn xuất khi còn cảnh cần duyệt**.
- Tùy chọn **Cốt truyện tham khảo** và **Liên kết bài viết** dùng chung trong một lượt. Dán bài viết HTTPS công khai dạng văn bản hoặc HTML. Ứng dụng đọc tối đa 5.500 ký tự của bài, không đăng nhập hay phát video từ liên kết. Trang chỉ hiện sau khi chạy JavaScript, TikTok và trang chặn truy cập có thể không đọc được. Khi đó xóa liên kết và dán nội dung. Thông tin tham khảo được gửi tới dịch vụ viết đã chọn. Không điền liên kết có mã truy cập. Khi để trống, Studio dựa vào dữ liệu phim và phụ đề, không tự tìm bản tóm tắt trên mạng.
- Sự có mặt của một trích dẫn không bảo đảm AI hiểu đúng ý. Nên kiểm tra quan hệ nhân vật, tên Hán Việt, người nói ngoài hình và các cảnh dễ nhầm. Nếu cảnh quá ngắn so với giọng đã đo, rút gọn câu được chỉ ra, lưu rồi tạo lại giọng. Thời lượng tự động lấy theo âm thanh đã đo.

## Edge chậm hoặc dịch vụ báo lỗi

Edge gom các câu ngắn thành nhóm tối đa bốn câu, có tối đa hai lượt đọc song song cho một giọng. Ứng dụng dùng mốc từ khi chúng khớp lời và đọc riêng nhóm thiếu mốc nếu cần. Lượt nhóm có giới hạn chờ 40 giây, câu lẻ khoảng 15 giây mỗi lần. Một số lỗi mạng có thể được thử lại. Giữ cùng giọng để tận dụng những câu có sẵn khi tiếp tục. Thay giọng có nghĩa là đọc lại toàn bài. Muốn tránh mạng ở bước đọc, chọn Piper, tải VAIS và bấm tiếp tục.

Mở **Kết nối AI** để đặt nhịp theo hạn mức tài khoản. Với giới hạn tần suất HTTP 429, Studio xét chỉ dẫn chờ của dịch vụ và giới hạn số lần thử lại. Với hạn mức ngày, số dư hoặc hạn mức bằng 0, kiểm tra tài khoản hoặc chọn model phù hợp. Khi có nút tiếp tục, các phần đã hoàn tất với cùng thông số có thể được dùng lại. Nếu thay nguồn, cốt truyện hoặc yêu cầu viết, chọn viết mới. Giữ số phim đang xử lý thấp trên máy ít RAM.

Mục tiêu cho clip ngắn là 3–5 phút sau cài đặt. Tốc độ phụ thuộc PC, mạng, độ dài, số ảnh, lượt AI và hạn mức. Chọn 720p, 30 hình/giây, một phim mỗi lượt, SRT đúng giờ, Piper và tắt dịch thêm nếu ưu tiên tốc độ. Lần đầu cài thư viện hoặc tải giọng có thể lâu hơn. Xem kết quả thực nghiệm ở KIEM_THU.md.

## Dựng cả phim

1. Nhập video và SRT UTF-8, tốt nhất cùng tên. Nếu không có SRT rời, ứng dụng tìm phụ đề chữ nhúng rồi mới dùng Whisper. Whisper tải model lần đầu. Khi không có dữ liệu hình, cảnh sẽ được đánh dấu để xem lại.
2. Chọn **Tự nhận diện** hoặc thể loại cụ thể. Hướng dẫn bốn thể loại đã được tích hợp trong `Prompt_AI_review_phim_4_the_loai.txt`. Bốn truyện ví dụ được tách khỏi tư liệu gửi tới AI. Nhập nhân vật theo mẫu mỗi dòng một tên và vai trò, ví dụ “Minh: anh của Lan”.
3. Chọn tỷ lệ và độ phân giải. Mở **Khung hình, màu và phụ đề gốc** khi cần chỉnh cắt, nền mờ, màu hoặc lấy nét. Dò phụ đề có thể nhầm cảnh nhiều chữ hoặc hoa văn. Đặt con trỏ phát trên phim gốc, bấm **Xem thử bố cục** để kiểm tra trước khi xuất. Mục **Nhận dạng lời thoại và bỏ đoạn thừa** cho phép bỏ trailer hoặc chỉ rõ mốc giây. Kiểm tra để tránh cắt mất cảnh mở hoặc cảnh sau phần danh đề.
4. Dùng **Chạy tự động** để viết lại và dựng trọn lượt. Khi muốn duyệt trước, dùng **Viết kịch bản**, sửa trực tiếp các đoạn lời, **Lưu lời đã sửa** rồi **Tạo giọng và timeline**. Thời lượng tự động căn theo lời và khoảng nghỉ. Không có mốc 4 phút hoặc tỷ lệ giữ lại bắt buộc.
5. Trong timeline, chọn câu, sửa lời, **Đọc lại lời đã sửa**, kiểm tra hình. Chọn cảnh khác hoặc nhập giây vào và ra. Tránh chồng đoạn, giữ tốc độ hình trong giới hạn hiển thị. **Lưu và dựng riêng** chỉ tạo lại đoạn chọn. Sau khi sửa, bấm **Xuất MP4 và SRT** để ghép lại. Bản dựng tận dụng đoạn cũ khi cấu hình khớp.
6. Trong **Dự án**, mở lại hoặc tải từng tệp. ZIP thành phẩm gồm MP4, SRT, lời đọc TXT, bảng dựng CSV và phiếu kiểm tra TXT. Các tệp bổ sung tùy thiết lập. SRT khớp từng câu hoặc cụm đã đo, có kiểm tra trùng chữ, dấu câu, chồng thời gian và điểm cuối. Dùng Whisper để rà riêng cách phát âm. Các gợi ý từ AI vẫn cần kiểm tra, đặc biệt với tên riêng và đoạn phim thiếu hình.

## Hàng đợi và lưu trữ

Chọn tối đa 20 video. Phim lẻ xử lý đồng thời theo mức chọn, nên bắt đầu với 1–3 để tránh hết bộ nhớ và hạn mức. Chọn ghép bộ để sắp tập theo số, truyền thông tin đã xác lập từ tập trước và cộng dồn mốc SRT. Đặt tên Tập 01, Tập 02… và đặt tên SRT tương ứng. Phim bộ chạy tuần tự, tự tắt thẻ đầu và cuối từng tập. Nếu một tập lỗi, các tập đã xong vẫn còn. Thành phẩm trọn bộ nằm trong dự án tập đầu tiên. Tự nhập lời chỉ dùng cho một phim mỗi lần.

Các dự án nằm trong `du_an` cạnh ứng dụng, hoặc ổ đĩa đặt qua REVIEW_PROJECTS trong .env. Thư mục lưu cả phim đã tải, âm thanh và dự án. Tránh đổi vị trí khi còn dựng. Gỡ một phim khỏi lượt chạy vẫn giữ dự án trên PC. Sau khi sao lưu và kiểm tra thành phẩm, có thể đóng ứng dụng rồi xóa thư mục dự án không cần nữa. Không gửi thư mục này cho người khác nếu có tư liệu riêng tư.

Các công cụ nâng cao cũ và dự án dùng giao diện V3 vẫn có thể dùng qua **run_classic.bat**. Xem HUONG_DAN_CLASSIC.md. Chạy **test_studio.bat** để kiểm tra cài đặt. Xem KIEM_THU.md để biết phạm vi thử nghiệm.

