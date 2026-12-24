#!/usr/bin/env python3
"""疑似リレーサーバー（ローカルのみ）。

本物では HTTPS 受付 + WSS 配信になる部分を、HTTP ポーリングで再現する。
- Muse側: POST /request （X-Api-Key ヘッダ）
- 橋側:   GET  /bridge/poll （X-Bridge-Token ヘッダ、ロングポーリング）
          POST /bridge/result
トークンはダミー。カード内容は保存しない（通過のみ、ログにも出さない）。
"""
import hashlib
import hmac
import json
import queue
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# ダミートークン（本物では Secure Vault / Keystore + ハッシュ保管）
API_KEY_HASH = hashlib.sha256(b"dummy-api-key").hexdigest()
BRIDGE_TOKEN_HASH = hashlib.sha256(b"dummy-bridge-token").hexdigest()

READ_OPS = {"list_decks", "get_due_cards", "notes_info", "find_notes"}
WRITE_OPS = {"rate_card", "add_note", "update_note_fields"}
ALLOWED_OPS = READ_OPS | WRITE_OPS

pending = queue.Queue()          # リレー -> 橋
results = {}                     # id -> (Event, response)
results_lock = threading.Lock()
bridge_seen = {"at": 0.0}


def token_ok(value, expected_hash):
    if not value:
        return False
    return hmac.compare_digest(hashlib.sha256(value.encode()).hexdigest(), expected_hash)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):  # カード内容をログに残さない
        print(f"[relay] {self.command} {self.path}", flush=True)

    def _send(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}")

    def do_POST(self):
        if self.path == "/request":
            if not token_ok(self.headers.get("X-Api-Key"), API_KEY_HASH):
                return self._send(401, {"ok": False, "error": "unauthorized"})
            req = self._body()
            rid, op = req.get("id"), req.get("op")
            if op not in ALLOWED_OPS:
                return self._send(200, {"id": rid, "ok": False, "error": "unknown_op"})
            if op in WRITE_OPS and not req.get("confirmed"):
                return self._send(200, {"id": rid, "ok": False, "error": "confirmation_required"})
            if req.get("expires_at", 0) < time.time():
                return self._send(200, {"id": rid, "ok": False, "error": "expired"})
            if time.time() - bridge_seen["at"] > 5:
                return self._send(200, {"id": rid, "ok": False, "error": "bridge_offline"})
            ev = threading.Event()
            with results_lock:
                results[rid] = [ev, None]
            pending.put(req)
            if not ev.wait(timeout=10):
                return self._send(200, {"id": rid, "ok": False, "error": "timeout"})
            with results_lock:
                resp = results.pop(rid)[1]
            return self._send(200, resp)

        if self.path == "/bridge/result":
            if not token_ok(self.headers.get("X-Bridge-Token"), BRIDGE_TOKEN_HASH):
                return self._send(401, {"ok": False, "error": "unauthorized"})
            resp = self._body()
            with results_lock:
                slot = results.get(resp.get("id"))
            if slot:
                slot[1] = resp
                slot[0].set()
            return self._send(200, {"ok": True})

        return self._send(404, {"ok": False, "error": "not_found"})

    def do_GET(self):
        if self.path == "/bridge/poll":
            if not token_ok(self.headers.get("X-Bridge-Token"), BRIDGE_TOKEN_HASH):
                return self._send(401, {"ok": False, "error": "unauthorized"})
            bridge_seen["at"] = time.time()
            try:
                req = pending.get(timeout=3)
                bridge_seen["at"] = time.time()
                return self._send(200, {"request": req})
            except queue.Empty:
                return self._send(200, {"request": None})
        if self.path == "/health":
            return self._send(200, {"ok": True, "bridge_online": time.time() - bridge_seen["at"] <= 5})
        return self._send(404, {"ok": False, "error": "not_found"})


if __name__ == "__main__":
    import sys
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 18765
    print(f"[relay] listening on 127.0.0.1:{port}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
