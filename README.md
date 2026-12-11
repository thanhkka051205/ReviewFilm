# Auto Movie Review Tool (3–15 phút | OmniVoice + AI Script + FFmpeg)

Tool tự động tạo video review phim dài **3–15 phút** (`180s–900s`) từ 1 video phim gốc, kèm **giao diện Web UI (Gradio)** và **CLI**:
- **Giao diện trực quan (`app_ui.py`)**: Chọn video, chỉnh thời lượng 3–15 phút, chọn tỷ lệ 16:9 / 9:16, upload giọng mẫu OmniVoice, sửa kịch bản ngay trên web và xem trước video MP4 thành phẩm.
- **Cắt cảnh highlight đúng luật bản quyền**: Mỗi cảnh **≤ 14 giây**, khoảng cách giữa 2 cảnh liên tiếp trong phim gốc **≥ 8 giây**, tự động chia nhỏ khi đoạn thuyết minh dài hơn 14s để không bao giờ vượt ngưỡng 14s/cảnh.
- **Viết kịch bản bằng AI**: Tự động nhận diện thoại từ video bằng `faster-whisper` (hoặc đọc file `.srt` có sẵn), kết hợp dữ liệu cảnh quay để viết kịch bản review hoàn chỉnh theo thời lượng mục tiêu.
- **Thuyết minh OmniVoice**: Hỗ trợ `k2-fsa/OmniVoice` (600+ ngôn ngữ) ở cả chế độ **Local Python** (Voice Cloning kèm cache `.pt` hoặc Voice Design) và **HTTP API**.
- **Phụ đề đa ngôn ngữ**: Tự động dịch & xuất `.srt` nhiều ngôn ngữ, burn-in `.ass` (hỗ trợ song ngữ) và mux soft-sub vào file `.mp4`.
- **Dựng hoàn chỉnh bằng FFmpeg**: Trộn giọng OmniVoice + âm thanh gốc (ducking) + nhạc nền (BGM), chuẩn hóa âm lượng `-14 LUFS`, xuất MP4 H.264/AAC.

## 1. Cài đặt

1. Cài **FFmpeg** (bắt buộc có `ffmpeg` và `ffprobe` trong `PATH`).
2. Tạo môi trường ảo Python 3.10+ và cài thư viện:

```bash
python -m venv .venv
# Windows:
.venv\Scripts\activate
# Linux/macOS:
# source .venv/bin/activate

pip install -r requirements.txt
```

3. Cài PyTorch (theo CUDA trên máy) và **OmniVoice**:

```bash
pip install torch torchaudio --index-url https://download.pytorch.org/whl/cu128
pip install "omnivoice[tn]"
```

4. Copy `.env.example` thành `.env` và điền API Key (`OPENAI_API_KEY` hoặc `GEMINI_API_KEY`) cùng cấu hình OmniVoice (hoặc nhập trực tiếp trên giao diện Web UI).

## 2. Mở Giao Diện Web UI (Khuyên dùng)

Trên Windows, chỉ cần **nháy đúp vào file `run_ui.bat`** hoặc chạy:

```bash
python app_ui.py
```

Trình duyệt sẽ tự động mở tại `http://127.0.0.1:7860`.

## 3. Dùng qua dòng lệnh (CLI)

```bash
python main.py --input "movie.mp4" --title "Tên Phim" --duration 360 --lang vi --sub-langs "vi,en"
```

## 4. Kiểm thử luật cắt cảnh

```bash
python -m unittest discover -s tests
```
"# ReviewFilm" 
