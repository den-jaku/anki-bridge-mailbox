#!/usr/bin/env python3
"""Muse側クライアント（疑似）。

本物では HTTPS + APIキー（Secure Vault）のカスタムコネクタになる。
書き込み op は confirmed=True（広季の確認済み）を付けないとリレーが拒否する。
"""
import json
import time
import urllib.request
import uuid

BASE = "http://127.0.0.1:18765"
API_KEY = "dummy-api-key"  # ダミー。本物は Secure Vault


def request(op, params=None, confirmed=False, req_id=None, expires_in=30, api_key=None):
    payload = {
        "id": req_id or str(uuid.uuid4()),  # 冪等キー
        "op": op,
        "params": params or {},
        "confirmed": confirmed,
        "expires_at": time.time() + expires_in,
    }
    r = urllib.request.Request(
        BASE + "/request",
        data=json.dumps(payload).encode(),
        headers={"X-Api-Key": api_key or API_KEY, "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(r, timeout=15) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as e:
        return json.loads(e.read())


if __name__ == "__main__":
    print(json.dumps(request("list_decks"), ensure_ascii=False, indent=2))
