# Bản vá Render CPU Tự động cho Studio v7.66

## Cài và chạy

Dùng trên đúng **Full v7.66**, dù đã cài bản vá Một nút trước hay chưa. Đóng Studio, giải nén ZIP vào thư mục có `CHAY_STUDIO.bat` và thay các tệp mã trùng tên. Không bỏ bản vá vào một thư mục con. Không có tệp dự án, môi trường Python, khóa API hay dữ liệu phim trong bản vá. Giữ bản sao mã nếu bạn đã chỉnh riêng. Mở lại rồi chọn **Tự sửa và xuất cả lô** như trước. Không cần bật thêm nút hay cài mô hình.

## Tự tối ưu từ video mới

- Khi bật Dựng nhanh ở chế độ Review CPU và bản dựng đủ dài (ít nhất 60 giây và 8 cảnh), Studio tự chạy một lần đo ngắn trên đoạn nguồn đang dựng. Thử hai cách bố trí luồng giải mã/bộ lọc, giữ nguyên toàn bộ cài đặt encoder H.264. Khung hình, tỉ lệ, FPS, CRF, preset, bộ lọc, phụ đề và âm thanh không đổi.
- Chỉ chọn cấu hình khác khi nhanh hơn ít nhất 12% và 0,10 giây trên mẫu, đồng thời dữ liệu các luồng hình/tiếng và thông tin thời lượng/định dạng của mẫu trùng khớp. Nếu đo không thấy lợi, thiếu tài nguyên, không có bằng chứng hoặc phép đo gặp lỗi, giữ cấu hình cũ. Phiên đo thêm tối đa khoảng 18 giây theo ngân sách tiến trình; đây là chi phí lần đầu cho cấu hình tương ứng. Lần sau sử dụng kết quả đo CPU, **không lấy hình hay âm thanh từ phim cũ**.
- Nếu cấu hình mới gặp lỗi khi dựng một nhóm cảnh, Studio tự thử lại chính nhóm đó với thiết lập gốc. Bước kiểm tra định dạng, đếm khung, đồng bộ và kiểm duyệt thành phẩm vẫn giữ nguyên. Luồng CPU dựng có giới hạn chung để tránh nhiều lô chen nhau làm đầy máy. Không tự chuyển sang GPU hoặc gửi video lên mạng. Quy tắc xử lý xong một công đoạn cho cả lô vẫn giữ nguyên.
- Khi đủ số cảnh vừa dựng để ước tính, thông báo có **thời gian còn lại của phần dựng hình**, chưa gồm ghép tiếng và kiểm tra cuối. Không quy đổi mốc giao diện 99% thành lời hứa “còn vài giây”. Chưa có dự báo chắc chắn cho cả 10 bộ trước khi có số đo trên máy của bạn.

Trường hợp cần tắt để đối chiếu: đặt `REVIEW_CPU_AUTOTUNE=0` trước khi chạy Studio. Tệp cấu hình đo nằm trong thư mục dữ liệu dự án; không chứa nội dung phim.

## Đo kiểm

- 10 kiểm thử tự động về hiệu chỉnh, lọc cache, ETA và giải phóng khóa; kiểm tra cú pháp Python/JS.
- FFmpeg thật trên Linux CPU, clip thử dân dụng được tạo bằng test pattern, có chữ Việt và tiếng mẫu. 720p, nhóm 8 cảnh/10 giây: trung vị **2,194 → 1,908 s** với 2 luồng giải mã, cùng luồng hình/tiếng và cùng byte MP4 trên fixture. 1080p, nhóm 4 cảnh/5 giây: **2,104 → 2,017 s** trung vị 3 lượt trên Linux CPU, cũng cùng byte MP4 trên fixture. Đây là so lựa chọn luồng khi dựng mới từng nhóm, không phải cam kết bộ hiệu chỉnh sẽ chọn cấu hình đó trên mọi máy.
- Kiểm tra luồng dựng 60 giây không tái dùng cảnh cũ: FFmpeg dựng và ghép cả hình lẫn tiếng. Trên bài 540p này, bộ đo giữ cấu hình gốc vì cấu hình thử không nhanh hơn; phần đo có thêm thời gian. Hash khung hình và mẫu âm giải mã của bản chọn tự động trùng bản gốc. Không có số đo chạy toàn bộ UI/AI trên Windows hoặc toàn bộ 10 bộ phim.
