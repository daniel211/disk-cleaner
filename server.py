#!/usr/bin/env python3
"""Server cục bộ cho tiện ích dọn ổ đĩa. Chạy: python3 server.py  (trình duyệt tự mở)
Hoặc mở "Disk Cleaner.app" sau khi chạy ./build_app.sh.

Chỉ lắng nghe trên 127.0.0.1. Mọi lời gọi /api/* đều cần token sinh ngẫu nhiên mỗi lần
khởi động. Token không nằm trong trang được phục vụ: nó chỉ có trong tệp open.html (quyền
0600, chỉ chủ máy đọc được) dùng để mở trình duyệt, nên tài khoản khác trên cùng máy không
lấy được. Server chỉ nhận ID của mục đã có trong kết quả quét — client không bao giờ gửi đường dẫn.
"""
from __future__ import annotations

import argparse
import hmac
import json
import os
import secrets
import subprocess
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from i18n import LANGS, translate_snapshot
from scanner import Cleaner

BASE = os.path.dirname(os.path.abspath(__file__))
STATIC = {
    "/static/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/static/style.css": ("style.css", "text/css; charset=utf-8"),
}
TOKEN = secrets.token_urlsafe(32)
APP_DIR = os.path.expanduser("~/Library/Application Support/DiskCleaner")
LOG_PATH = os.path.join(APP_DIR, "cleanup.log")
OPEN_PAGE = os.path.join(APP_DIR, "open.html")   # trang chuyển hướng mang token, quyền 0600
CLEANER = Cleaner(log_path=LOG_PATH)
IDLE_EXIT_SECONDS = 600   # tự tắt nếu không còn tab nào mở (trang gửi heartbeat mỗi 60 giây)
LAST_SEEN = [time.time()]
SERVER: list = []
MAX_BODY = 256 * 1024
ALLOWED_HOSTS: set[str] = set()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):  # im lặng; nhật ký xóa nằm ở LOG_PATH
        pass

    def send_response(self, code, message=None):  # không lộ header Server kể cả ở trang lỗi
        self.send_response_only(code, message)

    def _send(self, code: int, body: bytes, ctype: str):
        self.send_response_only(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy",
                         "default-src 'none'; script-src 'self'; style-src 'self'; "
                         "connect-src 'self'; base-uri 'none'; form-action 'none'; "
                         "frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code: int, obj):
        self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"),
                   "application/json; charset=utf-8")

    def _host_ok(self) -> bool:
        # chặn DNS rebinding: Host phải đúng là địa chỉ loopback của server
        return self.headers.get("Host", "") in ALLOWED_HOSTS

    def _authed(self) -> bool:
        return hmac.compare_digest(self.headers.get("X-CSRF-Token", ""), TOKEN)

    def do_GET(self):
        if not self._host_ok():
            return self._json(403, {"error": "forbidden"})
        path = self.path.split("?", 1)[0]
        if path == "/":
            with open(os.path.join(BASE, "static", "index.html"), encoding="utf-8") as f:
                return self._send(200, f.read().encode("utf-8"), "text/html; charset=utf-8")
        if path in STATIC:
            name, ctype = STATIC[path]
            with open(os.path.join(BASE, "static", name), "rb") as f:
                return self._send(200, f.read(), ctype)
        if path == "/api/status":
            if not self._authed():  # danh sách đường dẫn cũng là thông tin riêng tư
                return self._json(403, {"error": "forbidden"})
            LAST_SEEN[0] = time.time()
            query = self.path.partition("?")[2]
            lang = "en" if "lang=en" in query.split("&") else LANGS[0]
            return self._json(200, translate_snapshot(CLEANER.snapshot(), lang))
        self._json(404, {"error": "not found"})

    def do_POST(self):
        if not self._host_ok():
            return self._json(403, {"error": "forbidden"})
        origin = self.headers.get("Origin")
        if origin and origin.split("://", 1)[-1] not in ALLOWED_HOSTS:
            return self._json(403, {"error": "forbidden"})
        if not self._authed():
            return self._json(403, {"error": "forbidden"})
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = -1
        if length < 0 or length > MAX_BODY:
            return self._json(413, {"error": "body too large"})
        try:
            body = json.loads(self.rfile.read(length) or b"{}")
        except ValueError:
            return self._json(400, {"error": "invalid json"})
        if not isinstance(body, dict):
            return self._json(400, {"error": "invalid body"})

        path = self.path.split("?", 1)[0]
        if path == "/api/scan":
            ok = CLEANER.start_scan()
            return self._json(200 if ok else 409, {"started": ok})
        if path == "/api/delete":
            ids = body.get("ids")
            if (not isinstance(ids, list) or not ids or len(ids) > 5000
                    or not all(isinstance(i, str) and len(i) == 16 for i in ids)):
                return self._json(400, {"error": "invalid ids"})
            ok = CLEANER.start_delete(ids)
            return self._json(200 if ok else 409, {"started": ok})
        if path == "/api/quit":
            if CLEANER.state != "idle":
                return self._json(409, {"error": "busy"})
            self._json(200, {"ok": True})
            threading.Thread(target=SERVER[0].shutdown, daemon=True).start()
            return
        if path == "/api/reveal":
            item = CLEANER.items.get(body.get("id")) if isinstance(body.get("id"), str) else None
            if not item or not os.path.lexists(item.path):
                return self._json(404, {"error": "not found"})
            subprocess.run(["/usr/bin/open", "-R", "--", item.path], check=False, timeout=10)
            return self._json(200, {"ok": True})
        self._json(404, {"error": "not found"})


def write_open_page(port: int) -> str:
    """Tạo trang chuyển hướng tới giao diện kèm token ở phần #fragment (không gửi lên server,
    không xuất hiện trong tham số dòng lệnh). Chỉ chủ tài khoản đọc được tệp này."""
    os.makedirs(APP_DIR, mode=0o700, exist_ok=True)
    os.chmod(APP_DIR, 0o700)
    url = f"http://127.0.0.1:{port}/#{TOKEN}"
    html = ('<!doctype html><meta charset="utf-8"><title>Disk Cleaner</title>'
            f'<meta http-equiv="refresh" content="0; url={url}">'
            f'<p><a href="{url}">Mở Disk Cleaner</a></p>')
    if os.path.lexists(OPEN_PAGE):
        os.unlink(OPEN_PAGE)
    fd = os.open(OPEN_PAGE, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(html)
    return OPEN_PAGE


def main():
    ap = argparse.ArgumentParser(description="Tiện ích dọn dung lượng ổ đĩa (macOS)")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--no-open", action="store_true", help="không tự mở trình duyệt")
    args = ap.parse_args()

    ALLOWED_HOSTS.update({f"127.0.0.1:{args.port}", f"localhost:{args.port}"})
    srv = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    page = write_open_page(args.port)
    print(f"Disk Cleaner đang chạy tại http://127.0.0.1:{args.port}  (Ctrl+C để thoát)")
    print(f"Để mở giao diện, mở tệp: {page}", flush=True)
    if not args.no_open:
        webbrowser.open("file://" + page)
    SERVER.append(srv)

    def watchdog():
        while True:
            time.sleep(30)
            if CLEANER.state == "idle" and time.time() - LAST_SEEN[0] > IDLE_EXIT_SECONDS:
                srv.shutdown()
                return
    threading.Thread(target=watchdog, daemon=True).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    try:
        os.unlink(page)
    except OSError:
        pass
    print("Đã dừng.")
    sys.exit(0)


if __name__ == "__main__":
    main()
