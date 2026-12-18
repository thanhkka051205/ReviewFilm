# Auto Review Studio v7.42 — Bản vá & Tích hợp AI-Content-Studio + Movie Narrator

## Các thay đổi chính
1. **Tích hợp 2 repo GitHub miễn phí (module `script_engines_gh.py`)**:
   - **Auto · AI-Content-Studio (Mặc định):** https://github.com/naqashafzal/AI-Content-Studio — kiến trúc đa agent (Hook → Kể chuyện tự nhiên → QA tự chấm & tự sửa `<80` điểm), mô phỏng giữ chân 5 nhóm khán giả, tự chuẩn hóa viết tắt khi đọc TTS (ví dụ `NHK` → `đài truyền hình Nhật Bản`).
   - **Movie Narrator:** https://github.com/zcbacxc/movie-narrator — chọn góc nhìn người kể (`omniscient` / `character` / `detective`), chế độ đua **1–3 bản nháp** tự chọn bản điểm cao nhất, xuất `script_tap_XX.md`.
   - **Kết hợp cả 2 (Hybrid):** góc nhìn & đua bản nháp của Movie Narrator + QA giữ chân của AI-Content-Studio.
   - **Bản gốc v7.42 (Classic):** giữ nguyên prompt gốc để dự phòng.
   - **Giao diện chọn Engine** đã thêm vào cả bàn dựng chính (`app739`) và bàn lô hàng loạt (`app741`).

2. **Sửa dứt điểm lỗi `AI chưa trả dữ liệu hợp lệ: Cần mảng segments`**:
   - Nâng cấp `config.extract_json_object` (bỏ markdown fence, sửa dấu phẩy thừa, tự bọc mảng JSON trần thành `{"segments": [...]}`).
   - Chuẩn hóa tự động các key tương đương (`scenes`, `items`, `results`, `data.segments`, `narration`, `text`, `voiceover`, `content`, object đơn lẻ).
   - Bổ sung nhắc định dạng JSON tường minh khi thử lại và fallback an toàn `clip_indices` / `evidence_id` khi cắt nhỏ nhóm.

3. **Sửa dứt điểm lỗi Voicebox hiển thị `[object Object]` & cải thiện trải nghiệm chọn giọng**:
   - `studio_server.py`: `/api/voicebox/profiles` trả thêm `display_label`, `by_language`, `vietnamese_count`, sắp xếp ưu tiên giọng tiếng Việt lên đầu.
   - `web/app739.js`: khung **Trạng thái Voicebox Offline** hiển thị danh sách giọng rõ ràng (tên, ngôn ngữ, engine, loại, ID), có **ô tìm kiếm** và **lọc theo ngôn ngữ**.
   - Cả `web/app739.js` và `web/app741.js`: dropdown giọng đọc hiển thị luôn **mô tả giọng tiếng Việt** từ `voice_catalog.json` (ví dụ `Thiện Minh — Nam · Bắc · Phong cách kể chuyện`).

## Cách cài đặt
- **Cách nhanh (file Patch):** Giải nén `Auto_Review_Studio_v7_42_Patch_GH.zip` **đè trực tiếp** vào thư mục `Auto_Review_Studio_v7_42` hiện có trên máy bạn.
- **Khởi động lại** Studio (`CHAY_STUDIO.bat` hoặc `run_ui.bat`) và bấm **`Ctrl + F5`** trên trình duyệt để xóa cache giao diện cũ.
