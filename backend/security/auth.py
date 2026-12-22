"""
PitchMind AI Pro V5.0 — Security & LAN PIN Guard
"""

from __future__ import annotations

from fastapi import Header, HTTPException, Request

from backend.config import CONFIG


def verify_lan_access(request: Request, x_pitchmind_pin: str = Header(default="")) -> None:
    """Enforce PIN when LAN mode is enabled and client is not localhost."""
    client_host = request.client.host if request.client else "127.0.0.1"
    is_local = client_host in ("127.0.0.1", "::1", "localhost")
    if is_local:
        return
    if not CONFIG.lan_mode:
        raise HTTPException(
            status_code=403, detail="Chế độ LAN đang tắt. Chỉ cho phép truy cập từ localhost."
        )
    if CONFIG.lan_pin and x_pitchmind_pin != CONFIG.lan_pin:
        raise HTTPException(status_code=401, detail="Sai mã PIN truy cập LAN.")
