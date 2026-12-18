# Review Studio 7.39 — giao diện PC & Android, Vietsub và giọng → SRT

Ngày phát hành: 16/12/2026, múi giờ Việt Nam. Nền mã: bản FULL 7.38 đã lưu của bạn.

## 1. Bản này thay đổi gì?

Trang chính được viết lại theo dạng ứng dụng: thanh điều hướng bên trái trên PC, thanh điều hướng dưới trên màn hình nhỏ, năm loại dự án và bốn bước **Nguồn → Thiết lập → Biên tập → Xuất**. Nút **Lưu tất cả** nằm cố định ở cuối màn hình dự án. Thiết lập nâng cao nằm trong mục mở rộng, không dồn mọi công cụ lên một trang.

| Loại dự án | Công cụ trong không gian riêng | Kết quả |
|---|---|---|
| Thuyết minh | Lời dẫn, giọng CPU, nghe thử, tốc độ, nghỉ câu, mức tiếng phim gốc | WAV, SRT theo giọng đã tạo, TXT và video ghép giọng |
| Vietsub | Lấy lời gốc, nhập phụ đề, chọn ngôn ngữ/rãnh, dịch offline, bảng tên, đối chiếu từng câu | SRT/VTT/ASS; video có sub mềm hoặc chữ gắn trên hình |
| Review phim | Thể loại, tên nhân vật, nguồn, kịch bản, giọng kể, hình và thời lượng đầu ra | Video review, lời kể, SRT và các tệp cũ tương ứng |
| Phim bộ | Tên phim, mùa SS1/SS2, tập, thứ tự, thiết lập chung, review từng tập/cả mùa/trọn bộ | Giữ công cụ xử lý nhiều tập của bản trước |
| Giọng → SRT | Nhập audio hoặc video đã có lời nói, chọn ngôn ngữ và rãnh, nhận dạng và sửa mốc | SRT/VTT/ASS lời nói trong tệp |

Thiết lập của từng loại được lưu riêng trong cùng dự án. Chuyển loại bằng tên quy trình dưới tên dự án. Dự án cũ vẫn mở được. Nút **Trình dựng nâng cao** mở `/classic` để dùng timeline, đổi cảnh, bản thu ngoài và các công cụ chuyên sâu đã có.

Đây là gói FULL mã ứng dụng và tài nguyên giao diện, có trình cài các thành phần phụ thuộc. ZIP không kèm toàn bộ model nhiều GB, môi trường Python, phim, API key hoặc dữ liệu dự án cá nhân. Nâng cấp tại chỗ sẽ tiếp tục dùng các model đã cài trên PC.

## 2. Nâng cấp trên máy đang có 7.37/7.38

1. Đợi tác vụ đang chạy kết thúc hoặc dừng bằng nút Dừng; đóng cửa sổ Studio trên PC.
2. Sao lưu thư mục `D:\auto_movie_review` hoặc ít nhất mã chương trình và các dự án quan trọng.
3. Giải nén ZIP. Chép **nội dung bên trong thư mục FULL** vào `D:\auto_movie_review`, đúng nơi có `run_ui.bat`, chấp nhận thay các tệp chương trình.
4. Giữ nguyên `.env`, `.venv`, `.venv_vse`, `.venv_translation739` nếu có, `du_an`, model đã tải, `vendor` hiện có, cache giọng và phim nguồn. Khi Windows hỏi, hợp nhất thư mục; không xóa thư mục model để thay bằng thư mục rỗng.
5. Chạy `run_ui.bat`, mở địa chỉ mà chương trình in ra, thường là `http://127.0.0.1:7860`. Làm mới trang bằng Ctrl+F5 nếu vẫn thấy giao diện cũ.
6. Có thể chạy `KIEM_TRA_739.bat` để kiểm tra bộ lõi trên máy. Kết quả được ghi vào `KIEM_TRA_739_MAY_CUA_BAN.json`.

Chỉ nâng giao diện không yêu cầu cài lại Paddle/OCR đã chạy được. Nếu môi trường `.venv` chưa có hoặc bị hỏng, dùng `setup_windows.bat` rồi chạy lại. Trình cài dịch riêng không cài CUDA và không thay Torch/Paddle đang dùng trong Studio.

## 3. Dùng trên Android

Chạy `run_android.bat` **trên PC**. Mở địa chỉ LAN cùng tài khoản/mật khẩu được in trong cửa sổ lệnh bằng trình duyệt Android, trên cùng mạng với PC. PC tiếp tục giải mã, OCR, ASR, dịch, tạo giọng và render bằng CPU; điện thoại dùng để nhập tệp, sửa, xem hàng đợi và tải kết quả.

Bản này không phải APK tự chạy các model trên điện thoại. ZIP giữ mã đóng gói Android/Windows từ dự án; không có APK hay EXE mới đã biên dịch. Trình duyệt có thể không phát được một số codec MKV/HEVC mặc dù FFmpeg trên PC vẫn xử lý được. Khi đó đối chiếu bằng trình phát trên PC hoặc dùng bản preview có codec được trình duyệt hỗ trợ.

## 4. Luồng Vietsub nên dùng

### Chọn đúng lời nguồn

Tạo **Vietsub**, nhập video, sau đó vào **Thiết lập**:

- Chọn ngôn ngữ **lời đang nghe**, ví dụ Nhật cho anime tiếng Nhật, Trung cho phim tiếng Trung, Việt nếu chính bản phim đang được lồng tiếng Việt.
- Chọn rãnh âm thanh đúng. Giao diện dùng chỉ số từ **0**, tức 0 là rãnh đầu tiên, 1 là rãnh thứ hai.
- Nếu đã có SRT/VTT/ASS đúng bản phim, vào Nguồn → Nhập lời gốc. Đây thường là đường nhanh nhất vì không phải nhận dạng lại.
- Tự chọn nguồn ưu tiên phụ đề văn bản nhúng phù hợp. Bản 7.39 tách ngôn ngữ rãnh nhúng khỏi ngôn ngữ OCR và giữ ngôn ngữ thực của rãnh đã lấy.
- Chọn **Lời nói (ASR)** để chép tiếng; **Chữ trên hình (OCR)** để đọc hardsub; **OCR và ASR đối chiếu** để giữ cả hai nguồn khi cần kiểm tra. OCR và ASR có thể là hai ngôn ngữ khác nhau.

Ở chế độ ưu tiên chính xác, Whisper kiểm tra thêm các khoảng độ tin cậy thấp theo cơ chế đã có. Model cần nằm trên PC trước khi chạy offline. Đọc chữ lấy mẫu có mốc xấp xỉ và được gắn cảnh báo; không được tự coi là timing đã xác minh.

### Dịch trên CPU

M2M100 418M qua CTranslate2 INT8 được bổ sung làm tùy chọn dịch cục bộ. Model hỗ trợ Việt, Nhật, Trung và các ngôn ngữ khác; thiết lập công việc yêu cầu chọn nguồn cụ thể hoặc dùng ngôn ngữ đã nhận diện. Đây là bản dịch máy để đối chiếu, không phải chứng nhận đúng nghĩa.

Lần đầu dùng, chạy trên PC:

```bat
cd /d D:\auto_movie_review
CAI_DICH_CPU_739.bat
```

Trình cài thực hiện một lần: tìm Python x64 đang hoạt động, tạo môi trường chuyển đổi riêng, tải model gốc, kiểm tra tokenizer, chuyển INT8, chạy thử thực tế và chỉ công nhận model sau khi các bước thành công. Bản đã cài được giữ nếu việc tạo bản thay thế thất bại. Cần mạng và dung lượng cho trọng số gốc, bản chuyển đổi và môi trường cài.

Kiểm tra lại mà không cài lại:

```bat
CAI_DICH_CPU_739.bat --check
```

Khi chạy dịch trong Studio, bộ dịch đọc tệp model cục bộ; không tải ngầm và không gửi lời phim tới API ngoài. Ollama cục bộ vẫn là tùy chọn nếu bạn đã có model tương ứng. Bộ dịch mới không dùng Gemini.

Điền bảng tên dạng mỗi dòng `Tên gốc = Tên Việt` hoặc `Tên gốc → Tên Việt`. Bảng tên giúp phát hiện chỗ chưa thống nhất; không tự suy đoán quan hệ nhân vật hoặc ép thay mọi chuỗi giống nhau. Tên trùng nhưng bản dịch mâu thuẫn bị từ chối khi lưu.

### Đối chiếu và xuất

Vào **Biên tập**. Mỗi câu có lời gốc, bản đích, mốc vào/ra, nút nghe đúng khoảng đó và ô Đã đối chiếu. Có tìm kiếm, lọc câu chưa duyệt/có cảnh báo/thiếu bản dịch và phân trang.

Các kiểm tra kỹ thuật gồm câu trống, số/mã câu, mốc âm hoặc đảo, vượt thời lượng, chồng mốc, tốc độ đọc, dòng quá dài, bảng tên và cảnh báo từ nguồn nhận dạng. Các phép kiểm tra này không thể tự chứng minh xưng hô, hàm ý, phủ định hoặc tên riêng đã đúng nghĩa.

**Lưu tất cả** trước khi chuyển bước. Khi lời, mốc, ngôn ngữ hoặc bảng tên thay đổi, các trạng thái duyệt bị hủy tương ứng để tránh dùng kết luận cũ. Hai cửa sổ sửa cùng tài liệu được kiểm tra revision; cửa sổ cũ không âm thầm ghi đè cửa sổ mới.

Ở **Xuất**:

- Chọn Lời gốc, Bản Việt/bản đích hoặc Song ngữ, rồi SRT/VTT/ASS.
- Bản đích **đã duyệt** yêu cầu từng câu được đối chiếu và không còn lỗi chặn. Nguồn trích xuất chưa đủ không được gắn nhãn hoàn tất.
- Bản nháp giữ nhãn nháp; vẫn chặn dữ liệu thời gian sai và tệp không hợp lệ.
- **Sub rời · MKV** sao chép luồng hình/tiếng và thêm phụ đề; không mã hóa lại video.
- **Gắn chữ · Video** dùng CPU libx264 CRF18, preset veryfast, giữ kích thước và FPS nguồn. Đây là mã hóa lại có mất mát; không tương đương sao chép nguyên luồng. Audio được copy; codec không thích hợp MP4 chuyển sang MKV.

Bản video được giải mã kiểm tra toàn bộ trước khi nhận là thành công. Hủy tác vụ hoặc lỗi kiểm tra không ghi đè bản xuất cũ.

## 5. Giọng đọc thành SRT: hai trường hợp khác nhau

### Lời đọc do Studio tạo

Vào **Thuyết minh**, nhập video, chọn giọng CPU và nghe thử. Nhập lời ở Biên tập rồi bấm **Tạo giọng & SRT**.

Mỗi câu có WAV cuối; Studio cộng chính xác số mẫu âm thanh để tạo mốc SRT. Mốc không được ước tính từ số chữ, cũng không nhận dạng lại bằng Whisper. SRT có độ phân giải mili giây, còn thời lượng gốc được tính theo mẫu âm thanh.

Mốc này xác nhận vị trí của từng đoạn câu đã ghép, không xác nhận mô hình đã phát âm đúng từng từ. Nghe lại tên nhân vật và câu quan trọng trước khi xuất.

WAV và SRT được lưu với SHA-256, số mẫu, sample rate và số kênh. Khi một tệp bị sửa, mất hoặc không khớp thiết lập/lời mới, Studio yêu cầu tạo lại giọng thay vì ghép nhầm SRT cũ.

**Ghép thuyết minh** giữ trọn luồng hình gốc. Nếu giọng ngắn hơn phim, phần cuối giữ khoảng trống của giọng, hoặc nghe tiếng phim theo mức trộn đã chọn. Nếu giọng dài hơn phim, chương trình dừng để bạn rút lời/chọn nguồn đủ dài; không cắt mất lời hoặc tự tăng tốc phim. Muốn rút cảnh thành video review, dùng loại Review phim và timeline nâng cao.

### Video hoặc bản thu đã có người nói

Vào **Giọng → SRT**, nhập MP4/MKV hoặc WAV/MP3/M4A/FLAC/OGG/AAC, chọn đúng ngôn ngữ và rãnh, bấm Lấy lời gốc. Studio chạy ASR trên CPU và đưa kết quả vào cùng trình biên tập để sửa rồi xuất. Tiếng ồn, nhạc lớn, nói chồng và tên lạ vẫn cần đối chiếu.

## 6. Phim bộ và lưu theo mùa

Tạo Phim bộ, nhập tối đa 20 tập/lượt. Đặt tên phim, mùa và thứ tự tập bằng nút lên/xuống. Có lựa chọn xuất riêng từng tập, review cả mùa hoặc review trọn bộ. Nút Lưu tất cả lưu thiết lập chung cùng thứ tự; mỗi nhóm có mã riêng nên hai bộ đều đặt SS1 không bị gộp nhầm.

Mốc nguồn và kết quả từng tập vẫn riêng. Khi một tập thất bại, thông tin nằm trong hàng đợi; không đổi nhãn cả nhóm thành thành công. Công cụ review cả mùa dùng cơ chế đã có của 7.38; đây không phải một bộ dịch/diễn viên lồng tiếng tự động cho toàn bộ phim.

## 7. Tốc độ và chất lượng

Các cải tiến tránh công việc thừa: dùng phụ đề có sẵn, giữ cache hợp lệ, không nhận dạng lại lời do chính TTS tạo, không mã hóa lại hình ở chế độ sub mềm/ghép giọng, chia CPU và bộ nhớ có giới hạn, cho hủy ngay tác vụ chưa bắt đầu. Các bước cần kết quả của bước trước vẫn chạy đúng thứ tự.

Không tự giảm độ phân giải/FPS của bản Vietsub để đạt một con số thời gian. Model lớn, OCR toàn phim, dịch có ngữ cảnh và gắn chữ bằng CPU có thể lâu. Chưa có benchmark đầu-cuối 23 phút trên CPU của bạn, vì vậy chưa có căn cứ cam kết 8–10 phút hoặc nhanh hơn 5–10 lần.

Lỗi `Invalid NAL unit size`, `Error splitting ... NAL units` hoặc AAC `Number of bands ... exceeds limit` phải được giải quyết ở nguồn đọc được. Tăng số luồng hay đổi OCR không tái tạo được dữ liệu media thiếu/hỏng. Bộ kiểm tra nguồn và dừng lỗi xác định của 7.38 được giữ lại; cần nguồn thay thế hợp lệ khi không thể giải mã.

## 8. Hai dự án GitHub bạn gửi

- **pyVideoTrans** hỗ trợ dịch video, nhận lời và lồng tiếng với nhiều engine. Bản Studio này cho nhập/xuất SRT để chuyển qua lại; không nhúng cả môi trường phụ thuộc của pyVideoTrans vào `.venv` đang có.
- **subvid.app** được dùng để tham khảo hướng giao diện ít thao tác. Không sao chép mã dự án. LICENSE công khai là PolyForm Noncommercial 1.0.0, có hạn chế dùng thương mại; không nên coi việc kho mã tải miễn phí là quyền nhúng thương mại không điều kiện.
- M2M100 model gốc ghi giấy phép MIT và có tiếng Việt. Lựa chọn này nhằm có đường dịch CPU cục bộ rõ ràng; không khẳng định đây là model mới nhất hoặc dịch tốt nhất mọi thể loại.

Nguồn đối chiếu ngày 16/12/2026:

- https://github.com/jianchang512/pyvideotrans
- https://github.com/jianchang512/pyvideotrans/blob/main/pyproject.toml
- https://github.com/midudev/subvid.app
- https://github.com/midudev/subvid.app/blob/main/LICENSE
- https://huggingface.co/facebook/m2m100_418M
- https://opennmt.net/CTranslate2/guides/transformers.html
- https://github.com/SYSTRAN/faster-whisper

## 9. Phạm vi kiểm thử và giới hạn

Xem `BAO_CAO_KIEM_THU_7_39.md`, `KIEM_THU_7_39.log` và `KET_QUA_KIEM_THU_7_39.json` trong gói để biết số ca thực chạy, ca bỏ qua và lỗi đã sửa. Bộ mới có media tổng hợp chạy FFmpeg thật, PCM/SRT thật, API và trạng thái dự án; các mô hình AI được giả lập trong nhiều bài kiểm thử.

Không đồng nhất test phần mềm đạt với việc mọi câu Vietsub đúng 100%. Chưa thử mô hình dịch/ASR/TTS đầy đủ trên Windows của bạn, chưa kiểm chứng trực tiếp giao diện Android và chưa đo tốc độ phim 23 phút. Bộ kiểm tra `KIEM_TRA_739.bat` chạy trên máy bạn chỉ xác nhận các phép thử nó liệt kê, không nhận vơ kết quả ngoài phạm vi đó.

Giao diện dùng tài nguyên cục bộ, không cần npm, CDN hoặc font mạng. API ngoài vẫn có thể được dùng ở bước viết/biên tập kịch bản nếu bạn chọn nhà cung cấp đó; các công đoạn phụ đề, dịch mới, giọng offline và render không dùng Gemini.
