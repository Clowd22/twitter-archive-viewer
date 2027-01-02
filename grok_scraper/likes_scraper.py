#!/usr/bin/env python3
"""
自分の「いいね」欄をスクレイピングして JSON に保存するスクリプト。

Playwright + Cookie 注入で x.com/{username}/likes をスクロールし、
いいねしたツイート（本文・URL・日時）を収集する。

使い方:
  python likes_scraper.py --username Clowds_728 --limit 100
  python likes_scraper.py --username Clowds_728 --max-scroll 50
"""

import browser_cookie3
import os
import re
import json
import sys
import time
try:
    from patchright.sync_api import sync_playwright
except ImportError:
    from playwright.sync_api import sync_playwright

USERNAME = "Clowds_728"
OUTPUT_FILE = "../likes_data.json"
SCROLL_WAIT_MS = 2500  # スクロール後の読み込み待ち
MAX_SCROLL = 300       # 最大スクロール回数（1回約10-20件）


from dom_extract import extract_tweets, merge_tweets


def main():
    args = sys.argv[1:]
    username = USERNAME
    if "--username" in args:
        username = args[args.index("--username") + 1]
    max_scroll = MAX_SCROLL
    if "--max-scroll" in args:
        max_scroll = int(args[args.index("--max-scroll") + 1])

    # Cookie 抽出（env の TWITTER_AUTH_TOKEN/CT0/TWID 優先、browser_cookie3 はフォールバック）
    cookies = []
    _auth = os.environ.get("TWITTER_AUTH_TOKEN", "")
    _ct0 = os.environ.get("TWITTER_CT0", "")
    _twid = os.environ.get("TWITTER_TWID", "")
    if _auth or _ct0:
        if _auth:
            cookies.append({"name": "auth_token", "value": _auth, "domain": ".x.com", "path": "/"})
        if _ct0:
            cookies.append({"name": "ct0", "value": _ct0, "domain": ".x.com", "path": "/"})
        if _twid:
            cookies.append({"name": "twid", "value": _twid, "domain": ".x.com", "path": "/"})
    else:
        cj = browser_cookie3.chrome(domain_name='.x.com')
        cookies = [{'name': c.name, 'value': c.value, 'domain': c.domain, 'path': c.path or '/'} for c in cj]

    seen_urls = set()
    all_tweets = []

    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=False)
        context = browser.new_context(viewport={'width': 1280, 'height': 900})
        context.add_cookies(cookies)
        page = context.new_page()
        page.goto(f"https://x.com/{username}/likes", wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(5000)

        print(f"いいね欄を開きました: https://x.com/{username}/likes", flush=True)

        consecutive_zero = 0
        for i in range(max_scroll):
            # 現在のDOMから抽出
            tweets = extract_tweets(page)
            new = 0
            for t in tweets:
                if t["url"] and t["url"] not in seen_urls:
                    seen_urls.add(t["url"])
                    all_tweets.append(t)
                    new += 1
            print(f"  スクロール{i+1}: 取得{len(all_tweets)}件 (+{new}件)", flush=True)

            # スクロール限界（新規0件が10回続いたら停止）
            if new == 0:
                consecutive_zero += 1
            else:
                consecutive_zero = 0
            if consecutive_zero >= 10:
                print("スクロール限界に到達しました", flush=True)
                break

            # スクロールダウン
            page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            page.wait_for_timeout(SCROLL_WAIT_MS)

        browser.close()

    # 既存データとマージ（新規を先頭に追加、既存の欠けている情報はDOM情報で補完）
    merged = all_tweets
    try:
        with open(OUTPUT_FILE, encoding="utf-8") as f:
            existing = json.load(f)
        merged = merge_tweets(existing, all_tweets)
    except Exception:
        pass

    json.dump(merged, open(OUTPUT_FILE, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"\n完了: 合計 {len(merged)}件 を {OUTPUT_FILE} に保存")


if __name__ == "__main__":
    main()
