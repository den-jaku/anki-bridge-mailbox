# 小さな橋 — AnkiDroid × Muse 接続設計

作成: 2026-12-24 / 状態: 設計案（未実装・未検証）

## 結論（推奨案）

**自前の小さなAndroid橋アプリ + 外向き接続リレー、セッション時のみ接続** を推奨する。

- 橋アプリはAnkiDroid公式API（ContentProvider）を叩く。AnkiDroid本体は無改造。
- 橋アプリは自分から外向きにWSSでリレーへ接続する。スマホにポートを開けない。
- Muse側はHTTPSのカスタムコネクタでリレーへリクエストを置き、橋アプリが実行して結果を返す。
- 常駐させない。勉強を始める時に橋アプリを開いて「接続」を押し、終わったら切る。
  これで電池・OPPOのバックグラウンド制限・常駐通知の問題をほぼ回避できる。
- 書き込み操作（採点・カード追加・編集）は、Muse側で確認を挟む運用にする。

理由: AnkiMCP遠隔方式はOAuthクライアント登録で詰まり、Local Wi-Fi方式はMuse VMから届かない。
Tailscale方式は到達性はあるが、Museの保存済み資格情報を載せられるのは
「公開信頼された証明書を持つMagicDNS名へのHTTPS」だけであり、スマホ単体では用意しにくい。
外向きリレーなら、Muse側は通常のHTTPS + APIキー（Secure Vault）で済む。

## 確認済み事実（一次資料）

### AnkiDroid公式API

出典: ankidroid/Anki-Android リポジトリ `api/` モジュール（2026-12-24取得、読み取りのみ）

- APIライブラリはLGPL-3.0（`api/COPYING.LESSER`）。
- 権限: `com.ichi2.anki.permission.READ_WRITE_DATABASE`（危険権限、実行時許可が必要）。
- Provider authority: `com.ichi2.anki.flashcards`。
- `AddContentApi` でできること:
  - ノート追加（単体・複数）、重複検索、ノート取得、フィールド更新、タグ更新
  - メディア追加（Uri経由）
  - モデル（ノートタイプ）一覧・フィールド一覧・新規作成（Basic/Basic2/カスタム）、プレビュー
  - デッキ一覧・名前取得・新規作成
  - カードのフラグ設定
- `FlashCardsContract` のContentProvider直接クエリで読めるもの:
  - デッキ（名前・ID・件数・filtered判定・説明）
  - ノート（guid・mid・tags・flds等）
  - カード（deck_id・question/answer・queue・due・interval・reps・lapses・FSRS stability/difficulty等）
  - ReviewInfo（`schedule`）: 次回レビュー時刻、ボタン数、ease、所要時間、bury/suspend指定
    → 採点・bury・suspendはこのURIへのupdateで書ける（AnkiMCPも同経路）。
- できないこと（AnkiMCP README/DECISIONSでも明記）:
  - unsuspend / unbury、再スケジュール、filtered deck作成、FSRS設定変更
  - AnkiDroid画面を開く操作、メディアの読み出し
  - 同期（sync）は自動実行できず、通知タップを促す形になる
- API spec version: v1（AnkiDroid 2.5）/ v2（2.6）。現行2.25.3はv2系のはずだが実機未確認。

### 既存OSS

| プロジェクト | ライセンス | 内容 | 再利用評価 |
|---|---|---|---|
| ankimcp/ankidroid-mcp | AGPL-3.0 | MCPサーバーアプリ。遠隔トンネル+Local Wi-Fi。公式API使用 | コード流用すると橋アプリ全体がAGPLになる。個人利用・非配布なら実害は小さいが、将来配布・公開するならソース公開義務。設計の参考に留め、コードは写さないのが無難 |
| KamWithK/AnkiconnectAndroid | GPL-3.0 | AnkiConnect互換HTTPサーバー（localhost:8765）。Yomitan向け | 同上GPL。アクション範囲はカード作成中心で、採点・due取得は弱い。参考のみ |
| AnkiDroid api ライブラリ | LGPL-3.0 | 公式APIクライアント | ライブラリとしてリンクする形なら自前コードへの波及は小さい。ただし配布形態は要確認。そもそもContentProviderを直接叩けば依存なしで書ける |

セキュリティ面の既存知見:
- AnkiMCP Local方式は平文HTTP・トークン任意で、同一Wi-Fiの誰でも読み書き可能になり得る（README明記）。
  橋アプリではこの形を採用しない。
- AnkiConnect系はlocalhost前提の設計で、外部公開を想定していない。

### Muse側の制約（コネクタ文書より）

- カスタムコネクタの資格情報は、登録済みホストへのHTTPSリクエストにのみ差し込まれる。
  IPアドレス・平文HTTPには載らない。
- Tailscale: Muse VMはクライアントとしてtailnetに参加でき、TCP接続は可能。
  ただし資格情報を載せるにはMagicDNS名+公開信頼証明書のHTTPSが必要。
  スマホのTailscaleアプリ単体では `tailscale serve` 相当の証明書発行ができない（推測、要確認）。

## 経路比較

| 経路 | 到達性 | 認証 | 電池/常駐 | セキュリティ | 判定 |
|---|---|---|---|---|---|
| (a) 外向きWSSリレー（自前） | どこでも可 | Muse→リレー: APIキー（Vault）。橋→リレー: 端末トークン（Keystore保管） | セッション時のみ接続なら小 | リレーはカード内容を見る。TLS必須。将来E2E暗号化可 | **推奨** |
| (b) Tailscale直結 | tailnet内のみ | ACLで端末制限は可だが、Museの資格情報をHTTPに載せられない | Tailscale常駐+橋常駐 | tailnet内は暗号化。ただしLAN側リスニングに注意 | 次点。証明書問題が解ければ最速 |
| (c) 家のPCを橋 | PC起動時のみ | PC側でHTTPS+証明書を用意可能 | スマホ常駐不要 | Ankiデスクトップ+同期経由。二重管理に近い | 運用が重い |
| (d) AnkiMCP遠隔 | 実績あり | OAuth登録で詰まった | プッシュ起床あり | 第三者リレー経由 | 登録許可が下りれば最楽。再挑戦の価値あり |

## 推奨構成の詳細

```
Muse VM ──HTTPS+APIキー──▶ リレー（小さなHTTPS/WSSサーバー）
                              ▲ WSS外向き接続（セッション時のみ）
                         橋アプリ（Android）
                              │ ContentProvider / AddContentApi相当
                         AnkiDroid（無改造）
```

### プロトコル（最小）

リクエスト/レスポンスはJSON。操作は許可リスト制にする。

- 読み取り: `list_decks`（件数付き）, `get_due_cards(deck_id, limit)`,
  `notes_info(ids)`, `find_notes(query, limit)`
- 書き込み（確認必須）: `rate_card(card_id, ease, time_taken_ms)`,
  `add_note(deck_id, model_id, fields, tags)`, `update_note_fields(id, fields)`
- 対象外: 削除、unsuspend、再スケジュール、FSRS設定、同期の自動実行

各リクエストに `id`（冪等キー）と `expires_at` を付け、期限切れ・重複実行を防ぐ。
採点は二重送信が事故になるため、橋アプリ側で実行済みidを保持する。

### 認証と権限最小化

- 橋アプリの端末トークンは初回ペアリング時に生成し、Android Keystoreで保管。
  リレーにはハッシュだけ置く。
- Muse→リレーのAPIキーはSecure Vaultに登録し、チャット・ファイルに書かない。
- 橋アプリのAndroid権限は最小限:
  - `com.ichi2.anki.permission.READ_WRITE_DATABASE`（AnkiDroid公式）
  - `INTERNET`
  - フォアグラウンドサービス用（接続中のみ、通知表示）
  - 位置・連絡先・ストレージ等は要求しない
- リレーはリクエスト本文を保存しない（通過のみ）。ログにもカード内容を残さない。

### 電池・OPPO対策

- セッション接続方式が主対策。接続中はフォアグラウンドサービス+通知でOSに明示する。
- それでも切れる場合の手順（実機確認が必要）:
  設定→アプリ→橋アプリ→バッテリー→バックグラウンド動作を許可／自動起動を許可、
  電池最適化を「最適化しない」。AnkiDroid側も同様。
- 切断時はMuse側が「橋が未接続」と分かるエラーを返し、勝手に再送しない。

## 実装計画

### Phase 0: 実機プローブ（半日）
1. 橋アプリ雛形をビルドし、権限許可→デッキ一覧取得だけ通す。
2. dueカード取得と採点（テスト用デッキで）を通す。
3. OPPO実機で画面OFF時の挙動を確認する。

### Phase 1: リレー最小（半日〜1日）
4. リレー（HTTPS受付+WSS配信、キューはメモリのみ）を用意する。
   置き場所は要判断（自前VPS / Cloudflare Workers等 / VercelはWSS常駐に不向きな可能性）。
5. Muse側カスタムコネクタ（APIキー登録、ヘルパーCLI）を作る。
6. `list_decks` をMuseから実証する。

### Phase 2: 勉強部屋連携
7. 採点・カード追加を、確認ステップ付きで開放する。
8. Space「MuseとAnki勉強部屋」の同期先をAnkiWebブラウザ経由から橋経由へ差し替えるか検討。

### 広季がやる操作
- 橋アプリのインストール（APK直入れ）とAnkiDroid権限の許可
- 初回ペアリング（画面のコード確認）
- OPPOの電池設定（必要な場合のみ）
- リレーの置き場所と費用の判断
- 書き込み操作をどこまで自動化するかの判断

## 未確認・推測

- AnkiDroid 2.25.3でのProvider spec versionと、各URIの実挙動（実機未検証）。
- スマホTailscaleで証明書付きHTTPSが用意できるか（できないと推測）。
- リレーの置き場所ごとのWSS可否・費用。
- 橋アプリのビルド環境（このVMにAndroid SDKなし。PC側ビルドか、SDK導入が要る）。
