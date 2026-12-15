"""Optional, bounded public article retrieval and deterministic clip evidence checks."""

from __future__ import annotations
import gzip
import http.client
import zlib
from html.parser import HTMLParser
from ipaddress import ip_address, ip_network
import re
import socket
import ssl
import time
import unicodedata
from urllib.parse import urlsplit, urljoin, quote


class Article(HTMLParser):
    ignored = {
        "script",
        "style",
        "nav",
        "noscript",
        "form",
        "footer",
        "svg",
        "iframe",
        "aside",
        "template",
        "header",
    }

    def __init__(self):
        super().__init__()
        self.skip = 0
        self.body = []

    def handle_starttag(self, tag, attrs):
        if tag in self.ignored:
            self.skip += 1

    def handle_endtag(self, tag):
        if tag in self.ignored and self.skip:
            self.skip -= 1

    def handle_data(self, text):
        if not self.skip:
            self.body.append(text)


def address(url):
    u = urlsplit(url.strip())
    if (
        u.scheme != "https"
        or u.username is not None
        or u.password is not None
        or not u.hostname
        or u.port not in (None, 443)
        or "%" in u.hostname
        or "\\" in url
        or any(ord(c) < 32 for c in url)
    ):
        raise ValueError("Chỉ hỗ trợ liên kết HTTPS công khai, không chứa tài khoản hoặc cổng riêng.")
    host = u.hostname.encode("idna").decode("ascii")
    if not re.fullmatch(r"[a-z0-9.-]+", host, re.I) or "." not in host:
        raise ValueError("Tên miền không hợp lệ.")
    records = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    if not records:
        raise ValueError("Tên miền không có địa chỉ.")
    for info in records:
        ip = ip_address(info[4][0])
        if (
            not ip.is_global
            or ip.is_multicast
            or ip.is_reserved
            or ip.is_loopback
            or ip.is_link_local
            or (
                ip.version == 6
                and (ip.ipv4_mapped or ip.sixtofour or ip.teredo or ip in ip_network("64:ff9b::/96"))
            )
        ):
            raise ValueError("Không nhận liên kết đến mạng riêng.")
    target = quote(u.path or "/", safe="/%:@-._~!$&'()*+,;=")
    if u.query:
        target += "?" + quote(u.query, safe="/?%:@-._~!$&'()*+,;=")
    return host, records[0][4][0], target


def article(url):
    """Pin each TLS connection to a validated IP. Never forward account cookies or credentials."""
    deadline = time.monotonic() + 12
    for _ in range(4):
        host, ip, target = address(url)
        left = deadline - time.monotonic()
        if left <= 0:
            raise TimeoutError
        timeout = min(6, left)
        conn = http.client.HTTPSConnection(host, timeout=timeout)
        try:
            sock = socket.create_connection((ip, 443), timeout=timeout)
            try:
                conn.sock = ssl.create_default_context().wrap_socket(sock, server_hostname=host)
            except BaseException:
                sock.close()
                raise
            conn.request(
                "GET",
                target,
                headers={
                    "Accept": "text/html, text/plain, application/xhtml+xml",
                    "Accept-Encoding": "gzip, deflate, identity",
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
                },
            )
            res = conn.getresponse()
            if res.status in (301, 302, 303, 307, 308):
                url = urljoin(url, res.getheader("Location") or "")
                continue
            mime = res.headers.get_content_type()
            enc = (res.getheader("Content-Encoding") or "identity").strip().lower()
            if (
                res.status != 200
                or mime not in ("text/html", "text/plain", "application/xhtml+xml")
                or enc not in ("identity", "gzip", "deflate")
            ):
                break
            buf = bytearray()
            while len(buf) < 1_048_576:
                if time.monotonic() > deadline:
                    raise TimeoutError
                block = res.read1(16384)
                if not block:
                    break
                buf.extend(block)
            raw_bytes = bytes(buf)
            if enc == "gzip":
                raw_bytes = gzip.decompress(raw_bytes)
            elif enc == "deflate":
                raw_bytes = zlib.decompress(raw_bytes)
            data = raw_bytes.decode(res.headers.get_content_charset() or "utf-8", errors="replace")
            if mime == "text/html":
                parser = Article()
                parser.feed(data)
                data = " ".join(parser.body)
            data = " ".join(data.split())
            if len(data) > 130:
                return data[:5500]
            break
        finally:
            conn.close()
    raise ValueError("Không lấy được nội dung bài viết.")


def fold(text):
    return " ".join(re.findall(r"[^\W_]+", unicodedata.normalize("NFC", text).casefold()))


_timed_line = re.compile(r"\[(\d+(?:\.\d+)?)\s*[–-]\s*(\d+(?:\.\d+)?)s\]\s*(.*?)(?=\s*\|\s*\[|$)", re.S)
_frame = re.compile(r"(?<![\d.])(\d+(?:\.\d+)?)\s*s\b", re.I)
_cjk = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]")


def contains_quote(text, source):
    if not text or len(text) > 360:
        return False
    source = fold(source)
    if _cjk.search(text):
        return len(text) >= 2 and text in source
    if not any(len(w) >= 2 and w.isalpha() for w in text.split()):
        return False
    return (" " + text + " ") in (" " + source + " ") and (len(text.split()) >= 2 or text == source)


def evidence_anchor(item, quote_text, lo, end):
    """Use an actual overlapping subtitle or the supplied visual timestamp, never a guessed clock."""
    text = fold(quote_text or "")
    found = []
    for a, b, line in _timed_line.findall(item.get("dialogue_context") or ""):
        a, b = max(float(a), lo), min(float(b), end)
        if b > a and contains_quote(text, line):
            found.append((a + b) / 2)
    if not found:
        parts = _frame.split(item.get("visual_description") or "")
        for t, description in zip(parts[1::2], parts[2::2]):
            if lo <= float(t) < end and contains_quote(text, description):
                found.append(float(t))
    if len(found) == 1:
        return found[0]
    return None


def references(clip):
    """One-based IDs for a local cue. Never let an ID point into a different shot."""
    dialogue = clip.get("dialogue_context") or ""
    lines = [line.strip() for _, _, line in _timed_line.findall(dialogue)] or [dialogue]
    visual = [s.strip() for s in _frame.split(clip.get("visual_description") or "")[::2] if s.strip()]
    return {
        f"{prefix}{i}": v
        for prefix, items in (("D", lines), ("V", visual))
        for i, v in enumerate(items, 1)
        if v and not v.startswith("[NO_VISUAL]")
    }


class NarrationLengthError(ValueError):
    """Only raised after the scene ID and local evidence have been validated."""
    def __init__(self, scene_id, limit, actual):
        self.scene_id, self.limit, self.actual = scene_id, limit, actual
        super().__init__(f"Cảnh {scene_id} cần một câu gọn, tối đa {limit} tiếng.")


def validate_rows(rows, group):
    """A citation has to exist in this shot's timed lines or its visual record, never in the synopsis."""
    available = {s["clip_index"]: s for s in group}
    for row in rows:
        ids = row["clip_indices"]
        if len(ids) != 1:
            raise ValueError("Mỗi câu cần gắn đúng một mã cảnh.")
        clip = available[int(ids[0])]
        quote_text = row.get("evidence")
        if not quote_text and isinstance(row.get("evidence_id"), str):
            source = references(clip).get(row["evidence_id"].strip().upper(), "")
            if source:
                quote_text = row["evidence"] = " ".join(source.split()[:12])[:330]
        text = str(row["narration_text"]).strip()
        cid = clip["clip_index"]
        if not isinstance(quote_text, str) or not quote_text.strip():
            raise ValueError(f"Cảnh {cid} thiếu evidence nguyên văn.")
        visual = clip.get("visual_description") or ""
        dialogue = clip.get("dialogue_context") or ""
        if "[CONFLICT]" in visual.upper():
            raise ValueError(f"Cảnh {cid} có xung đột giữa phụ đề và khung hình. Kiểm tra SRT.")
        evidence = fold(quote_text)
        lines = [line for _, _, line in _timed_line.findall(dialogue)]
        if not lines and dialogue:
            lines = [dialogue]
        if (
            not any(contains_quote(evidence, s) for s in [*lines, *_frame.split(visual)[::2]])
            or len(quote_text) > 360
        ):
            raise ValueError(f"Cảnh {cid} cần trích nguyên văn dữ kiện ở chính cảnh này.")
        max_words = clip.get("max_words", 27)
        if len(text.split()) > max_words or (not clip.get("event729") and re.search(r"[!?…]\s+|\.\s+(?=[A-ZÀ-Ỹ])", text)):
            raise NarrationLengthError(cid, max_words, len(text.split()))
        if not re.search(r"[^\W\d_]", text):
            raise ValueError(f"Cảnh {cid} thiếu lời kể.")
        row["clip_indices"] = [cid]
        row.pop("parts", None)
        if clip.get("event729"):
            from story_engine729 import validate_support
            validate_support(row, clip)
