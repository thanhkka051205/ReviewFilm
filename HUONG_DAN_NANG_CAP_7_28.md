# Review Studio 7.28 — Viết nhanh, giữ đúng cốt truyện

## Cài đặt

- FULL v7.28: dùng thư mục mới nếu chưa chắc đã cài đúng v7.27. Sao lưu `.env`, dự án, WAV, SRT và đường dẫn media trước; không chia sẻ API key. Không chép lẫn file Python/JS/tests của bản cũ. Chạy setup_windows.bat nếu cần.
- PATCH cộng dồn: dùng cho bản v7.26 hoặc v7.27. Tắt mọi tiến trình Studio, sao lưu, giải nén các file vào thư mục gốc tool rồi ghi đè. Không xóa `_ai_cache` hoặc dữ liệu dự án.
- Chạy CHAY_STUDIO.bat. Kiểm tra tiêu đề CMD và trang Studio 7.28, Ctrl+F5. Mỗi lượt xử lý mới có log “Studio 7.28 · Gemini tối đa 3.6 · Viết nhanh · sửa riêng câu quá dài”. Nếu vẫn thấy 7.26/7.27 hoặc danh sách 4.x/3.8/3.7, không tiếp tục chạy nhầm tiến trình cũ.
- Chọn Mẫu review anime TikTok, đúng thể loại (Anime Nhật cho Frieren), Auto thời lượng, Miễn phí nếu các khóa thực sự thuộc Free Tier chưa bật thanh toán, Auto model. Giữ đọc hình. Bỏ chọn Rà lời AI chuyên sâu nếu ưu tiên tốc độ; dự án cũ lưu bật tùy chọn này sẽ không tự bị thay đổi. Tùy chọn cài/cập nhật giọng, Voicebox offline, crop, Multi-Shot, TTS Audit, QA hình và xuất bản nháp v7.24–7.27 giữ nguyên.
- Bấm Tiếp tục viết cho dự án đang dừng ở cảnh 9. Các cache có khóa cũ khớp dữ liệu vẫn dùng được và kiểm tra lại. Bản đã lưu sẽ không tự đổi sang văn phong mới nếu bạn chỉ xuất lại. Nếu muốn viết lại toàn bộ bằng prompt mới, tạo kịch bản mới sau khi sao lưu; không xóa cache bừa bãi.

## Đối chiếu các bản cũ

Đã mở ZIP v7.17, v7.18, v7.20, v7.23, v7.24 và v7.27. Các bản grounded đều dùng nhóm 7 cảnh (không grounded 14). V7.18 trở đi thêm hướng dẫn reference, một số đoạn bị lặp trong system và payload; v7.24 thêm metadata góc máy và nhận diện nguồn. Không có dữ liệu benchmark API thực của các phiên bản để khẳng định thời gian cũ nhanh hơn bao nhiêu.

Phép đo lấy đúng yêu cầu đầu tiên từ generate_review_script trên cùng 7 cảnh giả định, thể loại Tự nhận diện, cùng thoại và mô tả hình; mock kết thúc trước khi gửi API. Ký tự Unicode của system+body, chưa tính schema:

| Bản | Ký tự |
|---|---:|
| 7.17 | 22.553 |
| 7.18 | 27.145 |
| 7.27 | 29.775 |
| 7.28 | 6.269 |

Giảm 78,95% số ký tự so với 7.27 trong phép thử, không phải tỷ lệ giảm token chính xác hoặc tăng tốc thời gian. Bao gồm rule/schema đo riêng: 31.690 → 8.005 ký tự. Các cảnh dài, bảng tên và dữ liệu tham khảo khác có tỷ lệ khác.

## Thay đổi

- `fast_writer728.py`: prompt gọn theo thể loại chỉ áp dụng ở đường gửi lời của preset Anime TikTok trong Studio, giữ nguyên thoại, mô tả ảnh, mã dẫn chứng, mốc góc, bảng tên và dữ liệu đã lưu. Dùng aim_words thấp hơn trần 1–3 tiếng để giảm lỗi dài; không hạ max_words hoặc bỏ ràng buộc. Đầu ra gọn, không bắt AI phân tích dài và trả thừa trường. Các đường OCR, đọc ảnh, ghép cảnh, dịch, audit không bị chuyển sang schema viết lời.
- `script_generator.py`: nếu một câu quá dài nhưng các trường khác đúng, kiểm tra mọi câu còn lại trước, chỉ gửi lại câu đó tối đa hai lần. Lần cuối có thể chọn model hợp lệ khác. Giữ dữ liệu nhóm ban đầu cho resume; khi cả nhóm hợp lệ, lưu kết quả mới. Nếu cả hai lần vẫn không đạt, tạm dừng có lý do. Không cắt cụt câu hay giả tạo chứng cứ.
- Nếu router đã hết ngân sách thử vì lỗi mạng/máy chủ, luồng preset Studio tạm dừng, không chia nhỏ nhóm và gọi tiếp vô hạn. Các lỗi dữ liệu JSON khác vẫn dùng cơ chế sửa/chia có giới hạn hiện hành. Giữ phân nhóm 7 cảnh để tận dụng checkpoint. 66 cảnh cần 10 lượt viết cơ sở nếu không lỗi, chưa tính đọc ảnh, TTS, audit tùy chọn và sửa lỗi.
- Với nguồn không quá 8 phút, preset sử dụng dấu hiệu lọc đầu/cuối cục bộ và bỏ lượt AI riêng; bảo thủ giữ nội dung chưa rõ. Không tự cắt cold open. Mốc cắt tay vẫn ưu tiên. Nguồn dài hơn giữ bộ lọc AI cũ. Nếu đoạn OP/ED chưa được nhận ra, chỉnh phạm vi hoặc chế độ loại trừ.
- Rà AI chuyên sâu mặc định tắt khi chọn/reset preset; người dùng có thể bật. Kiểm tra dẫn chứng, mã cảnh, số tiếng, WAV, vùng hình, thời lượng và QA cuối vẫn giữ. Với các câu tên/hook cần rà, chế độ nhanh ghi chú thay vì bắt thêm lượt AI hoặc tự đổi tên chưa kiểm chứng.
- Giới hạn Gemini 3.6 trở xuống trên danh sách cache/luồng gọi review Studio; Gemma 4 và alias Gemini không xác định phiên bản không được đưa vào đường Google. Giữ nhóm chi phí, model và khóa thành công. Số thứ tự khóa hiển thị theo vị trí nhập ban đầu. Không thay đổi model TTS hoặc API Classic.
- Giữ thời lượng Auto, không ép 3:29. Mục tiêu là phong cách lời kể, không sao chép kịch bản video tham khảo.

## Kiểm thử

221 mục: 217 đạt, 4 skip, không có failure/error. 7 test mới kiểm tra rút riêng câu quá dài, giữ checkpoint, chặn model qua cache và nhãn khóa, prompt gọn giữ dữ liệu, schema, không chia nhóm khi lỗi máy chủ, lọc nguồn ngắn. Bốn skip gồm ba test SDK google-genai (môi trường chưa có) và module clone CPU 6.1 cũ. Xem KIEM_THU_7_28.log. Chưa gọi API Gemini thật hoặc kiểm tra trên Windows; không có số đo thời gian viết phim hoàn chỉnh hay xác nhận độ chính xác lời kể toàn tập. Không hứa viết xong trong số phút cố định.

Tài liệu nguồn: NGUON_VIET_KICH_BAN_7_28.md.
