#!/bin/bash
# いいね・ツイートのローカル自動更新スクリプト（launchd から呼ばれる）
# エラー発生時は Discord Webhook に通知する

REPO="/Users/apple/python_lesson/twitter-archive-viewer"
LOG="/tmp/twitter-update-$(date +%Y%m%d-%H%M%S).log"

# パッケージが入っている venv の Python を明示指定
PYTHON="/Users/apple/python_lesson/AndControl/.venv/bin/python"

# 環境変数を読み込み（DISCORD_WEBHOOK_URL など）
set -a
source "$REPO/grok_scraper/.env" 2>/dev/null
set +a

cd "$REPO/grok_scraper" || exit 1

FAILED=0
FAILED_MSG=""

run_task() {
  local label="$1"
  local cmd="$2"
  echo "=== $label ===" >> "$LOG"
  $cmd >> "$LOG" 2>&1
  local code=$?
  echo "（終了コード: $code）" >> "$LOG"
  if [ $code -ne 0 ]; then
    FAILED=1
    FAILED_MSG="$FAILED_MSG\n- $label（終了コード $code）"
  fi
}

run_task "いいねスクレイピング" "$PYTHON likes_scraper.py --max-scroll 150"
run_task "ツイートスクレイピング" "$PYTHON tweets_scraper.py"
run_task "画像・投稿者・引用取得" "$PYTHON fetch_images.py --workers 10"
run_task "動画情報取得" "$PYTHON fetch_videos.py --workers 16"
run_task "翻訳（Grok）" "$PYTHON translate_tweets.py --workers 2"
run_task "pCloudメディアバックアップ" "$PYTHON backup_media.py --batch-size 1000 --workers 16"
run_task "pCloud動画バックアップ" "$PYTHON backup_videos.py --batch-size 40 --workers 4"
run_task "年別チャンク分割" "$PYTHON split_data.py"

cd "$REPO" || exit 1

# 変更があれば commit & push
git add likes_data.json viewer_data.json likes_chunks
if git diff --cached --quiet; then
  echo "変更なし" >> "$LOG"
else
  git commit -m "ローカルで自動更新 (launchd)" >> "$LOG" 2>&1
  git push >> "$LOG" 2>&1
  if [ $? -ne 0 ]; then
    FAILED=1
    FAILED_MSG="$FAILED_MSG\n- git push（失敗）"
  fi
fi

# Discord に通知
if [ "$FAILED" = "1" ]; then
  "$PYTHON" "$REPO/grok_scraper/notify.py" --error "ローカル定期実行でエラーが発生しました。$FAILED_MSG" "タスク実行エラー" >> "$LOG" 2>&1
  echo "エラー通知を送信しました" >> "$LOG"
else
  # 成功時は（オプション）簡易通知
  "$PYTHON" "$REPO/grok_scraper/notify.py" --success "ローカル定期実行が正常に完了しました。" "タスク実行完了" >> "$LOG" 2>&1
  echo "完了通知を送信しました" >> "$LOG"
fi

# 実行完了後、スリープに戻す
sleep 5
pmset sleepnow >> "$LOG" 2>&1
