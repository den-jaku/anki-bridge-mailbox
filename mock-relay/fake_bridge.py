#!/usr/bin/env python3
"""疑似スマホクライアント（橋アプリの代わり）。

AnkiDroid の代わりに固定のデッキ/カードデータを返す。
本物ではここが Android 橋アプリ + ContentProvider になる。
実行済み id を保持し、冪等キーで二重実行を防ぐ。
"""
import json
import time
import urllib.request

BASE = "http://127.0.0.1:18765"
TOKEN = "dummy-bridge-token"  # ダミー。本物は Keystore 保管

DECKS = [
    {"id": 1, "name": "乙4", "new": 61, "due": 0},
    {"id": 2, "name": "乙6", "new": 53, "due": 0},
]
CARDS = [
    {"id": 101, "deck_id": 1, "question": "（疑似）危険物の類の覚え方は？", "answer": "（疑似）答え", "due": True},
    {"id": 102, "deck_id": 1, "question": "（疑似）指定数量の倍数の計算は？", "answer": "（疑似）答え", "due": True},
]

executed = {}   # id -> response（冪等）
rate_count = 0  # 二重実行チェック用


def handle(req):
    global rate_count
    op, params = req["op"], req.get("params") or {}
    if op == "list_decks":
        return {"decks": DECKS}
    if op == "get_due_cards":
        limit = params.get("limit", 20)
        cards = [c for c in CARDS if c["deck_id"] == params.get("deck_id") and c["due"]]
        return {"cards": cards[:limit]}
    if op == "rate_card":
        rate_count += 1
        return {"card_id": params.get("card_id"), "ease": params.get("ease"),
                "rated_total": rate_count, "note": "疑似採点（実データは変わらない）"}
    if op == "add_note":
        return {"note_id": 999, "note": "疑似追加"}
    if op == "update_note_fields":
        return {"note_id": params.get("id"), "note": "疑似更新"}
    if op in ("notes_info", "find_notes"):
        return {"notes": []}
    raise ValueError("unknown_op")


def call(path, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    r = urllib.request.Request(BASE + path, data=data,
                               headers={"X-Bridge-Token": TOKEN,
                                        "Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=10) as resp:
        return json.loads(resp.read())


def main():
    print("[bridge] 疑似橋アプリ起動、外向き接続（ポーリング）開始", flush=True)
    while True:
        try:
            got = call("/bridge/poll")
        except Exception as e:
            print(f"[bridge] poll error: {e}", flush=True)
            time.sleep(1)
            continue
        req = got.get("request")
        if not req:
            continue
        rid = req["id"]
        if rid in executed:
            print(f"[bridge] duplicate id={rid} -> cached response, not re-executed", flush=True)
            call("/bridge/result", executed[rid])
            continue
        if req.get("expires_at", 0) < time.time():
            resp = {"id": rid, "ok": False, "error": "expired"}
        else:
            try:
                resp = {"id": rid, "ok": True, "result": handle(req), "error": None}
            except Exception as e:
                resp = {"id": rid, "ok": False, "error": str(e)}
        executed[rid] = resp
        print(f"[bridge] executed op={req['op']} id={rid} ok={resp['ok']}", flush=True)
        call("/bridge/result", resp)


if __name__ == "__main__":
    main()
