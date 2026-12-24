# 疑似リレー（モック）

本物のリレー置き場所を決める前に、流れだけを VM 内で試すための疑似実装。
外部公開なし、127.0.0.1 のみ。トークンはすべてダミー。

## 構成

| ファイル | 役割 | 本物での置き換え先 |
|---|---|---|
| `relay.py` | リレーサーバー（HTTPポーリング） | HTTPS受付 + WSS配信のリレー（置き場所は未決定） |
| `fake_bridge.py` | 疑似スマホ（固定データ） | Android橋アプリ + AnkiDroid公式API |
| `muse_client.py` | Muse側クライアント | HTTPS + APIキー（Secure Vault）のカスタムコネクタ |
| `test_e2e.py` | end-to-end テスト | — |

## 起動方法

```bash
cd ~/workspace/projects/anki-bridge/mock-relay
python3 test_e2e.py        # 全部起動してテスト（推奨）

# 手で試す場合（3ターミナル）
python3 relay.py
python3 fake_bridge.py
python3 muse_client.py     # list_decks を1回送る
```

## 再現している形

- 認証トークン: Muse→リレーは `X-Api-Key`、橋→リレーは `X-Bridge-Token`。
  リレー側はハッシュで照合（ダミー値: `dummy-api-key` / `dummy-bridge-token`）。
- 許可リスト制 op: 読み取り `list_decks / get_due_cards / notes_info / find_notes`、
  書き込み `rate_card / add_note / update_note_fields`。未知 op は拒否。
- 書き込み確認: `confirmed: true` がない書き込みはリレーが
  `confirmation_required` で拒否（本物では広季の確認後に付ける）。
- 冪等キー: リクエスト `id` を橋側が保持し、同じ id の再送は
  キャッシュ応答を返して二重実行しない（採点の二重送信対策）。
- 期限: `expires_at` を過ぎたリクエストは `expired`。
- 橋未接続: キューに溜めず即 `bridge_offline`。
- カード内容はリレーに保存せず、ログにも出さない。

## テスト結果（2026-12-24）

`python3 test_e2e.py` → **9/9 passed**

- bridge_offline（橋未接続）/ list_decks / get_due_cards
- 確認なし採点の拒否 / 確認付き採点 / 冪等再送で二重実行なし
- 未知 op 拒否 / 誤った API キー拒否 / 期限切れ拒否

## 本物に置き換えるときに変える点

1. リレー: HTTPポーリング → HTTPS + WSS。置き場所（自前VPS / Cloudflare Workers等）と費用の判断が要る。TLS必須。
2. 認証: ダミートークン → Muse側 APIキーは Secure Vault、橋側端末トークンは初回ペアリング生成 + Android Keystore 保管、リレーにはハッシュのみ。
3. 橋: 固定データ → Android橋アプリが AnkiDroid ContentProvider を叩く。権限 `READ_WRITE_DATABASE`、セッション時のみ接続、フォアグラウンドサービス通知。
4. ビルド環境: この VM に Android SDK がないため、PCビルドか SDK 導入の判断が要る。
5. 書き込み自動化範囲: 毎回確認か、採点だけ自動か。
