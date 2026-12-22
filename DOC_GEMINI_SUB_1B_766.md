# Bản vá v7.66: chọn Gemini riêng cho phụ đề 1B

Giải nén ZIP đè vào đúng thư mục **Full v7.66** có `CHAY_STUDIO.bat` sau khi đóng ứng dụng. Sao lưu các tệp mã đã tự sửa. Không đụng tới thư mục dự án, tệp phim, mô hình hay `.env`. Bản này đã gộp các bản vá CPU, Một nút và 1B trước.

## Bật Gemini cho phụ đề

1. Mở lô cũ → **Phụ đề & AI → Gemini · khóa API và quyền gửi**.
2. Cài khóa Gemini và xác nhận đúng loại dự án (Free Tier hoặc trả phí nếu có chủ ý).
3. Bật **Bước 1B · gửi nhóm văn bản phụ đề tới Gemini thay cho Ollama** rồi **Lưu thiết lập**. Bấm **Tự sửa và xuất cả lô** để tiếp tục toàn bộ, hoặc **Lưu và lấy sub toàn bộ** nếu chỉ muốn kiểm phụ đề trước. Không xóa phụ đề, không đặt lại lô.
4. Sau **Bước 2 – Kiểm tra đầu/đuôi**, mở tab bước 2 của tập cần tải và chọn **Tải SRT đã lọc · giữ mốc nguồn**.

Mặc định tùy chọn tắt. Khi bật, riêng bước 1B dùng Gemini cho cả nhóm cần dịch và nhóm cần soát nghĩa. Các câu đã đạt trước đó được giữ khi căn cứ và thiết lập nhận dạng còn khớp. Lựa chọn này độc lập với **Mô hình viết** ở bước 4. Nếu Gemini bị giới hạn, phần đã xác minh được giữ để tiếp tục; không âm thầm chuyển sang dịch vụ khác.

## Phạm vi dữ liệu và bản xuất

- Gửi **văn bản theo nhóm**: câu nguồn, câu Việt cần soát, một ít câu lân cận, tên hoặc bảng thuật ngữ và trích đoạn OCR/lời đã nhận dạng nếu có. Không gửi video, ảnh, tệp giọng hay upload nguyên tệp SRT một lần. Gemini dùng khóa của bạn và có thể bị giới hạn hoặc tính phí tùy dự án.
- Giữ mã/mốc phụ đề để đối chiếu. Không đưa kết quả đổi số, tên hoặc phủ định qua cổng kiểm tra chỉ vì Gemini đề xuất. Hình ảnh vẫn phân tích tại máy; Gemini không quyết định chỗ cắt.
- SRT đã lọc là bản riêng, chỉ bỏ câu **nằm trọn trong vùng cắt của bước 2** (vùng phần mềm đã chọn dựa vào nguồn hoặc vùng đã lưu). Câu vắt qua ranh giới giữ nguyên. Không tự xóa câu chỉ vì có từ “trailer”, vì ngắn hay chỉ dựa trên lời khẳng định của AI. Phụ đề nguồn không bị ghi đè. Bản SRT này bám mốc phim gốc, khác bản phụ đề theo timeline video dựng ở bước 8.

## Kiểm thử

24 kiểm thử cục bộ đạt trên bản vá áp vào Full v7.66. Có ca gọi đường xử lý thật của lô với phản hồi Gemini/Ollama mô phỏng: chỉ gửi nhóm chưa đạt, dịch và soát riêng, chặn lật nghĩa, giữ kết quả khi gặp giới hạn, từ chối ảnh/tệp và bước không được bật, tải tệp SRT riêng qua đường chi tiết bước 2. Kiểm tra cú pháp Python/JS. Không gửi dữ liệu ra Gemini trong kiểm thử; chưa đo tốc độ hoặc chất lượng dịch trên tập thật và Windows của bạn.
