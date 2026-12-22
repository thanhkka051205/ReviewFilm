# Auto Review Studio 7.27 — Tối ưu tốc độ / Gemini tối đa 3.6

## Cập nhật
Tắt Studio và mọi tiến trình đang xử lý/cài thư viện. Sao lưu thư mục ứng dụng. Giải nén PATCH trực tiếp vào thư mục v7.26, chọn ghi đè. Không xóa .env, .venv, du_an, timeline_audio, model hoặc cache. Chạy CHAY_STUDIO.bat rồi Ctrl+F5. Chọn Mẫu review anime TikTok, thời lượng Auto, model Auto. Các model Gemini đã lưu vượt 3.6 chuyển về Auto trong cùng nhóm chi phí. Free Tier vẫn cần xác nhận project miễn phí. Không tự mở khóa trả phí. Không phải tạo lại bản đã có WAV và timeline hợp lệ.

## Model
Giới hạn Gemini dùng để viết/đọc ảnh/kiểm tra review là 3.6 trở xuống. Nạp danh sách API lọc cả 3.7/3.8/4.x và alias không xác định phiên bản; lấy các model còn được API liệt kê, tương thích và phù hợp giá. Danh sách thực tế không bảo đảm mọi khóa có quota. Các model TTS riêng không bị giới hạn này. Các API classic đời cũ ngoài Studio vẫn giữ cách tương thích trước đây. Auto bắt đầu từ model mới nhất trong nhóm hợp lệ; sau khi thành công giữ model/khóa đó cho tác vụ phù hợp. Không thử model mới hơn chỉ vì đã hết cooldown. Model đọc ảnh và viết lời có trạng thái riêng; model đọc ảnh thành công được ưu tiên cho viết nếu phù hợp. Không thay đổi bộ lọc chi phí v7.25.

## Tốc độ
- Với preset anime và Auto, thời gian chờ SDK mỗi ứng viên đặt tối đa 22 giây (đọc ảnh), 32 giây (viết), 12 giây (lọc đầu/cuối); ngân sách thử tương ứng 90/105/28 giây. Giới hạn chờ SDK không phải cam kết tổng thời gian tác vụ, mạng/SDK/giãn quota có thể ảnh hưởng. Lỗi timeout nghỉ model 180 giây; lỗi máy chủ nhanh hai lần cũng nghỉ. Giữ model thành công. Lưu lại phần hợp lệ khi phải dừng.
- Không upscale ảnh gốc nhỏ khi gửi AI, vẫn giữ số ảnh và mốc hình; giữ một ảnh toàn khung khi cắt viền để đọc chữ. Cache JPEG theo nguồn, mốc, crop và kích thước file/mtime, kiểm tra JPEG trước khi dùng. Dùng lại bản nhận dạng thoại chính xác cùng nguồn/cấu hình (cache theo dự án).
- Giữ pipeline giọng đọc và cache WAV, không thay giọng hoặc bỏ kiểm tra nội dung. Không thay tốc độ nói, tốc độ hình 1.0x, số FPS hoặc chất lượng xuất để tăng tốc giả.
- Với nhiều góc và không trộn tiếng gốc, chỉ stream-copy khi header codec và thông số các góc tương thích. Tạo âm thanh nền im lặng đúng clock, kiểm tra số frame, fallback sang encode nếu cần. Không quét pixel từng clip thêm một lần khi preset đã thực hiện QA video cuối; vẫn kiểm tra số frame, A/V và chất lượng cuối. Render legacy giữ QA cũ.

## Cài đặt / cập nhật
Giọng đọc > Dữ liệu hệ thống: Chưa cài => chỉ nút Cài đặt; Đã cài => chỉ nút Cập nhật. Cài từng mục rõ ràng, không tự tải các engine lớn khi cài phần lõi. Dừng job phim trước khi cài. Không cập nhật OmniVoice khi đang chạy Studio bằng môi trường clone.
- OmniVoice: cài riêng .venv_omnivoice, giữ chế độ CPU/GPU đã chọn, mở CHAY_STUDIO_CLONE.bat sau khi cài. Bộ cài dùng cấu hình thư viện tương thích và kiểm tra import.
- Voicebox Offline: nút cài/cập nhật bộ chạy v0.7.3 tương thích (không tự nâng lên phiên bản chưa thử). Kiểm tra SHA256 từ metadata release; nếu không có SHA256 thì từ chối cài tự động. Giữ dữ liệu/profile/model và backup bộ chạy cũ. Lần đầu cần Internet; chạy setup_voicebox_offline.bat để tải model/profile; sau đó mới dùng offline.
- VibeVoice: cài thư viện chính thức vào .venv_vibevoice, cần Python 3.12 x64 và Git. Cần chạy riêng API tương thích ở 127.0.0.1:8000, tải model; trạng thái đã cài thư viện không có nghĩa server đã hoạt động. Không cài Transformers vào .venv chính từ trình cài riêng này.
- VieNeu cài lại wheel đi kèm; FFmpeg cài bản tương thích; Piper cập nhật package và nạp model. Nút cập nhật có nghĩa cập nhật/cài lại bản tương thích, không phải nâng vô điều kiện lên mọi bản mới.

## Kiểm thử
210 test hồi quy chạy đầy đủ trên mã 7.27: 206 đạt, 4 skip (3 thiếu SDK, 1 clone cũ). 4 test bổ sung: đều đạt. Tổng hợp 214 mục, 210 đạt, 4 skip, 0 failure/error. Kiểm tra cú pháp Python/JS đạt. Kiểm tra nút hiển thị bằng mã JS và API cài bằng subprocess giả lập, chưa chạy bộ cài trên Windows, chưa kiểm thử model/API thật. Lượt benchmark 720p dài hơn bị timeout, không dùng làm số liệu. Phép đo ngắn từ phim Frieren gốc (4 ảnh cùng mốc; 1 câu 3 giây, 2 góc, 640x360/30 FPS, CPU, không gồm gọi AI/TTS hoặc export toàn phim):

| Chỉ số | v7.26 | v7.27 |
|---|---:|---:|
| Dung lượng 4 JPEG | 103,028 B | 75,907 B |
| Trích ảnh lần đầu | 0.931 s | 1.013 s |
| Trích lại cùng ảnh | 1.075 s | 0.001 s |
| Render hai góc | 2.623 s | 2.43 s |
| Số frame giải mã được | 90 | 90 |

Đây là một lượt đo ngắn, không ngoại suy tốc độ cả phim. Nút thắt lớn vẫn là thời gian API, quota, tốc độ giọng và phần cứng máy.
