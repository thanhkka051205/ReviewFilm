# Auto Review Studio 7.44

Bản đầy đủ phát triển từ gói 7.43. Trang chính ở http://127.0.0.1:7860/ khi dùng cổng mặc định. Thư mục mau744 có MP4, SRT theo bản dựng, bảng hình và báo cáo mẫu. Đây là video thử bằng hình kiểm tra kỹ thuật và giọng Piper, không sử dụng hình phim của bạn.

## Mở lại đúng lô đang bị kẹt

1. Tắt Studio cũ. Sao lưu thư mục du_an và tệp .env trước khi chuyển phiên bản. Nếu đã đổi REVIEW_PROJECTS, sao lưu đúng thư mục đó. Không đưa .env hoặc video cá nhân lên GitHub.
2. Giải nén vào thư mục mới có quyền ghi. Windows 64 bit nên dùng Python 3.12. Nếu dùng lại dữ liệu cũ, chép nguyên du_an gồm cả _batches741 và các thư mục mã tập, cùng .env sang bản mới. Có thể trỏ REVIEW_PROJECTS tới **bản sao** của thư mục dự án. Không chạy hai bản cùng sửa một thư mục.
3. Chạy BAT_DAU_744.bat lần đầu để tạo môi trường, kiểm tra FFmpeg, cài OCR và các mô hình cục bộ cần thiết. Cần mạng và dung lượng trống cho lần cài. Mở lại bằng CHAY_STUDIO.bat. Nếu đã có môi trường 7.43 hoạt động tốt và đã sao lưu, có thể chép nội dung thư mục mới vào thư mục cài cũ, giữ .env, du_an và .venv. Không chép .venv giữa các đường dẫn khác nhau.
4. Mở **Lô của tôi** và chọn đúng lô. Với lô 7.43 chưa xuất đang dùng Gemini và bị tắt quyền gửi, giao diện chuyển sang Auto và thông báo trước khi chạy tiếp. Không có tác vụ dịch chỉ vì mở lô. Lô cũ đã xuất vẫn mở được các tệp đã lưu. Nếu bản cũ đang chờ duyệt, chuẩn bị lại trước khi xuất.
5. Bấm **Dịch & AI** trên thanh trên cùng. Chọn **Auto · Gemini cả tập → Ollama**. Nhập khóa và bấm **Dùng khóa tạm** hoặc đặt GEMINI_API_KEY trong .env rồi mở lại. Bấm **Lưu và lấy sub toàn bộ**. Nếu đã lấy ra lời nhưng lỗi dịch, dùng lại nguồn đó trước. Không cần yêu cầu OCR lại.
6. Nếu đang ở **Duyệt & xuất** và thấy “Chưa xuất video”, mở tập lỗi. Trong ảnh chụp cũ, tập 1 và 4 dừng ở bước 1B, tập 2 và 3 mới xong bước 1. Việc mở tab cuối không chạy render.

## Lấy lời, dịch và xem từng tập

- Nạp đồng thời video và tệp SRT/VTT/ASS cùng tên gốc. Kiểm tra thứ tự trong danh sách. Nếu tên không khớp duy nhất, chọn tập rồi **Phụ đề → Nhập SRT / VTT / ASS**. Nếu có Vietsub trên hình, chọn nguồn OCR và chữ trên hình là tiếng Việt. Với phim lồng tiếng, chọn nghe thoại, đúng rãnh âm và tiếng Việt. Nên thử một đoạn ngắn bằng chức năng nhận dạng lại một đoạn nếu chữ hoặc tiếng chưa đúng.
- Chế độ tự động có thể dùng sub nhập, sub nhúng, nhận dạng trên hình hoặc âm thanh. Bộ đọc trực tiếp FFmpeg và Tesseract vẫn là hướng chính cho chữ trên hình. VSE cũ là lựa chọn phụ. Lỗi thiếu khung và timeout VSE trên máy bạn chưa được tái hiện ở đây.
- Hệ thống lấy nguồn cho mọi tập trước, rồi dịch và kiểm tra tiếng Việt cho cả lô. Mỗi bước đợi đủ toàn bộ tập. Bản thành công được lưu theo từng nguồn. Chạy lại có thể duyệt qua các tập để đối chiếu dấu nhận dạng, chỉ tính lại phần cần thiết. Bước viết nối tiếp theo thứ tự khi cần ngữ cảnh tập trước.
- Chọn thẻ tập hoặc **Xem tập**. Khi dịch thất bại, bảng vẫn hiện câu gốc, thời điểm, lỗi và những câu Gemini đã trả hợp lệ. Bấm **Subtitle Edit · sửa ngay** để chuyển tới bảng trong Studio. Có bộ lọc **Cần dịch**, **Cần xem**, **Tên riêng**, **Đã duyệt** và tìm theo tên hoặc số câu. Bấm **Xem cảnh** để xem dư 3 giây hai bên. Sửa lời Việt, giờ đầu/cuối theo giây và bấm **Lưu sub và kiểm tra lại**. Sửa mốc thay đổi đồng hồ của bảng làm việc. Sửa chữ Việt vẫn giữ chữ gốc.
- **Duyệt tất cả đang lọc** áp dụng cho toàn bộ kết quả lọc qua các trang của tập này. Hệ thống để lại câu chưa dịch. Dùng **Duyệt & xuất → Xác nhận đã xem sub cả lô** sau khi đối chiếu đủ tất cả tập. Đây là xác nhận của người biên tập. Thao tác này không tự phê duyệt xuất phim.
- “Natsuna! Natsuna!” có thể được nhận diện từ cách gọi lặp lại. Tên đã nhận diện được dùng cho tập khác khi cùng từ đó xuất hiện. Khi có cả lời gọi lặp và bằng chứng trong câu tiếng Việt, phần OCR có thể sửa một số dạng dư chữ cuối l, h, t. Bảng hiện dạng trước và sau. “Stop! Stop!” vẫn là lời cần dịch. Có thể chọn **Giữ như tên riêng** cho dòng chỉ chứa tên viết hoa bằng chữ Latin. Nếu cần, đặt cách viết trong **Thiết lập → Thông tin, tên chuẩn và nguồn đối chiếu → Bảng tên**, mỗi dòng dạng Natsunal = Natsuna. Tên giống nhau vẫn cần xét người nói và ngữ cảnh.
- **SRT gốc chưa dịch** theo nguồn làm việc và **Vietsub theo mốc phim gốc** dùng để kiểm tra từng tập. Với SRT được cứu từ nhiều mảnh OCR, tải thêm bản OCR trước khi lọc và nhật ký. SRT mang đuôi _theo_ban_dung.srt chỉ đi với video đã dựng.

## Dịch & AI và giới hạn dữ liệu

- Lô mới tạo trên trang chính dùng Auto, cho phép gửi tới Gemini theo yêu cầu. Lời Việt có sẵn và tên đã rõ được giữ lại. Khi cần dịch, Studio gửi toàn bộ nội dung SRT **của từng tập**, kèm tên phim, nhân vật, bảng tên và các số câu cần trả. Nếu cả tập là ngoại ngữ, Auto thử yêu cầu cả tập một lượt. Các tập không dùng chung tệp hay đồng hồ. Không gửi video trong đường dịch SRT này.
- Chỉ số câu hợp lệ được ghép vào mốc nguồn. Khi đầu ra chạm giới hạn, Studio chia phạm vi trả lời và vẫn giữ văn bản đầy đủ làm ngữ cảnh. Nếu chỉ trả được một phần hợp lệ, Studio giữ các câu đó và yêu cầu phần thiếu. Chế độ Gemini thủ công trả tối đa 320 câu mỗi nhóm. Tệp văn bản trên 1,5 MB được chặn ở đường Gemini. Chọn Ollama hoặc nhập SRT Việt nếu vượt mức.
- Lỗi 429 được giãn nhịp. Auto thử Ollama đã cài trên máy cho phần còn thiếu. Nếu cả hai không dùng được, Studio báo lỗi tập cụ thể và giữ lời để sửa. Không có khóa miễn phí kèm ZIP. Khả năng dùng, hạn mức và phí do dự án API của bạn quyết định. Danh sách mô hình trong giao diện là danh sách cấu hình cho phép của ứng dụng. Lưu khóa không xác nhận model đang khả dụng.
- Khóa tạm chỉ đặt từ localhost, tồn tại trong tiến trình Studio và dùng chung cho các cửa sổ của tiến trình đó. Dùng **Bỏ khóa tạm** để quay về .env. Không có khóa tạm trong tệp dự án hoặc báo cáo. Bộ cũ 7.42 dùng cấu hình cũ. Khi dùng máy chung, tránh chia sẻ phiên đang có khóa.
- Muốn xử lý cục bộ, bỏ chọn quyền Gemini, chọn Ollama cho dịch và viết, chọn Piper cho giọng. Cần cài Ollama và tải trước qwen2.5vl:3b hoặc qwen2.5vl:7b, ví dụ chạy `ollama pull qwen2.5vl:3b` trước khi ngắt mạng. Có thể dùng M2M100 nếu đã cài. Tránh dùng tra cứu web khi làm ngoại tuyến.
- **Review phim** mặc định dùng AI Content Studio. Có Movie Narrator, Kết hợp và bộ cũ. Auto ưu tiên Gemini, chuyển sang Ollama cục bộ khi khả dụng. Trong bộ viết chính, hướng dẫn nhịp drama được đưa vào lượt viết để tiết kiệm yêu cầu. Nếu thiếu cả hai, tùy chọn nháp có thể trích lời nguồn và đánh dấu cần biên tập. Tắt tùy chọn nháp nếu muốn dừng hẳn khi thiếu AI. Chọn Trích lời nguồn là chủ động giữ lời cho tự biên tập.
- **Thuyết minh** mặc định giữ lời và diễn biến. Có thể chủ động chọn Auto để viết lại nếu có quyền sử dụng. **Vietsub** bỏ qua viết lại và tạo giọng. Với review tổng hợp 12 tập, có thể chọn 60, 90 hoặc 120 phút làm mục tiêu, rồi đối chiếu thời lượng thực sau khi tạo giọng. Thời lượng không được bảo đảm.

## Khi nào chạy lại, khi nào đặt lại

Dùng **Chạy lại phần lỗi** trước. Dùng **Đặt lại một bước hoặc cả lô** cuối màn hình khi nghi dữ liệu đã tính sai. Chọn phạm vi trước khi xác nhận.

| Tình huống | Cách chọn |
|---|---|
| Đã có chữ nhưng dịch sai, bị 429 | Kiểm tra khóa, dùng lại phần lỗi. Muốn dịch mới thì chọn 1B riêng tập |
| Nhận dạng sai một vài câu | Phụ đề → Nhận dạng lại một đoạn bị lỗi. Chọn số đầu, cuối và OCR hoặc nghe thoại |
| Nhận dạng sai gần hết tập | Chọn 1A. Nếu đang dùng SRT nhập thì vẫn giữ nguồn nhập. Muốn đọc từ video, vào Nguồn riêng cho tập này và dùng Lấy lại riêng tập này |
| Cắt sai, kịch bản lặp hoặc giọng lỗi | Đặt lại đúng bước 2, 4 hoặc 5. Lưu ý lời nối giữa các tập có thể làm bước viết tập sau cần cập nhật |
| Muốn dựng lại video | Chọn bước 8, kiểm tra lại bản duyệt rồi xác nhận xuất. Không tự vượt cửa duyệt |
| Muốn chạy lại bản mới từ đầu | Chọn cả lô và Làm mới tất cả từ nguồn. Chỉ chọn bỏ chỉnh sửa tay nếu thực sự cần |

**Chỉ đặt lại** gỡ trạng thái hợp lệ và chờ chạy. **Đặt lại và chạy lại** kiểm tra các bước phụ thuộc, dùng lại kết quả phù hợp rồi dừng ở bước chọn. 1A chạy tiếp đến kiểm tra tiếng Việt. Làm mới toàn bộ và làm lại bước 8 dừng ở cửa duyệt. Video, tệp nhập và các bản xuất cũ không bị xóa. Các đặc trưng nguồn cấp thấp có thể còn được tái sử dụng. Bảng cuối màn hình giữ liên kết 10 lần sao lưu gần nhất của từng tập. Bản lưu gồm dữ liệu bước và tệp tương ứng nếu có, không phải bản sao đầy đủ của cả thư mục phim. Có thể tải SRT cũ và nhập lại. Dọn bản xuất lớn thủ công sau khi đã sao lưu.

## Kiểm tra Video Shotcraft

Chọn **Dịch & AI → Video Shotcraft**. Mặc định trên lô mới là **Kỹ**. Có **Nhanh** và **Chỉ dùng kiểm tra chuẩn của Studio**. Chế độ nhanh phù hợp khi đang sửa nhiều lượt. Chuyển lại Kỹ trước bản cuối và chạy đến bước duyệt. Đây là kiểm tra cục bộ.

| Bước | Phần được kiểm tra |
|---|---|
| 1A và 1B | Thứ tự, mã, giờ, chữ lỗi, một số mẫu giống khóa riêng, đối chiếu bản Việt với nguồn |
| 2 | Phạm vi cắt, câu còn nằm trong vùng bỏ, dấu hiệu cần xem lại. Từ ngắn hoặc chữ ngoại ngữ riêng lẻ không đủ căn cứ cắt |
| 3 | Mã cảnh, thời gian, đoạn quá ngắn, hoặc ghi rõ chế độ giữ nguyên diễn biến |
| 4 | Lời trống, lời lặp, nháp trích nguồn, trích dẫn và dẫn chứng |
| 5 | Đếm đoạn giọng, đo cửa sổ 10 ms, độ dài, đỉnh âm và khoảng lặng đầu. Bỏ qua giọng trong Vietsub |
| 6 | Kiểm tra ghép khung, lệch mốc giọng và sub, chồng lời, độ dài, tốc độ đọc |
| 7 | Đọc ảnh bìa, kiểm tra tiêu đề, mô tả, hashtag, thẻ riêng và cảnh báo cỡ chữ có thể nhỏ |
| 8 | Đọc lại từng câu SRT nếu có, so văn bản và mốc. Khi xuất video, lấy hình minh chứng và số khung. Chế độ Kỹ còn giải mã toàn video, kiểm tra số khung MP4 và đo âm thanh thành phẩm |

Mở khối **Shotcraft** trong mỗi tập để xem và chuyển đến bước liên quan. Có 9 lượt vì bước 1 chia hai phần. Lỗi cứng như sai mốc hoặc thiếu rãnh cần thiết sẽ dừng. Cảnh gần đen, trích dẫn nghi ngờ hay đỉnh âm cao cần xem lại, không bị tự cắt. Chế độ Kỹ giải mã cả video nhưng chỉ đo sáng và chi tiết tại các khung mẫu. Chế độ Nhanh lấy tối đa 18 khung. Tệp ảnh có tối đa 12 khung đại diện. Mốc MKV dùng FPS trung bình. Các phép đo không xác nhận được chính tả mọi tên, giọng đọc đúng từng chữ, đúng cốt truyện hay chữ chắc chắn dễ đọc trên mọi máy.

Gói xuất có Shotcraft_bao_cao.txt và dữ liệu JSON dạng .json.txt. Với video còn có Shotcraft_xem_nhanh.jpg và Shotcraft_khung_hinh.csv. Đường dẫn nguồn, bản quyền Apache 2.0 và mô tả phần đã tách nằm ở vendor/shotcraft744. Mã đo âm, băm tệp và bộ tiêu chí lấy từ [video-shotcraft](https://github.com/Vincentwei1021/video-shotcraft/tree/94b137823f3ecc727b72b15bab47877f99f4d2b2). Các kiểm tra phim bộ đã được viết thêm cho Studio. Không đóng gói Remotion, kho mẫu quảng cáo, tải nhạc, công cụ đăng mạng hay trình xuất JianYing của dự án đó.

## Xem và lưu video

1. Chọn **Chạy đến bước duyệt**. Sửa lời, cảnh, vùng cắt, giọng, timeline và hồ sơ đăng. Sau thay đổi, lưu và chạy lại đến bước duyệt. Kiểm tra cảnh cuối từng tập trước khi ghép.
2. Chọn **Duyệt & xuất**. Mục **Nơi lưu thành phẩm** có **Chọn thư mục**. Trên Chrome hoặc Edge tại localhost, chọn thư mục và cấp quyền ghi trong hộp thoại hệ điều hành. Giữ trang mở tới khi báo đủ số tệp. Việc chọn thư mục chỉ áp dụng trong cửa sổ và lô hiện tại.
3. Khi bước 7 đạt, đọc các cảnh báo rồi đánh dấu xác nhận cuối trang. Bấm **Duyệt và xuất**. Sau bước 8, trình phát có ngay đầu tab. Mở lại lô sau khi tải lại trang vẫn xem được bản đã xuất. Mỗi đầu ra có đúng video và SRT riêng theo lựa chọn. Bản ghép dùng đồng hồ liên tục và một bộ thông tin chung.
4. Đã chọn thư mục trước khi xuất thì Studio chép các tệp rời vào thư mục con mới. Sau khi xuất cũng có thể **Lưu tất cả tệp rời** hoặc **Lưu gói ZIP**. Trình duyệt không hỗ trợ chọn thư mục thì tải từng tệp hoặc ZIP. Bản máy chủ vẫn ở du_an/<mã tập>/_741/<mã lô>/out_… bên trong thư mục dự án. Với bản tổng hợp, xem thư mục tập đầu.
5. **Chỉ SRT** không tạo video. MKV sao chép luồng hình và sub mềm có thể phải xem bằng VLC. Muốn xem ngay trong trình duyệt nên chọn **Video có chữ + SRT**. Không dùng nhầm SRT theo phim gốc cho video đã cắt.


## Báo cáo kỹ thuật và ưu tiên sửa

| Ưu tiên | Hiện trạng đã đối chiếu từ 7.43 | Thay đổi 7.44 và vị trí trong mã |
|---|---|---|
| 1 | Quyền Gemini mặc định tắt. Tập dịch lỗi chỉ có liên kết tải nguồn. Nút Subtitle Edit mở GitHub | Tách 1A và 1B trên giao diện, xem nguồn và sửa bản Việt khi dịch lỗi, kiểm tra theo mã. Xem batch741.py hàm load, run, detail, review744.py hàm inspect, save_track và web/app741.js hàm sourcePanel |
| 1 | OCR tên gọi có nhiều biến thể và có thể nhầm là ngoại ngữ. Gợi ý vùng cũ còn hiện kể cả lúc chưa qua bước 1 | viet742.py hàm name_candidates, name_fixes, classify và review744.py hàm names_across_episodes. batch741.py hàm view ẩn số cũ khi chưa có kết quả hợp lệ. Kiểm tra vùng cắt trong audit741.py và shotcraft744.py |
| 1 | Dừng ở một tập khiến khó xác định đúng lỗi. Tệp đã lấy có thể chỉ hiện trạng thái chờ | Bảo toàn bản nguồn, hiện lỗi từng tập, tự chọn tập lỗi đầu tiên, xem tập lỗi tiếp theo, lọc câu và duyệt. Hàm focus744, target744 trong web/app741.js |
| 1 | Có màn hình duyệt nhưng chưa có trình phát đầu ra và lựa chọn thư mục. Cảnh báo dễ bị nhầm là đã xuất | Tách trạng thái chưa xuất, chờ duyệt và có tệp. output744 và copyFiles744 phát tệp thật và chép theo luồng, tách thư mục từng bản xuất |
| 2 | Bước viết, dịch và chỉnh nhịp có cấu hình riêng, dễ gửi lặp. Lỗi 429 hoặc trả thiếu có thể chặn tiến độ | providers742.py, viet742.py, writers743.py, editing742.py. Auto, chọn model, ưu tiên ngữ cảnh cả tập, giữ phần trả lời đã kiểm chứng và dùng Ollama khi có |
| 2 | Chạy lại có thể dùng lại đúng kết quả muốn loại | review744.py hàm reset, archive. Dấu phiên tính lại tách theo bước và tập. output741.py tách bộ nhớ đệm render, giữ thư mục xuất trước |
| 2 | Thiếu báo cáo liên kết kiểm tra từng bước với hình và âm thành phẩm | shotcraft744.py hàm stage, frames, final_audio, finish. Bổ sung kiểm tra trước khi công bố tệp, ảnh có số khung và CSV. Mã không phụ thuộc dịch vụ trả phí của bên thứ ba để thực hiện các phép đo này |

## Đã chạy và giới hạn

Môi trường kiểm thử Linux, Python 3.12, FFmpeg và Chromium. Chạy toàn bộ bằng `python -m unittest discover -s tests -v`. Kết quả có **680 bài, 679 đạt, 1 bỏ qua, 0 lỗi hoặc thất bại** trong 123,661 giây. Mục bỏ qua là bộ clone CPU 6.1 không còn trong luồng bản này. Có 16 bài mới trong tests/test_batch744.py, gồm thử yêu cầu 389 câu một lần, tách đầu ra khi quá dài, 429 và đổi bộ dịch, ghi nhớ tên, sửa lời khi lỗi, đặt lại, quyền duyệt, so số liệu âm thanh, xuất SRT, MKV và MP4. Để tự kiểm tra nhóm chức năng trên PC đã cài đủ, chạy KIEM_TRA_744.bat. Bộ kiểm tra dùng mô phỏng cho dịch vụ AI.

| Phép thử | Kết quả thực tế |
|---|---|
| Giao diện Chromium, bốn tập ngắn nhập theo thứ tự 4, 3, 2, 1 | Sắp lại đúng. Tập 1 và 4 có tiếng Nhật và bị dừng khi thiếu bộ dịch. Tập 2 và 3 hoàn tất. Mở tập, lọc tên, sửa hai tập lỗi, duyệt, đặt lại 1B, xác nhận 12/12 câu. Sau xuất phát MP4 25,667 giây, mở lại trang vẫn có video và 9 kết quả kiểm tra |
| Chép thành phẩm | Thử 17 tệp rời. Thay hộp thoại chọn thư mục bằng thư mục riêng của Chromium, ghi tệp bằng API thực, đọc lại dung lượng MP4 446.926 byte. Chưa bấm hộp thoại chọn ổ đĩa Windows thật |
| Hai video thử, một có chữ Việt và một có thoại Việt | OCR lấy đúng bốn câu trên nền chuyển động, giữ “Ừ”. Whisper Small chạy CPU với mô hình đặt riêng trong môi trường thử nghe nhầm “chiếc chìa khóa”. Đã qua bước 8. Đây là kiểm tra tuyến nhận dạng, không chứng minh mọi máy đã có sẵn model |
| SRT 935 mảnh OCR đã gửi | Chỉ thử phụ đề với thời lượng nguồn giả lập 1.503 giây. Bước 1 giữ 314 câu làm việc, nhận diện Natsuna và đánh dấu 165 câu, trong đó có 10 dòng chuẩn hóa tên. Câu 298 trở thành “Natsuna! Natsuna!”. Còn chữ rác, số thừa và câu lặp. Xem mau744/Kyoufu_01_cac_cau_can_xem.txt và Kyoufu_01_OCR_nhap_314.srt. Đây là bản rà soát. Không thay bản dịch đã kiểm chứng bằng tệp này. Thư mục mau743 giữ bản nháp biên tập trước |
| Review 12 đoạn tổng 216 giây | Xuất bản ghép 640×360, 22,375 giây, giọng Piper VAIS, nháp trích nguồn. Đã mở được 19 liên kết, giải mã 537 khung, đo chi tiết 41 khung, so khớp 12 câu SRT. Một cảnh báo hình gần đen ngay khung mở do hiệu ứng. Bản mẫu đi kèm ở mau744/Tong_hop.mp4 |
| Thuyết minh 3 đoạn | Giữ 54 giây hình, 6 câu SRT, đo âm thành phẩm theo luồng, 1.296 khung được giải mã |
| AI và giọng | Đã chạy mã tạo yêu cầu, xử lý kết quả và bộ kiểm tra bằng phản hồi giả lập Gemini, Ollama và Voicebox. Đã thử bộ chọn 63 giọng giả lập và tạo âm thanh thật bằng Piper. Chưa gửi dữ liệu của bạn ra dịch vụ AI. Không xác nhận chất lượng kịch bản, bản dịch thực hoặc hạn mức tài khoản của bạn |

**Thời gian đo trên mẫu 12 đoạn** tính bằng giây. Lần chuẩn bị từ 1 đến 7 lần lượt là 0,072 · 4,973 · 11,571 · 0,053 · 4,005 · 0,035 · 0,869. Bước 8 mất 8,209 giây. Bản này dùng SRT có sẵn, nháp trích nguồn và hình thử ngắn. Không ngoại suy thành tốc độ xử lý 12 tập thật. Thống kê JSON nằm trong KET_QUA_KIEM_THU_7_44.json.

## Lộ trình tối ưu

| Ưu tiên | Vấn đề đo được | Đã làm hoặc đề xuất | Lợi ích và chi phí |
|---|---|---|---|
| Cao | Phân tích cảnh lâu nhất trên mẫu có SRT | Đã giữ kết quả theo tập, dùng Đọc cảnh dựa trên sub và điểm chuyển. Tiếp theo đo riêng giải mã, tìm biên và chấm cảnh trên tập dài | Hạn chế đọc lại. Cảnh ít lời vẫn cần xem hình để không mất diễn biến |
| Cao | Lỗi nhận dạng tên và từ ngắn | Đã đối chiếu tên, lọc nội dung và sửa theo mốc. Tiếp theo thử đối chiếu OCR với Whisper ở riêng vùng nghi ngờ | Tiết kiệm so với nhận dạng hai nguồn toàn tập, tăng CPU ở đoạn nghi ngờ |
| Cao | Lỗi API và kết quả thiếu | Đã lưu từng phần hợp lệ, ưu tiên Gemini theo tập rồi Ollama. Tiếp theo đo tỷ lệ thành công trên khóa và model của bạn | Tránh dịch lại tập khác. Mỗi lần chia đầu ra Gemini vẫn tính ngữ cảnh đầu vào của cả tập |
| Vừa | Xuất và kiểm tra phim phải đọc lại video | Đã có Nhanh và Kỹ, bộ nhớ đệm phân đoạn, ghi tệp theo luồng. Chỉ dùng Nhanh lúc thử. Chạy Kỹ trước bản chính | Giảm thời gian xem thử. Chế độ Kỹ dùng thêm CPU, dung lượng lưu và băng thông ổ đĩa |
| Vừa | Giọng có thể đọc sai dù âm lượng đạt | Đã đo thời lượng và năng lượng. Nên đối chiếu nghe lại các đoạn có tên riêng trước, sau đó bổ sung nhận dạng ngược theo vùng khi có mẫu giọng thực | Giảm rủi ro phát âm sai, cần thêm tài nguyên nhận dạng tiếng Việt |

Chưa chạy cài đặt mới trên Windows, chưa có video gốc của bốn tập trong ảnh, chưa xác minh phát âm hoặc điểm kết phim thật. Để đối chiếu trên máy thật, gắn đúng SRT và video cùng tập, mở các câu đã đánh dấu, nghe vùng ±3 giây, kiểm tra đầu/đuôi và duyệt bản thử 360p trước khi chọn độ phân giải chính thức. Các báo cáo mô tả tín hiệu đo được, không thay thế duyệt nội dung.

