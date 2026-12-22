# Báo cáo kiểm thử Review Studio 7.39

## Kết quả

Lượt kiểm thử hợp nhất bắt đầu **00:57:52 ngày 16/12/2026, giờ Việt Nam**, chạy trên Linux x86_64 với Python 3.12.16, bằng CPU.

**607 trường hợp riêng biệt: 605 đạt, 2 bỏ qua, 0 thất bại và 0 lỗi thực thi.** Không có mã test trùng được cộng hai lần. Thời gian của bộ kiểm thử: **97,688 giây**. Đây là thời gian chạy các bài kiểm thử, không phải tốc độ dựng một tập phim.

| Nhóm | Ca đạt | Phạm vi |
|---|---:|---|
| Chức năng nền từ 7.38 và các bản trước | 436 | Review, timeline, quản lý model, voice, phụ đề, media, CPU, cache, phục hồi và công cụ liên quan |
| Vietsub workbench mới | 64 | Nhập/sửa/duyệt, timing, bản gốc/bản dịch, revision, provenance, dịch giả lập, mux và burn thật |
| Bộ dịch CPU mới | 42 | Runtime local-only, ngôn ngữ, tokenizer, đầu ra, cache, giới hạn, hủy, trình cài; native inference được giả lập |
| Quy trình/dự án và ghép giọng | 38 | Setup riêng, nhập audio/video, thứ tự mùa, khóa tác vụ, hủy chờ, PCM/SRT, luồng hình và rãnh phụ đề nhúng |
| Tính toàn vẹn giọng đã tạo | 25 | Hash WAV/SRT, sample rate/kênh/số mẫu, tệp thay đổi, bản thu ngoài, cache và xuất lại |
| **Tổng Python đạt** | **605** | **Hai ca bỏ qua được ghi riêng bên dưới** |

Các kết quả chi tiết theo mã ca nằm trong `KET_QUA_KIEM_THU_7_39.json` và log đầy đủ `KIEM_THU_7_39.log`.

## Hai trường hợp bỏ qua

1. Bộ clone CPU 6.1 cũ không còn thuộc giao diện mã 7.x. Dữ liệu gốc vẫn giữ ở `legacy_tests_original`; các kiểm thử clone còn phù hợp vẫn được chạy.
2. Ca nhận chữ tiếng Việt thật yêu cầu OCR/font tiếng Việt mà môi trường kiểm thử này chưa cài. Không đánh dấu ca này là đạt.

## Những phép thử dùng tệp và FFmpeg thật

- Ghép WAV mono 24 kHz có tổng **36.004 mẫu**; mốc câu hai đúng vị trí mẫu thứ 24.001; SRT giữ nguyên tiếng Việt và quy đổi về mili giây.
- Ghép giọng vào video: hash của dữ liệu luồng hình trước và sau khớp, không mã hóa lại hình.
- Giọng dài hơn nguồn bị từ chối; không cắt mất lời để làm cho video có vẻ hoàn tất.
- Sub mềm: nội dung các khung hình sau giải mã giữ nguyên, hai rãnh AAC được giữ.
- Burn chữ: giữ 320×180, 12 FPS, số khung hình và hai rãnh âm thanh; kiểm tra chữ thực sự làm thay đổi vùng hình. Đây là phép thử kỹ thuật, không phải đánh giá chất lượng thị giác cho mọi phim.
- Video có `mov_text` giữ phụ đề cũ khi ghép sang MKV. Nguồn FLAC giữ codec âm thanh bằng MKV.
- Video có rãnh sub Nhật được lấy trực tiếp với đúng ngôn ngữ `ja` dù OCR để `vi`; không chạy ASR thừa.
- Hủy render hoặc lỗi kiểm tra bản cuối không ghi đè kết quả trước đó.
- WAV/SRT bị sửa, kể cả cùng kích thước hoặc khôi phục mtime cũ, không được dùng lại như bản giọng hợp lệ.

## Các lỗi thực sự đã tìm và sửa trong lượt nâng cấp

1. Lựa chọn rãnh âm thanh của giao diện chưa đi tới tham số rãnh của extractor.
2. Ngôn ngữ OCR bị dùng làm bộ lọc cho phụ đề nhúng, khiến bỏ qua rãnh Nhật phù hợp.
3. Nhập SRT thủ công sau một lượt OCR lỗi có thể kế thừa nhầm trạng thái nguồn thiếu hoặc ngôn ngữ cũ.
4. Bản dịch nhập ngoài làm mất cảnh báo/độ đầy đủ của lời gốc.
5. SRT giọng đã lưu có thể bị dùng lại sau khi WAV bị thay đổi.
6. Chữ ký và cache bản thu ngoài thiếu nhận diện nội dung `take`/`take_srt`.
7. Hủy tác vụ trong hàng đợi chưa giải phóng khóa dự án ngay.
8. Chuyển không gian làm việc có thể khôi phục setup cũ sau khi sửa ở trình nâng cao.
9. Hai bộ khác nhau đều đặt SS1 có thể bị gộp lựa chọn; nay dùng mã nhóm riêng và lưu thứ tự.
10. Cảnh báo từ bộ dịch bị rơi khi lưu tài liệu; nay giữ theo mã câu và hiển thị khi chưa duyệt.
11. Tên gốc trùng nhưng bản dịch mâu thuẫn bị âm thầm lấy dòng sau; nay báo lỗi rõ.
12. Một số thao tác frontend chưa chờ lưu xong, không gửi đúng rãnh xuất, hoặc bỏ cờ chưa lưu sau lỗi revision; đã sửa và có kiểm thử logic.
13. Mở JSON qua tuyến media mới quá rộng; nay chỉ cho phép các báo cáo cụ thể, không công khai JSON kịch bản/dự án qua tuyến đó.

## Giao diện

`node --check web/app739.js` đã đạt. **19 kiểm tra logic giao diện đều đạt** trong `tests/ui739_contract_checks.cjs`, dùng DOM giả lập và phản hồi API giả lập; log `KIEM_THU_GIAO_DIEN_7_39.log` ghi từng trường hợp. 19 kiểm tra này được báo riêng, không cộng vào 607 ca Python.

Các ca bao gồm năm quy trình, chọn ngôn ngữ, lưu tên/glossary, xung đột revision, giữ sửa đổi chưa lưu, chờ lưu hoàn tất, mốc nhập sai, dữ liệu track khi xuất sub mềm/burn, provenance nhập nguồn, engine dịch, và không lưu API key trong thiết lập dự án.

**Chưa kiểm tra giao diện bằng trình duyệt đồ họa thực**: môi trường không có Chromium dùng được và việc tải trình duyệt không thành công; trình duyệt cloud không nối tới dịch vụ local. Không có ảnh chụp giao diện hay xác nhận bố cục/playback Android thực trong báo cáo này.

## Kiểm tra nhanh trên PC

`KIEM_TRA_739.bat` chạy `check_workbench739.py`, kiểm tra import/tài nguyên giao diện, tạo WAV/SRT từ mẫu âm thanh thật, tạo và giải mã H264/AAC bằng FFmpeg. Ba phép kiểm tra này đã chạy đạt trong môi trường phát triển.

Trạng thái model được báo riêng. Có thư viện hoặc file model không có nghĩa mọi câu ASR/dịch/TTS đã đạt chất lượng. Chương trình kiểm tra nhanh không tải model và không gọi API viết kịch bản.

Muốn chạy bộ Python đầy đủ trong môi trường Studio đã cài các dependency, dùng `test_studio.bat`. Kiểm tra logic UI riêng cần Node.js: `node tests/ui739_contract_checks.cjs`. Node không cần thiết để chạy ứng dụng.

## Những điều chưa được chứng minh

- Chưa chạy toàn bộ pipeline với tập Kyoufu Collector bị lỗi của bạn vì chưa có byte nguồn đó trong lượt này.
- Chưa cài và chạy thật M2M100/Whisper/Paddle/TTS trên Windows CPU của bạn. Các ca mô hình trong bộ test chủ yếu giả lập để kiểm tra giao thức, cache và xử lý lỗi. Trình cài dịch có bước chạy inference thật trên máy người dùng trước khi công nhận model.
- Chưa đo tỷ lệ lỗi từ/nhân vật/bản dịch theo bộ phụ đề tham chiếu do người kiểm định. Vì vậy không có tuyên bố Vietsub chính xác 100%.
- Chưa đo một phim 23 phút thành review 7–8 phút trên CPU của bạn; không có cam kết 8–10 phút hoặc tốc độ nhanh gấp 5–10 lần.
- Chưa chạy UI thực trên Chrome Android/Windows, chưa build APK/EXE mới.

Các lượt kiểm tra chuẩn bị từng phát hiện thiếu dependency trong môi trường phát triển và các lỗi nêu trên; chúng đã được xử lý trước lượt hợp nhất cuối. Log của lượt cuối được giữ nguyên, không đổi lỗi thành đạt hoặc bỏ qua để làm đẹp số liệu.
