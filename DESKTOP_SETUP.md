# デスクトップPCでのセットアップ指示書（OpenCode用）

この指示書は、デスクトップPC側の OpenCode に読ませて、Twitterデータ更新の定期実行タスクをセットアップさせるためのものです。

---

## 目的

このリポジトリ（twitter-archive-viewer）の Twitter データ更新（いいね・ツイートのスクレイピング）を、このデスクトップPCでも定期実行できるようにセットアップする。

## 基本方針（固定の要望）

1. **「PCを起動した時についでに実行」** する運用を基本とする。
   - 常時起動・常時スリープ無効にはしない。
   - 使う時に起動し、起動したら自動で最新化されるのが理想。
2. **進捗・完了・エラーは Discord のアラートサーバーに通知**する。
3. **データ（画像・動画・アイコン・バックアップ）の保存先は pCloud**（2TB、契約済み）。

## セットアップ手順

### 1. 必要なツールの準備

```bash
# Python パッケージ（venv 推奨）
pip install browser_cookie3 playwright patchright requests

# rclone（pCloud へのアップロード用）
brew install rclone
```

### 2. 秘密情報の設定（.env）

`grok_scraper/.env` を作成し、以下を設定する（git管理外・コミットしない）：

```
DISCORD_WEBHOOK_URL=<DiscordアラートサーバーのWebhookURL>
PCLOUD_ACCESS_TOKEN=<pCloudのOAuthアクセストークン>
PCLOUD_API_HOST=api.pcloud.com
```

- Discord Webhook URL は、ユーザーに確認する（アラート用サーバー）。
- pCloud のアクセストークンは、`rclone authorize pcloud` で取得できる（ブラウザでOAuth認可）。

### 3. launchd の設定（起動時実行）

`~/Library/LaunchAgents/com.user.update-twitter.plist` を作成：

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.user.update-twitter</string>
    <key>ProgramArguments</key>
    <array>
        <string>/bin/bash</string>
        <string>/絶対パス/twitter-archive-viewer/grok_scraper/update_local.sh</string>
    </array>
    <key>RunAtLoad</key>
    <true/>
    <key>StandardOutPath</key>
    <string>/tmp/twitter-update-launchd.log</string>
    <key>StandardErrorPath</key>
    <string>/tmp/twitter-update-launchd.log</string>
</dict>
</plist>
```

登録：

```bash
launchctl load ~/Library/LaunchAgents/com.user.update-twitter.plist
```

**重要**: `StartCalendarInterval`（毎日定刻）は使わない。`RunAtLoad`（起動時）のみ。

### 4. 実行スクリプトの確認

`grok_scraper/update_local.sh` が、以下を行うことを確認する：

1. いいね・ツイートのスクレイピング（`likes_scraper.py` / `tweets_scraper.py`）
2. 画像・アイコンの取得（`fetch_images.py`）
3. pCloud へのバックアップ（`backup_media.py`）
4. git commit & push
5. Discord へ成否を通知（`notify.py`）

### 5. 検証

- 手動で `update_local.sh` を実行し、スクレイピング→バックアップ→通知まで動くことを確認する。
- launchd の `RunAtLoad` で、PC再起動時（ログイン時）に自動実行されることを確認する。

## 注意事項

- 秘密情報（Discord Webhook、pCloud トークン、Twitter Cookie）は `.env` にのみ保存し、ログ・コミットに出さない。
- スクレイピングに必要な X のログイン Cookie（auth_token / ct0）は、ブラウザにログイン済みであることが前提。ローカルでは `browser_cookie3` が自動取得する。
- `sudo` が必要な操作があれば、ユーザーに実行してもらう（パスワードは扱わない）。
