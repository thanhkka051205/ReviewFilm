# Nguồn và nguyên tắc viết review anime TikTok — v7.28

## Tài liệu tham chiếu

- Video TikTok người dùng gửi ở đầu dự án: https://www.tiktok.com/@lucia_2d1/video/7697261744678260020 . Kết quả phân tích trước đó: phần nội dung khoảng 3:29, nhịp hình trung bình khoảng 2,46 giây, trung vị 1,83 giây. Chỉ tham khảo cách kể nối cảnh và nhịp hình, không áp thời lượng này cho phim khác. Chưa xác minh toàn bộ lời bình của mẫu; không sao chép kịch bản gốc.
- TikTok Creative Codes: https://ads.tiktok.com/business/en-US/creative-codes . Tham khảo cấu trúc mở–thân–kết và cách tạo chú ý sớm; đây là tài liệu quảng cáo, không phải công thức bắt buộc của anime. Không áp CTA hoặc tỷ lệ khung quảng cáo lên preset review.
- International Journalists' Network, How to write broadcast news stories: https://ijnet.org/en/resource/how-write-broadcast-news-stories . Vận dụng nguyên tắc viết cho tai nghe, dựa trên hình có thật, dùng từ trực tiếp, bổ sung thông tin mà hình chưa tự truyền tải.
- BBC Academy, Writing to Pictures (Part 1): https://www.youtube.com/watch?v=Vrt72jf7tRU . Tham khảo mô tả công khai của video hướng dẫn: lời kể và tiếng tự nhiên phải hỗ trợ câu chuyện thay vì dùng hình nền tùy tiện. Không tuyên bố đã xem toàn bộ bài giảng.
- RecapVox, How to make anime recap videos: https://recapvox.com/how-to-make-anime-recap-videos . Hướng dẫn thương mại cập nhật 20/11/2026; chỉ tham khảo quy trình xem nguồn, ghi đúng tên, viết bằng lời riêng và cắt hình khớp lời. Không áp số từ hoặc độ dài tập của bài viết.
- Google AI for Developers: https://ai.google.dev/gemini-api/docs/prompting-strategies và https://ai.google.dev/gemini-api/docs/structured-output . Vận dụng chỉ dẫn cụ thể, đầu ra JSON ngắn, kiểm tra kiểu dữ liệu và bằng chứng tại ứng dụng; không coi schema là bảo đảm đúng ngữ nghĩa.

## Chuẩn lời kể đưa vào fast_writer728.py

1. Mở ngay sự kiện đầu có thật. Tên, hành động, đối tượng, điều làm thay đổi tình thế. Không chào, không đọc tiêu đề, không giả tạo cao trào.
2. Theo chuỗi sự kiện; giải thích nguyên nhân chỉ khi có căn cứ trong thoại, hình hoặc chữ. Dùng động từ, phản ứng và lựa chọn. Không liệt kê ảnh.
3. Nói tự nhiên như kể cho một người bạn. Không bắt đầu mọi câu bằng “lúc này”, “ngay sau đó”, “hóa ra”. Không kéo dài lời chỉ để đạt thời lượng.
4. Nguồn tập phim là bằng chứng duy nhất của sự kiện; tài liệu bên ngoài chỉ giúp đối chiếu tên và phong cách. Không lấy wiki/tập khác để bù tình tiết thiếu.
5. Phân biệt hồi tưởng, lời đồn, độc thoại, người nói/nghe, tên họ và danh tính chưa lộ. HH3D cần đúng người thi triển và cảnh giới, không tự suy từ hiệu ứng.
6. Một câu một cửa sổ dữ liệu có mã hợp lệ; có thể ghép nhiều góc thật trong cửa sổ theo thuật toán v7.24. Không ép số giây từng góc. Giữ nhịp độ theo WAV.
7. JSON ngắn: clip_indices, narration_text, evidence_id; chỉ bổ sung trường có ích. Kiểm tra tất cả mã cảnh, chứng cứ, số tiếng và thứ tự. Tên mới chỉ đưa vào cast nếu xác minh được.
8. Nếu câu vượt max_words, rút riêng câu đó, không cắt cụt chữ. Hai lần sửa không đạt thì giữ phần đã lưu và báo rõ lỗi, không lặp vô hạn hoặc bịa lời.

Ví dụ tự viết (không phải tình tiết của phim nào):

- Dữ kiện: một nhân vật đặt thư lên bàn, người còn lại nhận ra tên người gửi và vội giữ lá thư.
- Không nên: “Trong căn phòng, một người đang đặt một tờ giấy trên bàn. Tiếp đó người kia nhìn tờ giấy.”
- Nên: “Vừa nhìn thấy tên người gửi, An lập tức giữ lấy lá thư.” Chỉ dùng tên An nếu đã được xác minh; không tự thêm lý do vì sao An làm vậy.

Các tài liệu tham chiếu và ví dụ không được tải về hoặc đưa vào mỗi lượt viết. Prompt vận hành đã tổng hợp quy tắc; tên và sự kiện ví dụ không được chép vào phim người dùng.
