#!/usr/bin/env python3
"""Test cho zalo_oa.py — chỉ stdlib, KHÔNG gọi mạng (bơm transport giả).

Chạy: python3 test_zalo_oa.py
"""
import json
import os
import tempfile
import unittest

import zalo_oa


BASE_CONFIG = """\
# Config demo — comment này PHẢI được giữ nguyên sau khi ghi.
ZALO_APP_ID=123456789
ZALO_APP_SECRET=secret_abc
ZALO_OA_ID=999
ZALO_REFRESH_TOKEN=refresh_OLD
ZALO_HANDOFF_USER_ID=user_tran
"""


class FakeTransport:
    """Transport giả: trả sẵn response, ghi lại request để assert."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def __call__(self, method, url, headers, body):
        self.calls.append({"method": method, "url": url, "headers": headers,
                            "body": body.decode() if body else None})
        return self.responses.pop(0)


class ZaloOATest(unittest.TestCase):
    def setUp(self):
        fd, self.path = tempfile.mkstemp(suffix=".zalo-config")
        os.close(fd)
        with open(self.path, "w", encoding="utf-8") as f:
            f.write(BASE_CONFIG)

    def tearDown(self):
        os.unlink(self.path)

    def _read(self):
        return zalo_oa.read_config(self.path)

    def test_refresh_persists_rotated_refresh_token(self):
        """CỐT LÕI: refresh xong phải GHI ĐÈ refresh_token mới vào file."""
        transport = FakeTransport([
            (200, json.dumps({"access_token": "access_NEW",
                              "refresh_token": "refresh_ROTATED",
                              "expires_in": 90000})),
        ])
        oa = zalo_oa.ZaloOA(self.path, transport=transport, now=lambda: 1000.0)
        token = oa.get_access_token()

        self.assertEqual(token, "access_NEW")
        saved = self._read()
        self.assertEqual(saved["ZALO_REFRESH_TOKEN"], "refresh_ROTATED")  # đã xoay
        self.assertEqual(saved["ZALO_ACCESS_TOKEN"], "access_NEW")
        self.assertEqual(saved["ZALO_ACCESS_TOKEN_EXPIRES_AT"], str(1000 + 90000))
        # Header refresh phải mang secret_key + body grant_type=refresh_token.
        self.assertEqual(transport.calls[0]["headers"]["secret_key"], "secret_abc")
        self.assertIn("grant_type=refresh_token", transport.calls[0]["body"])

    def test_cached_access_token_skips_refresh(self):
        """access_token còn hạn → KHÔNG gọi refresh (tránh xoay token thừa)."""
        with open(self.path, "a", encoding="utf-8") as f:
            f.write("ZALO_ACCESS_TOKEN=access_CACHED\n")
            f.write("ZALO_ACCESS_TOKEN_EXPIRES_AT=100000\n")
        transport = FakeTransport([])  # rỗng: gọi mạng sẽ nổ IndexError.
        oa = zalo_oa.ZaloOA(self.path, transport=transport, now=lambda: 50000.0)
        self.assertEqual(oa.get_access_token(), "access_CACHED")
        self.assertEqual(transport.calls, [])

    def test_expired_access_token_triggers_refresh(self):
        with open(self.path, "a", encoding="utf-8") as f:
            f.write("ZALO_ACCESS_TOKEN=access_OLD\n")
            f.write("ZALO_ACCESS_TOKEN_EXPIRES_AT=1000\n")
        transport = FakeTransport([
            (200, json.dumps({"access_token": "access_FRESH",
                              "refresh_token": "refresh_ROTATED",
                              "expires_in": 90000})),
        ])
        oa = zalo_oa.ZaloOA(self.path, transport=transport, now=lambda: 999999.0)
        self.assertEqual(oa.get_access_token(), "access_FRESH")

    def test_exchange_code_seeds_tokens(self):
        transport = FakeTransport([
            (200, json.dumps({"access_token": "a1", "refresh_token": "r1",
                              "expires_in": 90000})),
        ])
        oa = zalo_oa.ZaloOA(self.path, transport=transport, now=lambda: 0.0)
        oa.exchange_code("THE_CODE")
        self.assertIn("grant_type=authorization_code", transport.calls[0]["body"])
        self.assertIn("code=THE_CODE", transport.calls[0]["body"])
        self.assertEqual(self._read()["ZALO_REFRESH_TOKEN"], "r1")

    def test_oauth_failure_raises_with_body(self):
        transport = FakeTransport([
            (200, json.dumps({"error": -14003,
                              "error_description": "Invalid refresh token"})),
        ])
        oa = zalo_oa.ZaloOA(self.path, transport=transport)
        with self.assertRaises(RuntimeError) as ctx:
            oa.get_access_token()
        self.assertIn("Invalid refresh token", str(ctx.exception))

    def test_send_uses_fresh_token_and_checks_error(self):
        with open(self.path, "a", encoding="utf-8") as f:
            f.write("ZALO_ACCESS_TOKEN=access_CACHED\n")
            f.write("ZALO_ACCESS_TOKEN_EXPIRES_AT=100000\n")
        transport = FakeTransport([
            (200, json.dumps({"error": 0, "message": "Success",
                              "data": {"message_id": "m1"}})),
        ])
        oa = zalo_oa.ZaloOA(self.path, transport=transport, now=lambda: 50000.0)
        oa.send("user_tran", "xin chào")
        call = transport.calls[0]
        self.assertEqual(call["headers"]["access_token"], "access_CACHED")
        self.assertEqual(json.loads(call["body"])["recipient"]["user_id"], "user_tran")

    def test_send_error_raises(self):
        with open(self.path, "a", encoding="utf-8") as f:
            f.write("ZALO_ACCESS_TOKEN=access_CACHED\n")
            f.write("ZALO_ACCESS_TOKEN_EXPIRES_AT=100000\n")
        transport = FakeTransport([
            (200, json.dumps({"error": -32, "message": "user out of CS window"})),
        ])
        oa = zalo_oa.ZaloOA(self.path, transport=transport, now=lambda: 50000.0)
        with self.assertRaises(RuntimeError):
            oa.send("user_tran", "hi")

    def test_write_config_keeps_comments_and_other_lines(self):
        zalo_oa.write_config_keys(self.path, {"ZALO_REFRESH_TOKEN": "rX"})
        with open(self.path, encoding="utf-8") as f:
            raw = f.read()
        self.assertIn("# Config demo", raw)          # comment còn nguyên
        self.assertIn("ZALO_HANDOFF_USER_ID=user_tran", raw)  # dòng khác còn nguyên
        self.assertIn("ZALO_REFRESH_TOKEN=rX", raw)
        self.assertEqual(raw.count("ZALO_REFRESH_TOKEN="), 1)  # không nhân đôi

    def test_missing_required_field_raises(self):
        with open(self.path, "w", encoding="utf-8") as f:
            f.write("ZALO_APP_ID=1\n")  # thiếu secret
        with self.assertRaises(ValueError):
            zalo_oa.ZaloOA(self.path, transport=FakeTransport([]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
