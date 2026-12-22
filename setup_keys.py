"""Local configuration. Keys are never echoed or passed via command line."""

import re
from getpass import getpass
from pathlib import Path
from shutil import copyfile

from dotenv import set_key

SOURCES = [
    ("THE_ODDS_API_KEY", "The Odds API", "https://the-odds-api.com/#get-access"),
    ("API_FOOTBALL_KEY", "API-Football", "https://www.api-football.com/pricing"),
    ("FOOTBALL_DATA_API_KEY", "football-data.org", "https://www.football-data.org/client/register"),
]
ROOT = Path(__file__).resolve().parent


def main():
    file = ROOT / ".env"
    if not file.exists():
        copyfile(ROOT / ".env.example", file)
    print("Mỗi dịch vụ dùng một khóa riêng. Phím Enter kết thúc.")
    for i, (name, service, link) in enumerate(SOURCES, 1):
        print(f"{i}. {service}   {link}")
    while True:
        index = input("Chọn dịch vụ 1, 2 hoặc 3 > ").strip()
        if not index:
            break
        if index not in ("1", "2", "3"):
            continue
        name, service, _ = SOURCES[int(index) - 1]
        token = getpass(f"Dán khóa {service} (ẩn khi nhập). Gõ - để xóa, Enter để bỏ qua > ").strip()
        if not token:
            continue
        if token != "-" and not re.fullmatch(r"[a-zA-Z0-9._-]{8,180}", token):
            print("Chỉ dán giá trị khóa, không kèm tên biến, dấu cách hoặc đường dẫn.")
            continue
        set_key(str(file), name, "" if token == "-" else token, quote_mode="never")
        print(("Đã xóa " if token == "-" else "Đã lưu ") + name)
    print("Khởi động lại bằng START.bat để áp dụng.")


if __name__ == "__main__":
    main()
