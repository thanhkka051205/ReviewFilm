# Review Studio v7.35 - PC Workspace & OCR Recovery

## Cap nhat
Tat Studio va cac tac vu dang chay. Sao luu thu muc tool. Giai nen PATCH truc tiep vao `D:\auto_movie_review` (tu 7.34), ghi de cac file. Chay `run_ui.bat` va Ctrl+F5. Kiem tra log 7.35. Khong can cai lai VSE neu da cai thanh cong, khong xoa du an, cache, SRT, WAV, `.env`.

## Giao dien va luu thiet lap
- Thanh **Lưu tất cả thay đổi** o cuoi man hinh: luu thiet lap mac dinh tren PC va du an dang mo. Neu dang sua loi, goi luong luu loi hien co truoc. Khong ghi de cac du an khac.
- Bo cuc Tieu chuan / Thiet lap rong / Tap trung trinh xem; che do tap trung chuyen inspector xuong duoi, van truy cap duoc moi tinh nang.
- Rut gon huong dan preset; an thanh quy trinh trung lap; gom model thu cong, khoa du phong, han muc va chi phi vao muc nang cao. Khoa du phong khong hien trong Free mode vi khong duoc dung.
- Auto model la mac dinh cho Gemini/OpenAI/OpenRouter; giu thu cong neu nguoi dung chu dong chon. Gioi han Gemini review <= 3.6, giu model dang chay tot.
- Free Tier: tich xac nhan lan dau cho bo khoa da kiem tra, bam Luu. Sau do cung bo khoa duoc tu khoi phuc xac nhan, ke ca doi thu tu khoa. Doi khoa hoac tap khoa se bo tich; co the bo tich va Luu de huy xac nhan. Neu billing thay doi tren cung du an Google, phai bo xac nhan va kiem tra lai. Studio khong the tu xac minh billing tu API.
- Khoa API nhap trong giao dien van chi giu trong phien. Khong ghi khoa tho vao file tuy chon hay du an. Dung `.env` de khoa tu duoc nap khi mo lai. Giong mau/tep nhac van theo co che luu rieng hien co.
- File mac dinh: `du_an/studio_preferences735.json` (tuy chon va bam SHA-256 bo khoa Free Tier, khong chua khoa tho). Neu doi thu muc REVIEW_PROJECTS, file nam o thu muc moi.

## Sua VSE
- VideoSubFinder khong tra SRT hop le hoac exit code != 0: thu decoder con lai (OpenCV/FFmpeg) theo enum chinh thuc cua VSE 2.2.0 da pin. Khong dung lai SRT do lan quet loi tao ra.
- Neu ca hai decoder VSF loi, dung PaddleOCR cuc bo doc anh tai cac khoang lay mau (Nhanh: 1 anh/s; Can bang: 2 anh/s; Ky hon: 3 anh/s). Khong goi Gemini. Chi gop cac khoang lien tiep co van ban giong het; khong noi qua khoang trong, khong tu sua chu.
- Che do du phong lay mau co moc GAN DUNG, co the bo sot cau ngan; khong tu nhan la phu de chinh xac tung chu. Cache doc anh rieng, bao cao timing_mode=sampled_approximate va detector_errors. Neu doc anh loi, dung va giu cache, khong xuat SRT day du gia.
- Bao cao `subtitle_report732.json` va `du_an/<id>/_subtitle732/vse.log`, `vse_vsf734.log`, `vse_vsf734_retry.log`, `vse_quality734.json` (neu thu muc work theo mac dinh). Log decoder duoc giu rieng; khong chi hien traceback Python.
- Tap 10: chon Chi chu man hinh / VSE Offline / Tieng Viet / Nhanh / 1 tap. Loi AAC `Number of bands (22) exceeds limit (13)` van la loi du lieu am thanh, khong sua duoc bang OCR. Neu hinh cung khong giai ma duoc, nhap lai file nguon hop le. Tien ich khoi phuc AAC cu la lua chon rieng; phai nghe lai ban cuu duoc truoc khi dung.

## Kiem thu & gioi han
7 test moi + 50 test hoi quy (VSE734 9, Subtitle732 12, Media733 10, ModelAccess725 13, Batch731 6): 57/57 dat. Test du phong OCR tren video FFmpeg that, OCR Paddle gia lap; test Tesseract that thuoc nhom cu. Chromium su dung HTML/CSS/JS that va cau noi TestClient toi FastAPI, vi trinh duyet moi truong chan dieu huong localhost. Da kiem tra luu/mo lai, doi khoa, bo cuc, khong loi JS. Chua chay PaddleOCR/VideoSubFinder that tren Windows, chua co tap 10 that, chua do toc do va do chinh xac tap 10. Chua chay toan bo hoi quy. EXE/APK van la bo build, chua bien dich. APK van la dieu khien PC qua mang noi bo.
