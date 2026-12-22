# Auto Review Studio 7.68

## Dùng ngay trên Windows

- Đã dùng 7.67 thì tắt Studio, giải nén bản Patch vào đúng thư mục có CHAY_STUDIO.bat. Chọn ghi đè các tệp trong bản vá. Giữ .env, .venv và các dự án. Mở CHAY_STUDIO.bat. Nếu trình duyệt vẫn ghi 7.67, nhấn Ctrl + F5.
- Cài mới thì giải nén bản Full vào một thư mục riêng, chạy BAT_DAU_768.bat lần đầu, sau đó mở CHAY_STUDIO.bat. Cần Internet để tải các thành phần chưa cài. Muốn dịch hoặc lấy thông tin bằng Ollama thì chạy CAI_OLLAMA_766.bat. Các trọng số AI lớn nằm ngoài ZIP.
- Nếu Whisper thiếu token_to_id, trình khởi động thử cài tokenizers phiên bản tương thích trong .venv. Khi không có mạng, vẫn có thể nhập SRT Việt. KIEM_TRA_768.bat chạy các bài kiểm tra cục bộ, không cần khóa Gemini.

## Chạy một gói mỗi tập

1. Tạo hoặc mở lô Review. Vào **Phụ đề & AI** rồi bật **Gộp soát phụ đề và viết kịch bản**. Chế độ này phải được bật chủ động để giữ nguyên cách xử lý của lô cũ.
2. Ở **Mô hình viết**, chọn **Gemini** hoặc **Auto**. Ở mục khóa, chọn model **Auto**, điền khóa nếu chưa có, bấm **Dùng khóa tạm** và xác nhận đúng loại dự án. Không gửi khóa trong khung chat. Quyền gửi chữ cần được bật. Studio không tự chuyển sang trả phí. Kiểm tra danh sách model không thể xác nhận số tiền hay hạn mức còn lại của dự án.
3. Có SRT Việt thì nhập SRT tương ứng từng tập và để lấy phụ đề tự động. Có giọng thuyết minh Việt thì chọn Nghe thoại và Tiếng Việt để tránh quét chữ toàn phim. Chỉ có chữ trên hình thì chọn OCR. Chọn đúng ngôn ngữ khi nguồn là tiếng nước ngoài. Dịch tại máy có thể mất thêm thời gian.
4. Giữ tự tính thời lượng theo nội dung. Muốn đối chiếu hình tốt hơn thì bật gửi tối đa 12 ảnh mẫu trong cùng gói. Mặc định tắt gửi ảnh. Điền bảng tên khi có tên riêng khó nghe. Chức năng lấy thông tin bằng Ollama trên máy là tùy chọn. Hãy dùng tên phim có căn cứ vì Studio không xác minh tiểu sử, năm phát hành hay danh sách nhân vật từ web trong lượt viết.
5. Bấm **Lưu và xuất nhanh cả lô**. Studio xử lý cùng công đoạn trên tất cả các tập rồi mới chuyển bước. Chỉ công bố kết quả sau khi cả lô vượt kiểm tra. Lúc xong xem tổng thời gian, từng bước và bước lâu nhất ở bảng tiến trình.

## Dữ liệu và phạm vi kiểm tra

- Máy giữ bản gốc, đọc sub, dò nhạc đầu và cuối, phân tích vùng phim và điểm cắt. Với SRT ngoại ngữ, bản Việt được chuẩn bị tại máy. Bước 1B kiểm tra chữ và mốc thời gian. Trạng thái đạt kỹ thuật chưa xác nhận nghĩa từng câu.
- Ở bước 4, gói gửi Gemini gồm toàn bộ phụ đề Việt kèm mốc, hồ sơ phim được dùng để viết, danh sách cảnh, một đoạn nối tập trước nếu có và ảnh mẫu nếu cho phép. Không gửi video hay âm thanh. Không bật gửi ảnh thì AI dựa vào chữ và mốc cảnh. Ảnh mẫu không bao quát mọi khung hình.
- Đường chạy bình thường dùng **một lần tạo nội dung cho mỗi tập**. Kiểm tra danh sách model là lệnh riêng không có nội dung phim. Studio giữ câu đạt theo mã cảnh, kiểm tra mã sub nằm trong cảnh, số tiếng, câu lặp và đọc nguyên sub. Khi mô hình trả thiếu một phần, Studio chỉ xin viết lại các cảnh đó tối đa một lượt trong lần chạy. Nếu toàn bộ câu hỏng hoặc sai cấu trúc, Studio dừng và giữ nguồn. Không lấy lời thoại lấp vào chỗ thiếu.
- Giới hạn sao chép là tối đa 5 lượt câu nguồn và tối đa 5% số tiếng bị đánh dấu. Mục tiêu là không chép. Đây là kiểm tra bằng thuật toán, có thể nhầm ở tên riêng hoặc cụm ngắn. Đề xuất sửa phụ đề phải giữ mốc gốc, chữ số, từ phủ định và tên được bảo vệ. Không ghi đè phụ đề gốc. Trong thư mục thành phẩm có Sub_Viet_goi_y_Tap_XX.srt và Soat_loi_Tap_XX.json. SRT theo bản dựng là tệp riêng dùng cho lời review.
- Gói quá 1,5 MB chữ hoặc hơn 260 cảnh được chọn sẽ báo vượt ngưỡng của Studio. Không tự cắt bỏ cuối tập. Nếu sử dụng cấu hình cũ với GEMINI_MAX_OUTPUT_TOKENS thấp và gặp MAX_TOKENS, bỏ giới hạn tùy chỉnh để dùng mức mặc định 32768 của chế độ gộp.
- Đo chính tệp WAV từng câu, thử tạo lại giọng im lặng một lần, kiểm số khung ở 24 fps và giới hạn cảnh, bìa, dữ liệu đăng, mốc SRT, hình mẫu và năng lượng âm thanh cuối. Phải có cả hình lẫn tiếng, chênh lệch biên hai luồng tối đa 125 ms và thời lượng lệch bản dựng tối đa 150 ms. Không kiểm tra phát âm từng từ, không nhận dạng lại cả video hoặc xác nhận ngữ nghĩa từng khung. Tắt chế độ nhanh để dùng quy trình chuyên sâu. Thời lượng ngoài dự kiến là cảnh báo, không ép cắt giọng.
- Với video nhiều lời, ưu tiên Gemini cho kịch bản. Ollama 3B trên CPU có thể chậm, lặp thoại hoặc viết sai ý. Nếu chọn Ollama, máy viết từng nhóm nhỏ và không gửi gói Gemini. Chế độ cục bộ không soát nghĩa toàn bộ sub bằng Gemini. Khi hai nhóm liên tiếp không tiến triển hoặc vượt ngân sách 240 giây giữa các nhóm, máy lưu phần đã đạt và dừng trước nhóm tiếp theo.

## Khi dịch vụ có lỗi

| Tín hiệu | Cách Studio xử lý và việc cần làm nếu lỗi kéo dài |
|---|---|
| 429 tạm thời | Tôn trọng thời gian chờ, tính cả Retry-After và retryDelay. Chế độ nhanh tự chờ một lần ở bước đó khi thời gian không quá 45 giây. Với thời gian dài hơn, tiếp tục sau mốc báo. |
| 429 hạn mức ngày hoặc bằng 0 | Dừng gửi tiếp. Xem hạn mức của dự án và quyền dùng model. Tạo thêm khóa trong cùng dự án không tăng hạn mức. |
| 408, 500, 502, 503, 504 hoặc mất mạng | Thử lại có giãn cách, tối đa ba lượt truyền trong một lần gọi bộ tạo. Khi chọn Auto có thể dùng model khả dụng tiếp theo trong mức phí đã xác nhận. Không đổi model đã chọn đích danh. |
| 400, 401, 402, 403 | Không lặp. Kiểm tra khóa, quyền truy cập, dự án, thanh toán hoặc yêu cầu. Không ghi khóa vào báo cáo. |
| 404 | Auto chuyển sang ứng viên kế tiếp. Nếu chọn đích danh, kiểm tra lại danh sách model. |
| Không có model | Dùng nút kiểm tra danh sách của khóa. Studio lọc theo generateContent, các phiên bản đã hỗ trợ đến 3.6 và quyền sử dụng. Khi có cả 3.6 Flash và 3.5 Flash, Auto tránh thử hai lần cùng tuyến. |

Không đổi model, làm lại bước hoặc chỉnh nội dung nếu chỉ cần tiếp tục một lượt bị giới hạn, để giữ được dữ liệu đã xong. Khi thay nguồn hoặc sửa lời, Studio kiểm lại các bước phụ thuộc.

## Gợi ý cho bộ viết

Câu lệnh và cấu trúc phản hồi thực tế nằm trong quick768.py. Studio tự gắn dữ liệu, không cần dán prompt thủ công.

> Đọc trọn phụ đề kèm mốc và đối chiếu bảng tên. Chỉ đề xuất sửa những câu sai có đủ căn cứ. Kể bằng tiếng Việt tự nhiên, mở vào mâu thuẫn có thật, nối nguyên nhân với lựa chọn và hệ quả. Ưu tiên tình tiết làm thay đổi cục diện. Mỗi cảnh được chọn cần một câu kể mới, kèm mã cảnh và mã phụ đề nằm trong cảnh. Không sao chép thoại, đoán hình ngoài mẫu hoặc bổ sung diễn biến từ tập khác. Trả hai danh sách corrections và segments trong cùng JSON.

## Tài liệu của Google

- [Model và danh sách khả năng](https://ai.google.dev/api/models)
- [Hạn mức API](https://ai.google.dev/gemini-api/docs/rate-limits)
- [Xử lý lỗi](https://ai.google.dev/gemini-api/docs/troubleshooting)
- [Thay đổi model](https://ai.google.dev/gemini-api/docs/deprecations)

## Biên bản chạy thử

Nguồn do người dùng cung cấp là Pháp sư tiễn táng tập 1, dài 311,47 giây, hình dọc 576 × 1024. Máy thử Linux dùng CPU, Piper tiếng Việt và FFmpeg. Đầu ra H.264/AAC, 720 × 1280, 24 khung/giây. Đã cài các mô hình trước khi đo. Không có khóa thật nên bước 4 dùng phản hồi Gemini giả lập có 22 đoạn được viết cho chính tệp này. Các thời gian chưa phản ánh độ trễ Gemini hoặc chất lượng kịch bản do Gemini thực sự viết. Cả hai lượt đều gửi đúng một yêu cầu tạo nội dung tới bộ giả lập. Việc kiểm tra model, hạn mức và 429/503 cũng được mô phỏng.

| Công đoạn | Có sẵn SRT, giây | Nghe giọng trên video, giây |
|---|---:|---:|
| Đọc SRT hoặc Whisper Small | 0.21 | 259.95 |
| Kiểm tra kỹ thuật | 0.04 | 0.04 |
| Đầu và đuôi | 18.96 | 13.46 |
| Tách cảnh | 26.97 | 16.55 |
| Gói nội dung giả lập | 0.07 | 0.04 |
| Giọng Piper | 19.38 | 17.92 |
| Timeline | 0.09 | 0.02 |
| Kiểm tra trước xuất | 6.01 | 1.75 |
| Dựng, đo và đóng gói | 84.77 | 28.34 |
| **Toàn lượt, gồm điều phối** | **156.53** | **338.08** |

Hai lượt có tải CPU khác nhau nên không dùng để tính tỉ lệ tăng tốc. Cả hai dùng 98 câu tiếng Việt. Đầu ra lần lượt dài 64.417 và 64.208 giây. Đây là độ dài theo lời kể mẫu, không phải mặc định của phần mềm. Đã kiểm tra hình, tiếng, phụ đề và nội dung ZIP. Tệp thử ngắn hơn một tập 23–28 phút. Chưa xác nhận mục tiêu 10–15 phút trên máy của người dùng.

Lượt thăm dò riêng với Ollama qwen2.5vl:3b trên CPU, trước khi thêm điều kiện dừng sớm, mất 987,61 giây và chỉ giữ được 11/22 cảnh. Bộ kiểm tra đã chặn xuất. Không dùng kết quả này để đánh giá tốc độ Gemini.

Đã chạy 854 bài kiểm tra, 853 đạt, 1 bỏ qua vì dự án không kèm bộ clone CPU 6.1. Đã mở giao diện ở chiều rộng 390 và 1366 pixel. Tập lệnh Windows chưa chạy trên Windows trong lượt thử này.
