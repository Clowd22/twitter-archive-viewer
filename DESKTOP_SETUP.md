# デスクトップPCでのセットアップ指示書（OpenCode用）

この指示書は、デスクトップPC（Windows）側の OpenCode に読ませて、Twitter（いいね）データの定期更新タスクをセットアップさせるためのものです。

---

## 目的

このリポジトリ（twitter-archive-viewer）の Twitter データ更新を、デスクトップPCでも定期実行できるようにする。

**取得・保存する情報（いいね1件ごと）:**

| フィールド | 内容 | 取得元 |
|---|---|---|
| `text` / `url` / `date` | 本文・URL・日付 | スクレイピング / like.js |
| `images` | 画像URL（pCloudバックアップ後は filedn.com URL） | fetch_images.py |
| `author_name` / `author_screen_name` / `author_id` | 投稿者名・@ユーザー名・ユーザーID | fetch_images.py |
| `author_avatar` | アイコンURL（バックアップ後は filedn.com URL） | fetch_images.py |
| `quote` | 引用リツイート情報（投稿者・本文・画像） | fetch_images.py |
| `lang` | 言語コード | fetch_images.py |
| `translated_text` | 日本語以外のツイートのGrok翻訳 | translate_tweets.py |
| `videos` | 動画情報（サムネイル・再生時間・mp4 URL） | fetch_videos.py |
| `has_video` | 動画の有無 | fetch_videos.py |

- 動画は **5分（300秒）以内のものだけ** pCloud に本体をバックアップ（それ以上はサムネイルのみ）。
- 画像・アイコン・動画・サムネイルは pCloud の `Public Folder/media/` に保存し、`https://filedn.com/ljwMqlYTJoJJfOpvUNq964V/media/...` のダイレクトリンクに差し替える。
- **スクレイピング時（`likes_scraper.py` / `likes_scraper_ci.py`）に、ログイン済みブラウザの DOM から投稿者名・@ユーザー名・アイコン・日時・画像・動画サムネイルも直接取得する**（`dom_extract.py`）。これにより鍵アカウント（protected）のいいねも表示情報を取得できる（fxtwitter API は鍵アカウントに 401 を返すため、API取得は補完用）。既存データに欠けている投稿者情報なども、次回スクレイピング時に DOM 情報で補完される。

## 基本方針（固定の要望）

1. **「PCを起動した時についでに実行」** する運用を基本とする（常時起動・常時スリープ無効にはしない）。
2. **進捗・完了・エラーは Discord のアラートサーバーに通知**する。
3. **データ（画像・動画・アイコン）の保存先は pCloud**（2TB、契約済み）。
4. 秘密情報は `grok_scraper/.env`（git管理外）にのみ保存し、ログ・コミットに出さない。

## セットアップ手順（Windows）

### 1. 必要なツールの準備

```powershell
cd C:\Users\shu\Documents\python_lesson\twitter-archive-viewer
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install browser_cookie3 playwright patchright requests
# rclone（pCloud用）: winget install Rclone.Rclone
```

### 2. 秘密情報の設定（`grok_scraper/.env`）

```
DISCORD_WEBHOOK_URL=<DiscordアラートサーバーのWebhookURL>
PCLOUD_ACCESS_TOKEN=<pCloudのOAuthアクセストークン>
PCLOUD_API_HOST=api.pcloud.com
TWITTER_AUTH_TOKEN=<Xのauth_token Cookie>
TWITTER_CT0=<Xのct0 Cookie>
TWITTER_TWID=<Xのtwid Cookie>
```

- pCloud のトークンは `rclone authorize pcloud` で取得できる（USリージョン）。
- `rclone config` で remote 名 `pcloud`（type: pcloud）を設定しておく。

### 3. 実行スクリプト（`update_local.ps1`）の処理順

**重要: `likes_data.json` を書き換える処理は同時に実行しないこと（書き込み競合でデータが消える）。必ず順番に実行する。**

1. `likes_scraper.py --max-scroll 150` — いいね欄のスクレイピング（新規いいねの追加）
2. `tweets_scraper.py` — ツイートのスクレイピング
3. `fetch_images.py --workers 10` — 画像・投稿者名・@ユーザー名・ユーザーID・アイコン・引用RT・言語を取得
4. `fetch_videos.py --workers 16` — 動画情報（サムネイル・再生時間・mp4 URL・has_video）を取得
5. `translate_tweets.py --workers 2` — 日本語以外を Grok 翻訳（fxtwitter `?lang=ja&translate=1`）
6. `backup_media.py --batch-size 1000 --workers 16` — 画像・アイコンを pCloud へバックアップし URL を filedn.com に差し替え
7. `backup_videos.py --batch-size 40 --workers 4` — 5分以内の動画とサムネイルを pCloud へ（5分超はサムネイルのみ）
8. `split_data.py` — `likes_chunks/`（年別チャンク）を生成（ビューアの初期表示高速化）
9. `git add likes_data.json viewer_data.json likes_chunks` → 変更があれば commit & push
10. `notify.py` で Discord に成否を通知

### 4. タスクスケジューラの登録（ログオン時実行）

- トリガー: **ログオン時**（「ユーザーがログオンしたとき」）
- 操作: `powershell.exe -ExecutionPolicy Bypass -File "C:\Users\shu\Documents\python_lesson\twitter-archive-viewer\update_local.ps1"`
- 常時起動・定刻実行はしない（PCを使い始めた時に最新化される）。

### 5. 検証

- 手動で `powershell -ExecutionPolicy Bypass -File update_local.ps1` を実行し、
  スクレイピング → 取得 → 翻訳 → バックアップ → 分割 → push → 通知 まで動くことを確認する。
- ログは `logs/update-*.log` に出力される。
- 長時間処理の監視を付けたい場合は `watchdog.py` を使う：
  `python watchdog.py --name <処理名> --pid <PID> --log <ログファイル> --stall 600`

## 実行スクリプト（macOS / launchd の場合）

`grok_scraper/update_local.sh` を `~/Library/LaunchAgents/com.user.update-twitter.plist` の `RunAtLoad` から呼び出す（`StartCalendarInterval` は使わない）。

```xml
<key>ProgramArguments</key>
<array>
  <string>/bin/bash</string>
  <string>/絶対パス/twitter-archive-viewer/grok_scraper/update_local.sh</string>
</array>
<key>RunAtLoad</key><true/>
```

## デプロイ

- **GitHub Pages**: `git push` で自動反映（`likes.html` / `likes_data.json` / `likes_chunks/`）。
- **Cloudflare**（`https://twitter-archive-viewer.syu6790.workers.dev/likes`）: サイト変更時のみ手動で再デプロイが必要。
  Worker は静的ファイル配信（`site/`）＋共有ストレージ API（KV: `FILTERS_KV`）を担当する。
  設定ファイルは `cloudflare/worker.js` と `cloudflare/wrangler.jsonc` に保存済み。

  ```powershell
  # デプロイ用ディレクトリを用意
  mkdir cf_deploy\site -Force
  copy cloudflare\worker.js cf_deploy\
  copy cloudflare\wrangler.jsonc cf_deploy\
  # サイトファイル一式を site/ へコピー（likes.html, likes_data.json, likes_chunks, index.html, viewer_data.json, downloaded_images, img など）
  copy likes.html cf_deploy\site\
  copy likes_data.json cf_deploy\site\
  xcopy /E /I /Y likes_chunks cf_deploy\site\likes_chunks
  # デプロイ
  cd cf_deploy
  npx wrangler deploy
  ```

  - 共有ストレージ API: `GET/PUT https://twitter-archive-viewer.syu6790.workers.dev/api/store/filters` と `/api/store/favs`（KV 保存、認証なし）。
  - `likes.html` は保存フィルター・お気に入りをこの API 経由で複数端末共有する（失敗時は localStorage にフォールバック）。

## 注意事項

- 秘密情報（Discord Webhook、pCloud トークン、Twitter Cookie）は `.env` にのみ保存し、ログ・コミットに出さない。
- `likes_data.json` を書き換えるスクリプトを並行実行しない（競合でデータが失われる）。
- fxtwitter API は無料（APIキー不要、1,000リクエスト/分/IP）。Google Translate は使わず fxtwitter の Grok 翻訳を使用。
- 削除済み・非公開ツイート（404/401）は取得不可のため未取得のままになる。
- バックアップは再実行可能（すでに pCloud にあるファイル・filedn.com に置換済みのURLはスキップ）。
- `sudo` が必要な操作があれば、ユーザーに実行してもらう（パスワードは扱わない）。
