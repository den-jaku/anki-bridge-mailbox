#!/usr/bin/env python3
"""end-to-end テスト: リレー + 疑似橋を起動し、往復を確認する。"""
import json
import subprocess
import sys
import time
import urllib.request

from muse_client import request

HERE = __file__.rsplit("/", 1)[0]
results = []


def check(name, cond, detail=""):
    results.append((name, cond))
    print(f"{'PASS' if cond else 'FAIL'}: {name} {detail}", flush=True)


def main():
    relay = subprocess.Popen([sys.executable, f"{HERE}/relay.py"],
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    bridge = None
    try:
        time.sleep(0.5)
        # 橋未接続
        r = request("list_decks")
        check("bridge_offline when no bridge", r.get("error") == "bridge_offline", json.dumps(r, ensure_ascii=False))

        bridge = subprocess.Popen([sys.executable, f"{HERE}/fake_bridge.py"],
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        for _ in range(50):
            try:
                with urllib.request.urlopen("http://127.0.0.1:18765/health", timeout=2) as resp:
                    if json.loads(resp.read()).get("bridge_online"):
                        break
            except Exception:
                pass
            time.sleep(0.2)

        r = request("list_decks")
        check("list_decks", r.get("ok") and len(r["result"]["decks"]) == 2, json.dumps(r, ensure_ascii=False))

        r = request("get_due_cards", {"deck_id": 1, "limit": 10})
        check("get_due_cards", r.get("ok") and len(r["result"]["cards"]) == 2, json.dumps(r, ensure_ascii=False))

        # 書き込み確認なしは拒否
        r = request("rate_card", {"card_id": 101, "ease": 3})
        check("rate_card without confirmation rejected",
              r.get("error") == "confirmation_required", json.dumps(r, ensure_ascii=False))

        # 確認付き採点 + 同じ冪等キーで再送しても二重実行しない
        rid = "test-rate-1"
        r1 = request("rate_card", {"card_id": 101, "ease": 3}, confirmed=True, req_id=rid)
        r2 = request("rate_card", {"card_id": 101, "ease": 3}, confirmed=True, req_id=rid)
        check("rate_card confirmed", r1.get("ok") and r1["result"]["rated_total"] == 1,
              json.dumps(r1, ensure_ascii=False))
        check("idempotent resend not re-executed",
              r2.get("ok") and r2["result"]["rated_total"] == 1, json.dumps(r2, ensure_ascii=False))

        r = request("delete_everything")
        check("unknown op rejected", r.get("error") == "unknown_op", json.dumps(r, ensure_ascii=False))

        r = request("list_decks", api_key="wrong")
        check("bad api key rejected", r.get("error") == "unauthorized", json.dumps(r, ensure_ascii=False))

        r = request("list_decks", expires_in=-1)
        check("expired rejected", r.get("error") == "expired", json.dumps(r, ensure_ascii=False))
    finally:
        for p in (bridge, relay):
            if p:
                p.terminate()
        for name, p in (("bridge", bridge), ("relay", relay)):
            if p:
                out, _ = p.communicate(timeout=5)
                print(f"--- {name} log ---\n{out}", flush=True)

    failed = [n for n, ok in results if not ok]
    print(f"\n{len(results) - len(failed)}/{len(results)} passed")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
