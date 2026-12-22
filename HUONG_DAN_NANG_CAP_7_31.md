# Review Studio v7.31 — Batch & Compact Studio

## Cập nhật từ v7.30
Tắt Studio và CMD. Sao lưu thư mục chương trình, giải nén PATCH vào thư mục v7.30 (ghi đè). Không xóa .env, .venv, model, du_an hoặc cache. Mở CHAY_STUDIO.bat và Ctrl+F5. Kiểm tra phiên bản 7.31. FULL dùng cho cài mới.

## Phụ đề hàng loạt
- Thêm phim (tối đa 20 tập), rồi chọn Thêm SRT/TXT có mốc; chọn nhiều file một lượt.
- Hộp ghép phụ đề gợi ý theo tên và số mùa/tập. Kiểm tra các lựa chọn, xác nhận trước khi ghi. File tên mơ hồ cần tự chọn tập. Không dùng phụ đề của tập khác. Kiểm tra mốc ngoài thời lượng ở bước nhập; TXT không có timestamp không được coi là SRT.
- Chọn Tất cả tập hoặc Tập đang mở, bấm Lấy SRT + TXT. Mặc định giữ SRT hợp lệ; chỉ chọn Lấy lại nếu muốn thay. Nguồn không có SRT: thử phụ đề nhúng, nhận dạng thoại/hardsub theo đường xử lý hiện có. Chép tiếng gốc dùng chức năng riêng, không thay input.srt.
- Từng tập có TXT riêng. ZIP hàng loạt nằm tại dự án tập đầu, thư mục phu_de_hang_loat. Báo cáo liệt kê tập lỗi; tập đã thành công giữ nguyên. Tên file TXT không mốc chỉ là lời tham khảo, không thể tự bảo đảm khớp thời gian.

## Song song và tốc độ
Chọn 1–3 tập (mặc định 2). Tập riêng: xử lý tối đa số worker đã chọn. Lấy phụ đề hàng loạt: độc lập dù chế độ dựng là cả mùa. Cả mùa/trọn bộ: gom dữ kiện, shortlist từng tập, dựng từng phần đã chọn có thể song song; chọn tuyến truyện toàn bộ và viết nối tiếp, ghép cuối giữ đúng thứ tự. Review nối tiếp và ghép bộ cũ vẫn tuần tự. Whisper dùng khóa dùng chung; bộ giọng có thể tự tuần tự hóa để tránh thiếu VRAM. Không nhân số tiến trình GPU hay bỏ giới hạn quota. Tăng lên 3 khi máy còn đủ CPU/RAM/VRAM.
Hardsub dùng một lượt FFmpeg thay vì mở lại bộ giải mã từng ảnh; giữ bước lấy mẫu theo cấu hình cũ. Ảnh đã trích và kết quả OCR nhóm thành công được lưu để dùng lại khi đúng nguồn/cấu hình. Mốc hardsub là ước lượng theo lưới lấy mẫu, không phải căn từng từ. Không giảm mật độ lấy mẫu chỉ để nhanh; OCR Gemini vẫn phụ thuộc quota/mạng. Phép đo 30 giây Frieren, 20 ảnh: 2,932s so với 0,490s, cache 0,0003s, chưa tính OCR. Chưa chạy thử toàn bộ 7 tập 25 phút.

## Voicebox Offline
Nút Cài đặt/Cập nhật dùng install_voicebox731.py, không gọi PowerShell chưa ký. Tải MSI x64 từ release Voicebox 0.7.3 chính thức và đối chiếu SHA-256 trong release metadata; nếu thiếu digest, dừng chứ không bỏ kiểm tra. Cài runtime riêng, không sửa ExecutionPolicy. Chạy setup_voicebox_offline.bat để tải model/nhập profile khi cần. Không bao gồm trọng số model, chưa chạy MSI thật trên Windows. Nếu không tải được MSI hoặc bộ cài bị chính sách máy quản lý chặn, báo lỗi và liên hệ quản trị viên; không tắt bảo mật máy.

## Windows EXE
1. Trên Windows có Python, cài Inno Setup 6 nếu cần file cài đặt; cần Internet cho PyInstaller/dependencies lần đầu.
2. Giải nén FULL vào thư mục nguồn sạch. Chạy BUILD_EXE_731.bat. Tạo ReviewStudio.exe bằng PyInstaller (launcher), stage theo danh sách file cho phép, sau đó chạy Inno Setup nếu có ISCC.exe.
3. File cài đặt: packaging/windows/output/ReviewStudio_7_31_Setup.exe. Nếu chưa cài Inno Setup, chỉ tạo launcher và thư mục stage, không có Setup.exe.
4. Cài theo người dùng vào LocalAppData/ReviewStudio. Launcher cần các tệp đi kèm; lần đầu vẫn cần Python, FFmpeg, thư viện và model đã chọn. Không phải bản portable tự chứa toàn bộ AI. Không ký code EXE, chưa build Windows thật ở môi trường kiểm thử này. Sao lưu dự án trước khi chuyển thư mục hoặc gỡ cài đặt.

## Android APK (điều khiển từ xa)
APK là client WebView của Review Studio LAN, không chạy Python/FFmpeg/TTS trên điện thoại. PC phải đang mở tool. Dùng mạng Wi-Fi riêng tin cậy (HTTP không mã hóa), không mở cổng ra Internet.
1. Chạy run_android.bat trên PC, dùng IP/cổng/tài khoản hiển thị. Cho phép kết nối LAN trong firewall nếu cần, không tắt toàn bộ firewall.
2. Cài Android Studio, JDK 17 và Android SDK 35. Mở packaging/android (AGP 8.7.3). Gradle 8.9 tương thích. Chọn Build APK(s), hoặc chạy BUILD_APK_731.bat nếu đã cấu hình Gradle/SDK.
3. APK debug ở packaging/android/app/build/outputs/apk/debug/app-debug.apk (Android 10 trở lên). Để phân phối release, build và ký bằng khóa riêng qua Android Studio. Chưa biên dịch APK thật ở đây; chưa thử trên thiết bị Android.
4. Mở APK, nhập IP LAN riêng và cổng PC, đăng nhập. Tác vụ và tệp đầu ra nằm trên PC; có thể tải về điện thoại. APK không lưu API key, không mở Internet từ WebView của client. Có thể dùng trình duyệt điện thoại với IP/cổng PC thay cho APK.

## Kiểm thử và giới hạn
6 bài kiểm thử mới, 7 test season, 4 test performance, 17 test studio72 đã đạt. Hồi quy chia nhóm do timeout; hai kỳ vọng cũ (PowerShell, upload SRT sai giờ) đã cập nhật đúng hành vi mới, chạy lại thành công. Xem KIEM_THU_7_31.log. Chromium dùng HTML/CSS/JS thật và cầu nối API thật với 3 phim tổng hợp, ghép 3 SRT và ZIP, không lỗi JS. Không kiểm chứng playback qua cầu nối. Chưa có API/TTS/Whisper thật, Windows installer, APK hoặc cả mùa thật; không cam kết thời gian hoàn tất. Giữ tính năng v7.30 và giới hạn Gemini 3.6 của luồng Studio.
