"""Safe diagnostic text. Never log access tokens or raw API URLs."""

import re
from urllib.error import HTTPError

import httpx


def describe(exc):
    code = (
        exc.code
        if isinstance(exc, HTTPError)
        else (exc.response.status_code if isinstance(exc, httpx.HTTPStatusError) else None)
    )
    if code:
        reason = {
            400: "nguồn từ chối yêu cầu",
            401: "xác thực thất bại",
            403: "nguồn từ chối truy cập",
            404: "không tìm thấy dữ liệu",
            429: "hết hạn mức hoặc quá nhiều yêu cầu",
        }.get(code, "nguồn tạm thời không phản hồi đúng")
        return f"HTTP {code} · {reason}"
    if isinstance(exc, (TimeoutError, httpx.TimeoutException)):
        return "Hết thời gian chờ"
    if isinstance(exc, (OSError, httpx.TransportError)):
        return "Không kết nối được tới nguồn"
    if isinstance(exc, FeedError):
        return str(exc)
    return "Phản hồi sai định dạng hoặc thiếu trường"


class FeedError(ValueError):
    pass


def provider_error(detail):
    # Extract a category, never reflect arbitrary provider text.
    s = str(detail).casefold()
    if any(word in s for word in ("season", "plan", "subscription", "access to this")):
        years = list(dict.fromkeys(re.findall(r"\b20\d{2}\b", s)))
        return "Gói API không cho phép mùa hoặc dữ liệu này." + (
            " Nguồn nhắc đến các năm " + ", ".join(years[:4]) + "." if years else ""
        )
    if any(word in s for word in ("limit", "quota", "rate", "maximum", "requests")):
        return "Đã chạm hạn mức. Tạm dừng gọi API."
    if any(word in s for word in ("key", "token", "auth", "credential", "account")):
        return "Khóa chưa được chấp nhận. Kiểm tra đúng dịch vụ và trạng thái kích hoạt."
    return "Nguồn từ chối tham số truy vấn."
