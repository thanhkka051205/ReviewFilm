# Auto Review Studio 7.26 — Giữ model đang chạy tốt + Voicebox Offline

## Cập nhật từ 7.25
Tat Studio, sao luu thu muc D:\auto_movie_review. Giai nen PATCH truc tiep vao thu muc dang co CHAY_STUDIO.bat (khong them tang thu muc), ghi de cac tep chuong trinh. Giu .env, .venv, .venv_omnivoice, du_an, phim goc, cache va WAV. Chay CHAY_STUDIO.bat, nhan Ctrl+F5. Mo dung du an va bam Tiep tuc neu co luot tam dung. Khong can cai lai thu vien Studio chi de dung tinh nang Auto moi.

## Auto — mới nhất trước, giữ model chạy tốt
- Lan goi dau: thu model moi nhat trong danh sach API va nhom chi phi da chon.
- Khi phan hoi thanh cong: uu tien lai cung model va cung khoa trong cac luot tiep theo cua cung tac vu/tap. Thu khoa khac cua cung model neu khoa vua dung gap gioi han; sau do chuyen ung vien hop le khac. Khi model moi hon het cooldown, khong chen ngang model dang chay tot. Khi model hien tai khong con kha dung, thu cac ung vien con lai theo thu tu.
- Doc hinh va viet chu duoc theo doi rieng; neu chua co model viet chu thanh cong, co the dung model doc hinh vua thanh cong neu no thuoc danh sach hop le cho tac vu chu. Khong ep model chi ho tro chu doc anh.
- Trang thai uu tien nam trong luot xu ly hien tai; luot moi (ke ca resume sau khi dung) bat dau xet lai danh sach. Chi giu model da tra ket qua khong rong; cac kiem tra noi dung/canh van chay nhu truoc.
- Thu cong giu model ban chon. Khong vuot nhom Mien phi/Tra phi/Tat ca, khong bo qua quota, quyen truy cap, trang thai loi hay kiem tra billing. Free Tier Gemini van can xac nhan dung du an chua bat thanh toan. Toc do thuc te phu thuoc dich vu, gioi han API, thoi gian model tra loi va so canh.

## CIT Voice Studio API đã bỏ
Khong con tuy chon cit_tts, API CIT, nut nap giong CIT hay muc cai dat CIT Desktop API 8001. VieNeu-TTS Turbo/Nano va VieNeu clone chay cuc bo van duoc giu; ten CIT trong goi ZIP va mot so ten bien lich su khong phai ket noi API. Khong go cai dat CIT Desktop tren may ban, khong xoa WAV. Du an cu dung CIT can chon lai giong truoc khi TTS moi; xuat theo ban thu de giu WAV da co neu timeline hop le. VibeVoice va cac dich vu khac giu nguyen.

## Voicebox Studio Offline — thiết lập một lần (Windows x64)
1. Sau khi cap nhat Studio, dong Studio va chay setup_voicebox_offline.bat. Can Internet, dung luong dia va PowerShell cho lan cai/chuan bi model. Script tai MSI x64 chinh thuc Voicebox v0.7.3 tu GitHub, doi chieu SHA256 do GitHub release cung cap, giai nen bang msiexec /a vao voicebox_local/runtime. Khong cai Torch/Transformers vao .venv cua Studio. Khong can mo Voicebox Desktop.
2. Chon so model can tai trong danh sach hien ra. Chon engine ho tro ngon ngu loi doc; doc ky giay phep model. Co the chay lai de tai model khac. Nhap duong dan profile ZIP Voicebox da xuat neu co (chi profile/giong duoc phep su dung). Neu khong co profile, chi co the chon giong preset cua engine ho tro ngon ngu tuong ung. Ban nay chua co giao dien tao profile clone Voicebox moi tu WAV. Tieng Viet phu thuoc model/profile; khong mac dinh moi engine Voicebox doc duoc tieng Viet. VieNeu/Piper van san sang neu can doi thu cong.
3. Mo CHAY_STUDIO.bat, vao Giong doc > Voicebox Offline > Khoi dong & nap giong Voicebox. Chon dung giong; bam Tao mau moi va nghe thu truoc khi chay ca phim.
4. Khi da tai du model, thu ngat Internet va tao mau moi. Studio tu khoi dong voicebox-server.exe o 127.0.0.1:17494, dung thu muc data/models rieng, HF_HUB_OFFLINE=1 va TRANSFORMERS_OFFLINE=1. Khong nhap API key, khong dung dich vu tu xa hoac phai mo Voicebox Desktop. Khong tu tai model trong luc doc. Neu thieu cache, giong sai ngon ngu, cong bi ban hoac backend loi thi bao loi thay vi tu doi sang giong online. Bo may ben ngoai van can kiem chung offline tren Windows; cac co offline khong phai firewall.
5. Neu cai dat loi: xem voicebox_local/install.log, voicebox_local/backend.log. Script dung lai neu thieu checksum hoac khong tim thay duy nhat binary. Kiem tra trang phat hanh chinh thuc, dung xoa du lieu voicebox_local/data hoac models. Neu policy PowerShell chan script, kiem tra va cho phep chay tep da xac minh theo chinh sach may ban. CPU co the cham; ban tich hop nay mac dinh runtime CPU. Khong can go/cai lai VibeVoice.

Nguon Voicebox (doi chieu giao thuc, khong dong goi binary/model):
- https://github.com/jamiepine/voicebox/releases/tag/v0.7.3
- https://github.com/jamiepine/voicebox/blob/main/docs/content/docs/overview/mcp-server.mdx
- https://github.com/jamiepine/voicebox/blob/main/docs/content/docs/developer/model-management.mdx
- https://github.com/jamiepine/voicebox/blob/main/backend/README.md
- https://github.com/jamiepine/voicebox/blob/main/docs/content/docs/developer/voice-profiles.mdx
Luu y model OmniVoice trong Voicebox co giay phep phi thuong mai theo ghi chu phat hanh; kiem tra model truoc khi kiem tien tu review. Chi su dung giong co quyen.

## Kiểm thử
210 muc, 206 dat, 4 skip, 0 failure/error (49.038 giay). 7 test moi dat. Ba test SDK Gemini thieu o moi truong Linux va mot module clone CPU 6.1 cu skip. Kiem tra API init/system deps/profiles (backend gia lap) va duong CIT cu 404; compile Python, node --check JS dat. Test Voicebox chuan hoa WAV 24 kHz bang FFmpeg voi du lieu am thanh gia lap, chua tai MSI/weights hoac chay inference Voicebox tren Windows. Hai test hoi quy doi ky vong model tu quay lai model moi sau cooldown thanh giu model tot theo yeu cau moi; test log xac nhan chi ghi danh sach khi thu tu thay doi, khong lap tung luot. Giu toan bo preset va QA v7.24/bo loc v7.25. Khong khang dinh API thuc te se het 429/503.
