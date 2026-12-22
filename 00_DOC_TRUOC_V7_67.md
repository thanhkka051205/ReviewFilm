# Auto Review Studio 7.67

## Cập nhật và tiếp tục lô cũ

1. Đóng Studio đang chạy. Nếu đã tự sửa mã, sao lưu những tệp đó trước.
2. Đang dùng 7.66, giải nén **bản vá** vào thư mục có CHAY_STUDIO.bat và batch741.py. Chấp nhận thay các tệp mã trùng tên. Chỉ cần một bản vá này, kể cả máy đã dùng bản Một nút, CPU Tự động, Sửa phụ đề 1B, Gemini 1B hoặc Bỏ xác minh 1B. Gói vá không chứa .env, .venv, lịch sử, dự án hay phim của bạn.
3. Chạy **CHAY_STUDIO.bat**, nhấn **Ctrl + F5** nếu tab cũ chưa hiện 7.67. Mở lô cũ, chọn **Tự sửa và xuất cả lô**. Không cần tải lại phim, xóa phụ đề hay đặt lại lô.
4. Khi cài mới, giải nén **bản đầy đủ** vào thư mục riêng. Chạy **BAT_DAU_767.bat** trên Windows x64 có Python 3.12 x64. Cài mới cần mạng, dung lượng trống cho mô hình và thời gian tải. Thư mục mới không tự nhận lô của bản cài cũ.

Lô vẫn chạy hết một công đoạn cho toàn bộ tập rồi mới chuyển sang công đoạn kế tiếp. Các tùy chọn riêng của từng lô được giữ lại. Khi cần kiểm tra cài đặt, **KIEM_TRA_767.bat** chạy các bài thử cục bộ, không cần khóa Gemini. Không bắt buộc chạy tệp này trước khi xuất.

## Chọn tốc độ và chất lượng

- Giữ **Dựng nhanh**. Nếu máy có GPU tương thích có thể bật thử GPU. Khi dựng nhóm cảnh trên GPU gặp lỗi, Studio thử lại bằng CPU với cùng cách dựng nhanh trước khi chuyển sang dựng tương thích. Số tập chạy song song là giới hạn trên. Máy tự giới hạn số tác vụ nặng theo số lõi và RAM còn trống. Không tự giảm độ phân giải, FPS hoặc chất lượng mã hóa để đạt số đo.
- Hồ sơ phim vẫn dùng Ollama tại máy. Kịch bản có thể dùng Gemini theo quyền đã chọn ở bước 4. Ở bước 1B, tùy chọn Gemini xử lý văn bản phụ đề chỉ hoạt động khi bạn bật riêng cho lô. Tắt tùy chọn này nếu chỉ muốn dùng Gemini để viết và soát kịch bản.
- Bước 1B mặc định giữ kiểm tra nghĩa bằng AI khi dùng hồ sơ Anime YouTube. Nếu trước đây đã chọn bỏ xác minh nghĩa, lô đó vẫn giữ lựa chọn. Khi ấy chỉ kiểm mốc giờ, mã, chữ Việt và sự khớp nhau với nguồn. Câu dịch sai nghĩa có thể lọt. Phụ đề ngoại ngữ vẫn cần dịch. Studio không tự bật chế độ bỏ xác minh để tăng tốc.
- Bước 7 và kiểm tra thành phẩm vẫn chặn xuất khi thiếu bằng chứng bắt buộc ở chế độ Anime YouTube. Nếu một tập lỗi, máy giữ các phần đã xử lý để chạy tiếp. Không tự cho qua toàn lô.
- Trên bảng tiến độ, 1A là thời gian lấy phụ đề, 1B là xử lý tiếng Việt. Thời gian mỗi bước cộng các lượt thử lại trong lần chạy. Dự báo chỉ dành cho bước đang chạy khi đủ dữ liệu.

## Những thay đổi trong quy trình

| Bước | Cách tiết kiệm thời gian |
| --- | --- |
| 1A–1B | Giữ nguồn cũ khi còn hợp lệ. Lập chỉ mục các khoảng thời gian chồng nhau giữa OCR và giọng. Bỏ chữ lặp trong ngữ cảnh gửi Ollama, lưu nhóm đã đạt và chỉ gọi lại phần thiếu. Thay đổi mô hình viết riêng không buộc Ollama xác minh lại các câu đã đạt ở bản này. |
| 2 | Dùng lại bộ giải mã video trong cùng lần dò đầu đuôi. Cùng mốc thì lấy lại phép đo. |
| 3 | Đọc trước tối đa một ảnh trong lúc Ollama đánh giá ảnh hiện tại. Chuyển ảnh trực tiếp trong bộ nhớ. Không gửi ảnh tới Gemini. |
| 4 | Tra cứu cụm từ theo chỉ mục. Loại sớm cặp câu chắc chắn không đạt ngưỡng trùng lặp. Giữ cách tính điểm và giới hạn trích thoại cũ. |
| 5 | Giữ kết quả nghe từng câu đã đạt theo nội dung WAV, lời, thời lượng, mô hình và lần yêu cầu tạo mới. Đối chiếu lại mốc từng từ. Không dùng kết quả lỗi. |
| 6 | Tìm nhanh phụ đề đúng khoảng cảnh và dùng lại phép chia chữ khi mốc cuối không đổi. Vẫn kiểm lại từng câu và đồng hồ hình, tiếng. |
| 7–8 | Từ sáu mốc hình trở lên, dùng chỉ mục dựa trên SHA-256 toàn bộ tệp, bộ đọc ảnh, mô hình và yêu cầu. Khi còn khớp có thể bỏ lần giải mã ảnh lặp lại. Kiểm tra video cuối độc lập với hình nguồn. |
| 8 | Gom tối đa 12 WAV cần đổi tốc độ hoặc tần số lấy mẫu trong một lệnh FFmpeg. Nếu lỗi nhóm, xử lý từng đoạn. Giữ mốc mẫu, kiểm định dạng và nhận diện WAV tạm hỏng. Bản phối cuối vẫn được nghe lại trong chế độ nghiêm ngặt. |

## Đo kiểm

So với 7.66 đã gộp bản vá Bỏ xác minh 1B. Ba lần đo mỗi phiên bản trên cùng môi trường Linux CPU. Thời gian dưới đây là trung vị. Không cộng các dòng vì chúng là những bài thử riêng.

| Phép thử | 7.66 đã vá | 7.67 |
| --- | ---: | ---: |
| Dựng mới MP4 720p, 24 cảnh, 20 giây | 12,664 giây | 10,611 giây |
| Ghép 48 đoạn WAV cần xử lý | 6,8521 giây | 1,9315 giây |
| Dò lời kể chép phụ đề, 100 câu kể và 423 câu nguồn | 3,1830 giây | 0,0198 giây |
| Đọc lại kết quả kiểm tra 48 mốc ảnh đã có trên clip 21 giây | 4,3857 giây | 0,0224 giây |

Bài dựng dùng FFmpeg thật, mẫu hình chuyển động tạo tại máy, chữ Việt, hiệu ứng chuyển cảnh, 24 đoạn âm thanh tổng hợp 22.050 Hz, 24 fps, H.264 CPU, không cân bằng âm lượng. Từng lượt của bản cũ mất 12,604 / 12,664 / 13,901 giây. Bản mới mất 10,389 / 10,611 / 14,821 giây. Thời gian trung vị giảm khoảng 16,2%. Một lượt mới chậm hơn cả ba lượt cũ. Sáu tệp MP4 có cùng SHA-256, hình và tiếng đều dài 20 giây. Phép đo chỉ tính phần dựng, không gồm suy luận AI, tải mô hình và kiểm duyệt sau dựng.

Mẫu 423 câu ở bước 1B vẫn dùng 36 lượt với phản hồi giả lập chấp nhận đủ từng mã. Tổng số ký tự gửi cho Ollama giảm từ 101.872 xuống 42.820. Đây là số ký tự, không phải số token hay số giây. Bài thử 5 tập, mỗi tập 423 câu, kiểm tra mã câu, mốc giờ, thứ tự cả lô và chạy tiếp. Đã đối chiếu 60 bộ dữ liệu lời kể với bộ phát hiện cũ, kết quả trùng nhau. Đã thử giao diện Chromium ở độ rộng 1.366 và 390 px.

Bộ kiểm thử gồm 835 trường hợp. Có 834 trường hợp đạt. Một bài dành cho bộ nhân bản giọng CPU 6.1 cũ được bỏ qua vì dự án không còn thành phần này.

Phản hồi Gemini, Ollama, giọng đọc và nhận dạng tiếng trong các bài tích hợp được mô phỏng. Không có phép đo trên Windows, GPU thật hay 5 tập gốc của bạn. Tốc độ thực tế còn phụ thuộc mô hình, CPU, RAM, ổ đĩa và mật độ cảnh. Lần đầu đọc toàn tệp để lập chỉ mục hình cũng mất thời gian, nhất là trên ổ chậm.
