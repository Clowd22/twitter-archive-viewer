#!/bin/bash
# いいね・ツイートのローカル自動更新スクリプト（launchd から呼ばれる）

REPO="/Users/apple/python_lesson/twitter-archive-viewer"
LOG="/tmp/twitter-update-$(date +%Y%m%d-%H%M%S).log"

cd "$REPO/grok_scraper" || exit 1

{
  echo "=== likes スクレイピング ==="
  python3 likes_scraper.py --max-scroll 150
  echo ""
  echo "=== tweets スクレイピング ==="
  python3 tweets_scraper.py
} >> "$LOG" 2>&1

cd "$REPO" || exit 1

# 変更があれば commit & push
git add likes_data.json viewer_data.json
if git diff --cached --quiet; then
  echo "変更なし" >> "$LOG"
else
  git commit -m "ローカルで自動更新 (launchd)" >> "$LOG" 2>&1
  git push >> "$LOG" 2>&1
fi
