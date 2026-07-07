#!/usr/bin/env python3
"""zalo_oa.py — helper gửi tin nhắn Official Account (OA) từ chatbot/script.

KHÔNG phụ thuộc thư viện ngoài (chỉ stdlib) → copy thẳng vào project là chạy.

Điểm cốt lõi — vì sao cần file helper thay vì gọi API thẳng:
    Zalo XOAY `refresh_token` MỖI lần refresh access_token (token cũ vô hiệu ngay
    lập tức). Nếu bạn không lưu lại refresh_token mới, sau ~25h (access_token hết
    hạn) app sẽ CRASH và không gửi được tin nữa. Helper này:
      1) cache access_token + hạn dùng vào chính file config,
      2) chỉ refresh khi hết hạn,
      3) khi refresh xong, GHI ĐÈ refresh_token đã xoay trở lại file config.
    Nhờ vậy chatbot chạy 24/7 không bao giờ chết vì token.

Config = 1 file KEY=VALUE (xem `.zalo-config.example`). Helper tự đọc/ghi file này.

CLI:
    # Đổi `code` (lấy từ Console Zalo) lấy refresh_token lần đầu — chạy 1 lần:
    python3 zalo_oa.py <config> exchange-code <CODE>

    # Gửi tin cho 1 user_id:
    python3 zalo_oa.py <config> send <USER_ID> "Nội dung tin nhắn"

    # Gửi cho ZALO_HANDOFF_USER_ID trong config:
    python3 zalo_oa.py <config> send - "Có khách cần hỗ trợ"

    # Liệt kê hội thoại gần đây (để lấy user_id của người vừa nhắn OA):
    python3 zalo_oa.py <config> recent
"""
from __future__ import annotations

import json
import sys
import time
import urllib.parse
import urllib.request
from typing import Callable, Optional

# Endpoint chính thức của Zalo (v4 OAuth OA, v3 Message, v2 listrecentchat).
OAUTH_ENDPOINT = "https://oauth.zaloapp.com/v4/oa/access_token"
SEND_ENDPOINT = "https://openapi.zalo.me/v3.0/oa/message/cs"
RECENT_ENDPOINT = "https://openapi.zalo.me/v2.0/oa/listrecentchat"

# Refresh sớm 5 phút trước khi access_token thực sự hết hạn (tránh đua sát mép).
EXPIRY_MARGIN_SEC = 300

# Transport = (method, url, headers, body_bytes) -> (status, response_text).
# Tách ra để test bơm transport giả, không cần mạng.
Transport = Callable[[str, str, dict, Optional[bytes]], "tuple[int, str]"]


def _urllib_transport(method: str, url: str, headers: dict, body: Optional[bytes]):
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.status, resp.read().decode("utf-8")
    except urllib.error.HTTPError as e:  # Zalo hầu như luôn trả 200, nhưng phòng hờ.
        return e.code, e.read().decode("utf-8", "replace")


# --------------------------------------------------------------------------- #
# Đọc/ghi file config giữ nguyên comment và các dòng khác.                     #
# --------------------------------------------------------------------------- #
def read_config(path: str) -> dict:
    cfg = {}
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            cfg[key.strip()] = value.strip()
    return cfg


def write_config_keys(path: str, updates: dict) -> None:
    """Cập nhật (hoặc thêm) các KEY trong file, GIỮ NGUYÊN comment + dòng khác.

    Đây là chỗ persist refresh_token đã xoay — làm sai là mất token, lockout.
    """
    with open(path, "r", encoding="utf-8") as f:
        lines = f.readlines()

    remaining = dict(updates)
    out = []
    for line in lines:
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and "=" in stripped:
            key = stripped.split("=", 1)[0].strip()
            if key in remaining:
                out.append(f"{key}={remaining.pop(key)}\n")
                continue
        out.append(line)

    for key, value in remaining.items():  # key chưa có trong file → thêm cuối.
        if out and not out[-1].endswith("\n"):
            out[-1] += "\n"
        out.append(f"{key}={value}\n")

    with open(path, "w", encoding="utf-8") as f:
        f.writelines(out)


class ZaloOA:
    """Client OA tối giản: tự quản access_token, gửi tin, đọc hội thoại."""

    def __init__(self, config_path: str, transport: Transport = _urllib_transport,
                 now: Callable[[], float] = time.time):
        self.config_path = config_path
        self.transport = transport
        self.now = now
        self.cfg = read_config(config_path)
        for required in ("ZALO_APP_ID", "ZALO_APP_SECRET"):
            if not self.cfg.get(required):
                raise ValueError(f"Thiếu {required} trong {config_path}")

    # ---- Token ---------------------------------------------------------- #
    def _refresh_access_token(self) -> str:
        refresh_token = self.cfg.get("ZALO_REFRESH_TOKEN")
        if not refresh_token:
            raise RuntimeError(
                "Chưa có ZALO_REFRESH_TOKEN. Chạy `exchange-code <CODE>` trước "
                "(lấy CODE từ Console Zalo → xem SKILL.md)."
            )
        body = urllib.parse.urlencode({
            "refresh_token": refresh_token,
            "app_id": self.cfg["ZALO_APP_ID"],
            "grant_type": "refresh_token",
        }).encode()
        data = self._oauth_call(body)
        self._persist_tokens(data)
        return data["access_token"]

    def exchange_code(self, code: str) -> dict:
        """Đổi `code` (OAuth authorize) → access_token + refresh_token, lưu vào config."""
        body = urllib.parse.urlencode({
            "code": code,
            "app_id": self.cfg["ZALO_APP_ID"],
            "grant_type": "authorization_code",
        }).encode()
        data = self._oauth_call(body)
        self._persist_tokens(data)
        return data

    def _oauth_call(self, body: bytes) -> dict:
        headers = {
            "Content-Type": "application/x-www-form-urlencoded",
            "secret_key": self.cfg["ZALO_APP_SECRET"],
        }
        status, text = self.transport("POST", OAUTH_ENDPOINT, headers, body)
        data = json.loads(text) if text else {}
        # Zalo trả HTTP 200 kể cả khi lỗi → chỉ hợp lệ khi có ĐỦ 2 token.
        if not data.get("access_token") or not data.get("refresh_token"):
            raise RuntimeError(f"Zalo OAuth thất bại (HTTP {status}): {text[:300]}")
        return data

    def _persist_tokens(self, data: dict) -> None:
        expires_at = int(self.now()) + int(data.get("expires_in", 90000))
        updates = {
            "ZALO_REFRESH_TOKEN": data["refresh_token"],   # GHI ĐÈ token đã xoay.
            "ZALO_ACCESS_TOKEN": data["access_token"],
            "ZALO_ACCESS_TOKEN_EXPIRES_AT": str(expires_at),
        }
        self.cfg.update(updates)
        write_config_keys(self.config_path, updates)

    def get_access_token(self) -> str:
        cached = self.cfg.get("ZALO_ACCESS_TOKEN")
        expires_at = int(self.cfg.get("ZALO_ACCESS_TOKEN_EXPIRES_AT", "0") or "0")
        if cached and self.now() < expires_at - EXPIRY_MARGIN_SEC:
            return cached
        return self._refresh_access_token()

    # ---- Nghiệp vụ ------------------------------------------------------ #
    def send(self, user_id: str, text: str) -> dict:
        headers = {"Content-Type": "application/json",
                   "access_token": self.get_access_token()}
        body = json.dumps({
            "recipient": {"user_id": user_id},
            "message": {"text": text},
        }).encode()
        status, resp = self.transport("POST", SEND_ENDPOINT, headers, body)
        data = json.loads(resp) if resp else {}
        if data.get("error", 0) != 0:
            raise RuntimeError(f"Gửi tin thất bại (HTTP {status}): {resp[:300]}")
        return data

    def recent_chats(self, count: int = 10, offset: int = 0) -> dict:
        query = urllib.parse.urlencode({
            "data": json.dumps({"offset": offset, "count": min(count, 10)})
        })
        headers = {"access_token": self.get_access_token()}
        status, resp = self.transport("GET", f"{RECENT_ENDPOINT}?{query}", headers, None)
        data = json.loads(resp) if resp else {}
        if data.get("error", 0) != 0:
            raise RuntimeError(f"Đọc hội thoại thất bại (HTTP {status}): {resp[:300]}")
        return data


def _main(argv) -> int:
    if len(argv) < 3:
        print(__doc__)
        return 2
    config_path, command = argv[1], argv[2]
    oa = ZaloOA(config_path)

    if command == "exchange-code":
        data = oa.exchange_code(argv[3])
        print(f"OK — đã lưu refresh_token vào {config_path} "
              f"(access_token hết hạn sau {data.get('expires_in')}s).")
    elif command == "send":
        user_id = argv[3]
        if user_id == "-":
            user_id = oa.cfg.get("ZALO_HANDOFF_USER_ID", "")
            if not user_id:
                print("Thiếu ZALO_HANDOFF_USER_ID trong config.")
                return 2
        oa.send(user_id, argv[4])
        print(f"OK — đã gửi tin cho {user_id}.")
    elif command == "recent":
        print(json.dumps(oa.recent_chats(), ensure_ascii=False, indent=2))
    else:
        print(f"Lệnh không hợp lệ: {command}")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(_main(sys.argv))
