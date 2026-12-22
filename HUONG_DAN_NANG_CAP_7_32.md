# Auto Review Studio 7.32 — Offline Subtitle Engine

## Cập nhật từ 7.31

Tắt Studio và sao lưu thư mục. Giải nén PATCH (các file nằm ở gốc ZIP) vào thư mục đang cài 7.31, ví dụ `D:\auto_movie_review`, chọn ghi đè. Không xóa `du_an`, `.env`, `_ai_cache`, model, hay môi trường giọng đọc. FULL là mã nguồn hoàn chỉnh nếu muốn cài mới. Mở Studio, Ctrl+F5, kiểm tra log có `Studio 7.32`. Không bật `Lấy lại cả tập đã có SRT` trừ khi chủ động muốn thay phụ đề nguồn.

## 1. Cài bộ OCR offline

- Cài Python 3.12 x64 (có `py` launcher) và Git for Windows từ trang chính thức. Studio có thể tiếp tục sử dụng Python hiện có; không cần hạ phiên bản của Studio.
- Thư mục Studio cần đường dẫn ASCII không có khoảng trắng (ví dụ `D:\auto_movie_review`), do giới hạn đường dẫn của VSE. Phim gốc có thể có dấu và khoảng trắng: adapter chuẩn bị tên tạm ASCII bằng hardlink hoặc sao chép, không sửa phim gốc. Sao chép qua ổ đĩa khác cần dung lượng trống.
- Vào phần Phụ thuộc -> VSE Offline -> Cài đặt hoặc chạy `setup_subtitles_offline.bat` sau khi tắt các công việc đang chạy. Cần Internet và dung lượng cho lần tải mã nguồn, trọng số, thư viện; ZIP Studio không chứa các model nặng. Bộ cài không thay đổi chính sách PowerShell, không cài chung vào môi trường TTS.
- Bộ cài lấy đúng commit `49983ecd4e8f27bbaec0ed34039cabab8bae87c1` của VSE, cài vào `.venv_vse` và `vendor/vse732`. Kiểm tra import và trọng số trước khi ghi trạng thái đã cài. Nút Cập nhật kiểm tra/cài lại bản đã khóa tương thích, không tự chạy nhánh GitHub mới chưa kiểm thử.
- Mặc định Auto Offline ưu tiên VSE; nếu VSE chưa có hoặc lỗi và Tesseract đã có trong PATH thì thử Tesseract cục bộ. Tesseract cần gói ngôn ngữ tương ứng, ví dụ `vie` cho VietSub. Tesseract là dự phòng, không phải VSE và có thể bỏ sót chữ hiện ngắn. Chọn VSE trực tiếp nếu không muốn dự phòng. Với GPU, bộ VSE mặc định cài runtime CPU tương thích; muốn tăng tốc GPU cần cài runtime phù hợp theo README chính thức của VSE trong đúng `.venv_vse`, không cài vào môi trường Studio. Chưa thử cài hoặc chạy VSE thật trên Windows.
- Whisper sử dụng faster-whisper sẵn có của Studio. Model Whisper cần tải lần đầu. Đường ASR mới tự chọn CUDA float16 nếu CTranslate2 báo có CUDA, nếu thiếu runtime hoặc lỗi GPU phù hợp thì thử CPU int8. Không dùng Gemini cho ASR. Model `large-v3-turbo` ưu tiên tốc độ, `large-v3` để thử ưu tiên độ chính xác, `medium` khi CPU/RAM hạn chế. Độ chính xác tùy ngôn ngữ, tạp âm, chất lượng thoại; không có model nào cam kết đúng từng chữ.

## 2. Lấy phụ đề cả danh sách

Trong Dựng phim -> Phim nguồn, nạp các tập rồi chọn:

| Thiết lập | Gợi ý Kyoufu Collector VietSub |
|---|---|
| Phạm vi lấy phụ đề | Tất cả tập trong danh sách |
| Nguồn cần lấy | Cả hai · Thoại + chữ màn hình |
| OCR | Auto Offline · VSE trước |
| Chữ màn hình | Tiếng Việt |
| Vùng chữ | 36% dưới khung hình; chọn toàn khung nếu chữ ở chỗ khác |
| Chất lượng | Cân bằng; Kỹ hơn để kiểm tra lại ASR yếu |
| Tiếng thoại gốc (mục kịch bản) | Auto, hoặc ngôn ngữ thực tế của audio (ví dụ Nhật nếu có) |
| Rãnh âm thanh (mục Chép tiếng gốc) | 1; đổi nếu file có nhiều rãnh và muốn lấy bản lồng tiếng |
| Whisper | Large v3 Turbo; Medium nếu CPU quá chậm |
| Số tập song song | 2, tăng tối đa 3 nếu máy đủ RAM |

Bấm Lấy SRT + TXT. Auto khác Cả hai: Auto ưu tiên SRT đã nhập, phụ đề nhúng, rồi OCR cục bộ đối với nguồn nhận diện VietSub/EngSub; nếu thiếu thì nghe thoại. Chọn Cả hai nếu muốn hai nguồn độc lập. Chỉ chữ màn hình bỏ qua ASR; Chỉ lời nói gốc bỏ qua OCR. Nút Chép tiếng gốc riêng xuất SRT/TXT mà không thay SRT dự án. Không tự dịch tiếng Nhật thành tiếng Việt hoặc dùng ASR tiếng Nhật thay cho bản VietSub một cách âm thầm.

Nếu một số tập chưa đủ, chọn Chạy lại các tập chưa đủ nguồn ngay sau lượt chạy (dùng lại thiết lập vừa chạy, chỉ các ID chưa thành công; nếu mở lại ứng dụng, chọn lại danh sách và chế độ tương ứng). Không cần xóa cache. Mỗi nguồn hoàn thành được lưu theo tập, mã nhận diện nguồn và thiết lập. ASR lưu theo cửa sổ 120 giây, OCR Tesseract lưu kết quả các ảnh đã đọc. VSE lưu khi hoàn tất toàn bộ track, nên khi VSE dừng giữa tập có thể phải quét lại track đó. Các cache OCR Gemini cũ không tự chuyển sang VSE/Tesseract; phụ đề hoàn chỉnh cũ vẫn giữ.

SRT có sẵn được giữ làm phụ đề chính nếu hợp lệ (trừ khi yêu cầu lấy lại); nếu OCR VietSub lỗi và chỉ có ASR thì báo chưa đủ nguồn, không tính là lấy đủ cả hai. Cả hai sẽ không thay bản dịch tốt đã nhập chỉ vì nghe được âm thanh khác. Khi bổ sung OCR thành công, phụ đề dự phòng từ lượt lỗi có thể được thay bằng chữ màn hình.

## 3. Kết quả mỗi tập

- `input.srt`, `source_accurate.srt`, `loi_phu_de.txt`: nguồn chính đã chọn và bản văn bản.
- `source_screen.srt`, `source_screen.txt`: chữ nhận dạng trên khung hình.
- `loi_thoai_goc.srt`, `loi_thoai_goc.txt`: lời nghe từ rãnh âm thanh đã chọn.
- `source_embedded.srt`, `source_embedded.txt`: phụ đề nhúng nếu Auto cần trích xuất.
- `subtitle_report732.json`: các track, engine, lỗi, trạng thái hoàn tất/chưa đủ, ngôn ngữ ASR, vùng ASR cần kiểm tra và mốc chồng thời gian giữa OCR và ASR (không phải xác nhận bản dịch chính xác).
- `_subtitle732/manifest.json` và các cache cục bộ. `vse.log` trong thư mục này để chẩn đoán VSE.
- `Phu_de_va_loi_thoai.zip`: tập hoàn tất và tập có dữ liệu một phần, mỗi tập riêng, kèm Bao_cao.txt. Không coi tập lỗi một nguồn là đã xong.

AI review sử dụng phụ đề chính và bổ sung bằng chứng thoại/chữ của đúng file nếu có. Không đổi người nói khi thiếu căn cứ, không tự dịch/ghi đè hai track. Cơ chế viết kịch bản và đọc hình AI vẫn dùng Gemini như trước (tối đa 3.6), chỉ bước phụ đề offline không cần gọi Gemini. Vẫn giữ chế độ tập lẻ, nối tiếp, season và trọn bộ.

## 4. Kiểm tra chất lượng và tốc độ

VSE tìm khung chữ và thời điểm xuất hiện bằng VideoSubFinder / PP-OCRv5; lựa chọn Fast/Auto/Accurate theo engine. Tesseract đọc ảnh một lượt FFmpeg, lấy mẫu 0,75 / 0,5 / 0,25 giây theo chất lượng; không nối qua mẫu trống đã xác nhận, không dùng phép so gần đúng để bỏ dấu tiếng Việt. Tesseract vẫn có thể đọc nhầm chữ hoặc bỏ sót câu ngắn.

ASR dùng VAD, mốc theo từ, cửa sổ có phần chồng để giảm mất từ ở ranh giới. Cân bằng/nhanh chạy một lượt; Kỹ hơn thử đọc lại các cửa sổ có dấu hiệu độ tin cậy thấp. Nếu hai lượt không thống nhất, báo cần kiểm tra, không dùng Gemini tự sửa lời. Kiểm tra mốc thời gian không đảm bảo đúng chính tả/tên riêng. Khác biệt giữa thoại Nhật và VietSub là bình thường, không coi là lỗi chỉ vì nội dung hai ngôn ngữ khác nhau.

10 tập có thể mất thời gian tùy CPU/GPU, không có cam kết nhanh hơn trên mọi máy. Số tập song song giới hạn 1–3; VSE và Whisper mỗi bộ máy xử lý một tác vụ một lúc để tránh tràn RAM/VRAM, Tesseract tối đa 2. Các bước khác có thể chồng thời gian. Không tăng số API key để vượt giới hạn dịch vụ. Tập 10 báo CalledProcessError trong ảnh của bạn nhưng thiếu stderr, chưa xác định được nguyên nhân gốc; bản mới lưu thông tin lỗi bộ giải mã trong báo cáo nếu có.

## 5. Nguồn GitHub chính thức đã kiểm tra

- https://github.com/nghiencuuthuoc/video-sub-pdf — quy trình batch faster-whisper, SRT/TXT, bỏ qua file hoàn thành. Chưa thấy license công khai trong metadata đã đọc nên không sao chép mã dự án này vào Studio. Không tích hợp PDF.
- https://github.com/hclivess/whisperer — MIT; VAD, mốc từ, xác minh nhiều lượt, resync. Studio triển khai riêng cache cửa sổ và kiểm tra lại vùng yếu bằng faster-whisper; không nhúng nguyên GUI, không tích hợp whisper.cpp hoặc toàn bộ thuật toán resync của Whisperer.
- https://github.com/YaoFANGUK/video-subtitle-extractor/tree/49983ecd4e8f27bbaec0ed34039cabab8bae87c1 — Apache-2.0. Adapter chạy `SubtitleExtractor` từ bản cài tách riêng, không đóng gói source/model/binary VSE trong ZIP Studio. Giữ LICENSE và thông báo upstream trong bản cài. Kiểm tra giấy phép các phụ thuộc và model riêng nếu phân phối EXE.

## 6. Kiểm thử và giới hạn bản này

12 test mới đạt: nhập hai nguồn khác nhau, cache, thay đổi video, giữ SRT nhập, retry thiếu, không gọi cloud, khoảng trống, ASR kiểm tra lại, hủy tác vụ, fallback OCR, batch lỗi một tập rồi thử lại, Tesseract thật trên clip 7 giây. 56 test hồi quy riêng đạt (batch, Studio, season, API và giao diện backend). Toàn bộ suite bị giới hạn thời gian nên chưa có kết quả hoàn chỉnh. Xem `KIEM_THU_7_32.log`.

Tesseract trên video tổng hợp 7 giây cho hai câu tiếng Việt đúng mẫu ở mốc 0–3 và 4–7 giây; đây là dữ liệu chữ nền đen đơn giản, không đại diện anime thực tế. VSE/Whisper được kiểm tra bằng dữ liệu giả lập, không có GPU/Windows hoặc toàn bộ nguồn Kyoufu Collector trong môi trường này. Chưa benchmark cả tập, chưa xác nhận mọi ký tự chính xác. EXE/APK giữ bộ build trước; chưa biên dịch lại. APK là điều khiển PC qua LAN, không chạy VSE/Whisper độc lập trên Android.
