# 橋プロトコル（案）

## リクエスト（Muse → リレー → 橋アプリ）

```json
{
  "id": "uuid（冪等キー）",
  "op": "list_decks | get_due_cards | notes_info | find_notes | rate_card | add_note | update_note_fields",
  "params": {},
  "expires_at": "ISO8601"
}
```

## レスポンス（橋アプリ → リレー → Muse）

```json
{
  "id": "同じuuid",
  "ok": true,
  "result": {},
  "error": null
}
```

## ルール

- opは許可リスト制。未知のopは橋アプリが拒否する。
- 書き込みop（rate_card / add_note / update_note_fields）は
  Muse側で確認を挟んでから送る。橋アプリは実行済みidを保持し、二重実行しない。
- expires_atを過ぎたリクエストは実行せず、ok:false / error:"expired" を返す。
- 橋アプリ未接続時、リレーは即座に ok:false / error:"bridge_offline" を返す（キューに溜めない）。
- カード内容をリレーに保存しない。ログにも残さない。
