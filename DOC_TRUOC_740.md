# Review Studio 7.40 • Dựng một video từ cả bộ phim

## Cài trên Windows

1. Đóng Studio và sao lưu thư mục cũ. Giải nén vào một thư mục mới, hoặc chép **nội dung bên trong** Auto_Review_Studio_v7_40 vào D:\auto_movie_review để nâng cấp. Khi nâng cấp, giữ .env, .venv, dữ liệu dự án, giọng và các mô hình đã tải. Thư mục đúng có run_ui.bat bên cạnh app_ui.py.
2. Dùng Python 3.12 x64. Khi còn mạng, chạy **CAI_OFFLINE_740.bat**. Chờ tải xong thư viện còn thiếu, FFmpeg nếu thiếu, Piper tiếng Việt và Ollama với qwen2.5vl:3b. Nếu máy báo thiếu winget hoặc Ollama, cài Ollama từ https://ollama.com/download/windows, mở Ollama rồi chạy lại tệp BAT.
3. Nếu phim thiếu cả SRT rời và phụ đề văn bản nhúng, chạy thêm **TAI_MODEL_OFFLINE_736.bat** khi còn mạng cho nhận dạng giọng. Nếu muốn đọc chữ dính trên hình, cài bộ OCR và gói ngôn ngữ phù hợp theo hướng dẫn trong Studio. Có SRT đúng lời sẽ tiết kiệm thời gian nhất.
4. Mở **run_ui.bat**, dùng địa chỉ xuất hiện trong cửa sổ lệnh, thường là http://127.0.0.1:7860. Bấm Ctrl+F5 nếu trình duyệt còn giao diện cũ.
5. Muốn làm việc ngoại tuyến, vào Thiết lập, chọn **Ollama trên PC + Piper**, bấm **Kiểm tra Ollama** và nghe thử giọng. Ollama phải đang chạy. Gemini, OpenAI và các giọng qua API vẫn cần mạng nếu chọn. Khi chọn Ollama, Studio dùng máy chủ cục bộ và không tự chuyển yêu cầu viết sang khóa đám mây.

Gói phát hành có toàn bộ mã ứng dụng, trọng số nhận diện nhạc INT8 cùng hai wheel Sherpa ONNX cho Windows x64 Python 3.12. Máy đã có môi trường 7.39 có thể chạy riêng CAI_NHAC_740.bat để cài hai wheel từ thư mục vendor. Các phiên bản Python khác có thể cần mạng để cài gói tương thích. Môi trường Python, FFmpeg, Ollama, trọng số Qwen, Whisper, giọng Piper và dữ liệu phim cá nhân không đóng trong ZIP. Dành vài GB trống cho mô hình và dung lượng riêng cho video tạm.

## Dựng 12 tập

1. Chọn **Phim bộ**, nạp tập 01 đến 12 theo thứ tự, đối chiếu tên tập và số tập trong hàng đợi. Tải SRT đúng từng tập hoặc để Studio lấy rãnh phụ đề có sẵn. Chọn đúng tiếng phim nếu có nhiều rãnh.
2. Trong **Thiết lập → Lộ trình trọn bộ**, chọn số phút cho **toàn bộ video đầu ra**. Nút số phút bật chế độ tổng hợp trọn bộ, lọc tự động, chấm điểm cục bộ, quét nhanh và tạo bộ YouTube. Muốn chỉnh mốc thủ công, thực hiện sau khi bấm nút số phút.

| Mục tiêu | Trung bình mỗi tập nếu có 12 tập | Cách chọn |
| --- | --- | --- |
| 60 phút | 5 phút | Dồn vào biến cố, lược nhiều đoạn trò chuyện |
| 90 phút | 7 phút 30 giây | Nên thử trước để cân bằng hành động và lời giải thích |
| 120 phút | 10 phút | Giữ thêm bối cảnh và quan hệ giữa các nhân vật |

3. Điền tên phim, thể loại, tên chuẩn và **Nhân vật hoặc tình tiết cần giữ**. Tách các từ khóa bằng dấu phẩy. Với SRT Nhật hoặc Trung, thêm cách viết tên trong SRT. Bộ chọn ưu tiên quyết định, mục tiêu, phát hiện, xung đột, hậu quả và đoạn nối gần đó. Nó giảm điểm đoạn thoại dày ít chuyển cảnh, lời đệm và câu lặp. Từ khóa tăng điểm, không khóa cứng cảnh. Với cảnh im lặng quan trọng, bật đọc hình và kiểm tra bản dựng.
4. Chọn **Ollama trên PC + Piper** nếu muốn chạy offline. Thử 2 tập song song cho phần chuẩn bị, giảm xuống 1 khi RAM gần đầy. Có thể chọn 3 khi máy còn đủ RAM. Quét 6 khung/giây tiết kiệm thời gian, tắt nếu mất cảnh chớp nhanh. Có thể bật **Thử mã hóa H.264 bằng GPU**. Studio thử NVENC, QSV, AMF và dùng CPU khi bộ mã hóa không khả dụng. Tùy chọn này chỉ tác động phần mã hóa hình.
5. Bấm **Lưu tất cả**, xuất review ở chế độ trọn bộ và kiểm tra kết quả của tập đầu. Hệ thống phân bổ thời lượng theo lượng cảnh dùng được. Lời kể theo thứ tự, mở đầu một lần và mang thông tin nhân vật sang phần sau. Độ dài thực phụ thuộc số cảnh, lời AI và tốc độ đọc. Studio không lặp cảnh để kéo dài. Xem Thong_tin_tong_hop.txt để biết thời gian xử lý và mức lệch so với mục tiêu.

## Kiểm tra phụ đề và đoạn bị loại

- Trong **Phụ đề dùng để dựng**, giữ **Tự bỏ trailer, OP/ED và credit** và **Dò nhạc đầu và cuối phim**. Nút **Kiểm tra & tải SRT đã lọc** cho xem kết quả từ bảng đã lưu. Khi dựng, Studio kiểm tra thêm chương phim và âm thanh. Mốc trên SRT dùng để chọn cảnh vẫn theo đồng hồ phim gốc. SRT phát cùng MP4 dùng đồng hồ bản dựng.
- Với mẫu 278 câu trong ảnh, Studio đối chiếu số câu, mốc đầu và chữ Nhật hiển thị để tự loại phần mở đến hết câu 15. Nếu bản phụ đề dùng cách dịch hoặc mốc khác, bấm **Đặt 15 câu đầu là trailer** cho đúng tập đó. Đặt về 0 để tự nhận diện. Những tập khác không bị cắt 15 câu theo số thứ tự một cách đồng loạt.
- Khi không rõ ranh giới, dùng **Cắt theo mốc nhập**, ví dụ 0-34, 21:45-22:30. Để khôi phục phần lọc, chọn **Tắt cắt** và lưu lại. Bảng gốc được giữ cho việc đối chiếu. Nút xóa câu thủ công riêng sẽ sửa bảng nếu bạn lưu.
- Bộ lọc kiểm tra câu rỗng, mốc ngoài thời lượng, câu lặp chồng nhau, chồng mốc nhỏ và tốc độ chữ. Chồng mốc lớn được cảnh báo để tránh mất hai người nói đồng thời. Đối chiếu chữ với tiếng cần có cả hai nguồn nhận dạng. Kiểm tra mốc không đủ để xác nhận nghĩa từng câu.
- Phần âm thanh quét mỗi đầu tối đa 245 giây hoặc 25% tập, lấy giá trị nhỏ hơn. Với video từ 80 giây, bộ lọc tìm dải nhạc đủ rõ từ 16 giây, ít tiếng nói và tránh cắt vùng có phụ đề thoại. Chương phim và nhãn nhạc được xét riêng. Có thể sót trailer thuần thoại, nhạc xen giữa tập, lời hát hiển thị như hội thoại hoặc cảnh hậu credit. Muốn bỏ toàn bộ âm nền, đặt âm gốc về 0 khi lồng tiếng.

## Sửa kịch bản, ảnh và nội dung đăng

- Đọc Lo_trinh_bien_tap.csv để xem mốc, lý do giữ hoặc lược. Nếu thiếu một quyết định quan trọng, thêm tên hoặc cụm từ thật trong SRT vào mục ưu tiên rồi dựng lại. Nếu lời giải thích bị ngắn, chọn 120 phút hoặc bổ sung dữ kiện. Nếu nhân vật bị gọi sai, sửa phụ đề và bảng tên trước khi tạo lại lời.
- Tong_hop.zip là bản lưu tại lúc xuất. Trong đó có phim, phụ đề lời đọc, kich_ban_chi_tiet.txt, lộ trình và SRT đã lọc cùng báo cáo từng tập. Mục chưa xác minh trong báo cáo cần được xem lại trước khi đăng.
- Trong **Xuất → Tiêu đề & ảnh bìa YouTube**, nhập tiêu đề A, chữ ngắn trên ảnh, hashtag, mô tả. Để mốc trống cho Studio chọn cảnh, hoặc dùng 2@82.5 để thử khung ở giây 82,5 của tập 2. Có thể dùng phương án dự phòng nếu khung không phù hợp.
- Sau khi đã có bản tổng hợp, bấm **Cập nhật gói YouTube của bản tổng hợp gần nhất**. Tải YouTube.zip mới với YouTube.txt và ba ảnh 1280 × 720. MP4 và Tong_hop.zip cũ được giữ nguyên. Gói này không tự đăng lên YouTube.
- Thư mục Mau_YouTube_740 có mẫu viết riêng dựa trên tiền đề Đại Vương Tha Mạng và ảnh minh họa tạo mới. Với phim của bạn, Studio lấy ảnh từ khung hình thật. Video tham khảo https://www.youtube.com/watch?v=NfWz6RXbEJ0

## Các nguồn GitHub đã đối chiếu

| Thành phần | Công việc | Nguồn |
| --- | --- | --- |
| Sherpa ONNX | Phân loại nhạc và giọng trên CPU, dùng Zipformer Small INT8 | https://github.com/k2-fsa/sherpa-onnx |
| faster-whisper và CTranslate2 | Nhận dạng khi không có phụ đề dùng được | https://github.com/SYSTRAN/faster-whisper và https://github.com/OpenNMT/CTranslate2 |
| FFmpeg | Đọc rãnh, dò cảnh, cắt ghép, mã hóa và kiểm tra | https://github.com/FFmpeg/FFmpeg |
| Ollama | Chạy Qwen trên máy để đọc cảnh và viết lời | https://github.com/ollama/ollama |
| Piper | Tổng hợp giọng Việt cục bộ | https://github.com/OHF-Voice/piper1-gpl |

Thông tin mô hình âm thanh và nguồn trọng số ở vendor/music740/SOURCE.txt cùng README và LICENSE. Hướng dẫn của dự án tại https://k2-fsa.github.io/sherpa/onnx/audio-tagging/pretrained_models.html. Xem KET_QUA_7_40.md để phân biệt phần đã kiểm thử với phần còn phụ thuộc máy thực tế.
