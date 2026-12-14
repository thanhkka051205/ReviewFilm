"""Edge reads a group once. Never distribute time by word count across different shots."""

from __future__ import annotations
import asyncio
from html import unescape, escape
import re
import unicodedata
import tempfile
from pathlib import Path
import numpy as np
from config import check_cancelled
import studio_quota as quota


class AmbiguousBoundary(ValueError):
    pass


def norm(text):
    return "".join(c for c in unicodedata.normalize("NFC", unescape(text)).casefold() if c.isalnum())


def batches(items):
    block = []
    size = 0
    words = 0
    for item in items:
        n = len(escape(item[1]).encode("utf8")) + 3
        if block and (size + n > 750 or words + len(item[1].split()) > 52 or len(block) >= 4):
            yield block
            block = []
            size = 0
            words = 0
        block.append(item)
        words += len(item[1].split())
        size += n
    if block:
        yield block


def partition(lines, events, audio):
    """Offsets are in 100 ns. Reject a missing/extra word, inverted timestamp or truncated audio."""
    sr = 24000
    if not events or not len(audio) or not np.isfinite(audio).all():
        raise AmbiguousBoundary("Thiếu dấu thời gian hoặc âm thanh Edge.")
    words = []
    for event in events:
        token = norm(event.get("text", ""))
        if not token:
            continue
        start = round(event["offset"] * sr / 1e7)
        end = round((event["offset"] + event["duration"]) * sr / 1e7)
        if start < 0 or end <= start or end > len(audio) + sr * 0.06 or (words and start < words[-1][1] - 240):
            raise AmbiguousBoundary("Mốc từ không hợp lệ.")
        words.append((start, min(end, len(audio)), token))
    groups = []
    n = 0
    for line in lines:
        expected = norm(line)
        total = ""
        begin = n
        while n < len(words) and len(total) < len(expected):
            total += words[n][2]
            n += 1
        if not expected or total != expected:
            raise AmbiguousBoundary("Không khớp từ trong câu.")
        groups.append(words[begin:n])
    if n != len(words):
        raise AmbiguousBoundary("Dư từ trong bản đọc.")
    output = []
    for i, (line, group) in enumerate(zip(lines, groups)):
        first, last = group[0][0], group[-1][1]
        prev = groups[i - 1][-1][1] if i else 0
        after = groups[i + 1][0][0] if i + 1 < len(lines) else len(audio)
        if first < prev or after < last:
            raise AmbiguousBoundary("Mốc câu chồng nhau.")
        left = max(first - 1440, (prev + first) // 2) if i else max(0, first - 1440)
        right = min(last + 2400, (last + after) // 2) if i + 1 < len(lines) else min(len(audio), last + 2400)
        data = audio[left:right]
        if len(data) < 1200 or not np.any(np.abs(data) >= 1 / 32768):
            raise AmbiguousBoundary("Đoạn âm thanh trống.")
        # Preserve original punctuation and spelling. Split a long line only at a real word boundary.
        tokens = line.split()
        ends = {}
        count = 0
        for k, word in enumerate(group):
            count += len(word[2])
            ends[count] = k
        cues = []
        pos = offset = wi = 0
        for k, tok in enumerate(tokens, 1):
            offset += len(norm(tok))
            if (
                k - pos >= 9
                and len(tokens) - k >= 3
                and offset in ends
                and ends[offset] + 1 < len(group)
                and norm(tok)
            ):
                last_word = ends[offset]
                cues.append(
                    dict(
                        text=" ".join(tokens[pos:k]),
                        start_offset=(group[wi][0] - left) / sr,
                        end_offset=(group[last_word][1] - left) / sr,
                    )
                )
                pos = k
                wi = last_word + 1
        cues.append(
            dict(
                text=" ".join(tokens[pos:]), start_offset=(group[wi][0] - left) / sr, end_offset=(last - left) / sr
            )
        )
        output.append((data, cues))
    return output


async def stream(lines, voice, speed, mp3, cancel):
    import edge_tts

    async def read():
        events = []
        text = "\n".join(s if re.search(r"[.!?…]$", s) else s + "." for s in lines)
        client = edge_tts.Communicate(
            text,
            voice,
            rate=f"{round((speed - 1) * 100):+d}%",
            boundary="WordBoundary",
            connect_timeout=5,
            receive_timeout=12,
        )
        with mp3.open("wb") as f:
            async for event in client.stream():
                check_cancelled(cancel)
                if event["type"] == "audio":
                    f.write(event["data"])
                elif event["type"] == "WordBoundary":
                    events.append(event)
        if not mp3.stat().st_size:
            raise RuntimeError("Edge không trả âm thanh.")
        return events

    task = asyncio.create_task(read())
    try:
        for _ in range(160):
            done, _ = await asyncio.wait({task}, timeout=0.25)
            check_cancelled(cancel)
            if done:
                return task.result()
        raise TimeoutError("Đã chờ Edge 40 giây.")
    finally:
        if not task.done():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)


def synthesize(lines, cfg, folder, cancel, decode):
    with tempfile.TemporaryDirectory(dir=folder) as d:
        mp3 = Path(d) / "group.mp3"

        def request():
            for attempt in range(2):
                try:
                    return asyncio.run(stream(lines, cfg.edge_voice, cfg.speed, mp3, cancel))
                except (asyncio.CancelledError, Exception) as exc:
                    check_cancelled(cancel)
                    if quota.inspect_limit(exc):
                        raise
                    if attempt or isinstance(exc, (TimeoutError, ValueError, ImportError)):
                        raise RuntimeError(
                            "Edge bị ngắt hoặc phản hồi chậm. Thử lại hoặc dùng Piper trên PC."
                        ) from None

        events = quota.voice_call(cfg, request, cancel)
        samples, _ = decode(mp3, Path(d) / "group.wav", cancel)
        return partition(lines, events, samples)
