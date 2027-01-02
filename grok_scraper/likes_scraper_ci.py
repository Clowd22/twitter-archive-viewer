#!/usr/bin/env python3
"""
GitHub Actions 用のいいねスクレイピング（CI環境向け）

Cookie は環境変数（Secrets）から読み込み、Playwright の chromium（headless）で
x.com/{username}/likes をスクロール収集する。

環境変数:
  TWITTER_AUTH_TOKEN / TWITTER_CT0 / TWITTER_TWID : X のログインCookie
  TWITTER_USERNAME : 対象ユーザー名（デフォルト Clowds_728）
"""

import os
import re
import json
import sys
import time
try:
    from patchright.sync_api import sync_playwright
except ImportError:
    from playwright.sync_api import sync_playwright

from dom_extract import extract_tweets, merge_tweets

USERNAME = os.environ.get("TWITTER_USERNAME", "Clowds_728")
OUTPUT_FILE = "../likes_data.json"
MAX_SCROLL = 120  # スクロール限界（約640件）に達するのに十分な回数
SCROLL_WAIT_MS = 2500


def get_proxy():
    """WebShare 住宅プロキシ設定（環境変数から）"""
    host = os.environ.get("WEBSHARE_PROXY_HOST", "")
    port = os.environ.get("WEBSHARE_PROXY_PORT", "80")
    user = os.environ.get("WEBSHARE_PROXY_USER", "")
    pwd = os.environ.get("WEBSHARE_PROXY_PASS", "")
    if host and user:
        return {
            "server": f"http://{host}:{port}",
            "username": user,
            "password": pwd,
        }
    return None


def get_cookies():
    cookies = []
    auth = os.environ.get("TWITTER_AUTH_TOKEN", "")
    ct0 = os.environ.get("TWITTER_CT0", "")
    twid = os.environ.get("TWITTER_TWID", "")
    if auth:
        cookies.append({"name": "auth_token", "value": auth, "domain": ".x.com", "path": "/"})
    if ct0:
        cookies.append({"name": "ct0", "value": ct0, "domain": ".x.com", "path": "/"})
    if twid:
        cookies.append({"name": "twid", "value": twid, "domain": ".x.com", "path": "/"})
    if not cookies:
        print("[エラー] Cookie が設定されていません", flush=True)
        sys.exit(1)
    return cookies


def main():
    cookies = get_cookies()
    seen_urls = set()
    all_tweets = []

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        proxy = get_proxy()
        context = browser.new_context(
            viewport={"width": 1280, "height": 900},
            user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
            locale="ja-JP",
            timezone_id="Asia/Tokyo",
            proxy=proxy,
        )
        context.add_cookies(cookies)
        page = context.new_page()
        # stealth: navigator.webdriver を隠す
        page.add_init_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
        page.goto(f"https://x.com/{USERNAME}/likes", wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(8000)
        # ツイート（article）要素の出現を待つ
        try:
            page.wait_for_selector('article', timeout=20000)
            page.wait_for_timeout(3000)
        except Exception:
            pass
        print(f"いいね欄を開きました: https://x.com/{USERNAME}/likes", flush=True)
        print(f"  article数: {page.locator('article').count()}", flush=True)

        # ログイン状態を確認
        if "/login" in page.url or "i/flow/login" in page.url:
            print("[エラー] ログインに失敗しました（Cookie失効の可能性）", flush=True)
            browser.close()
            sys.exit(1)

        consecutive_zero = 0
        for i in range(MAX_SCROLL):
            tweets = extract_tweets(page)
            new = 0
            for t in tweets:
                if t["url"] and t["url"] not in seen_urls:
                    seen_urls.add(t["url"])
                    all_tweets.append(t)
                    new += 1
            print(f"  スクロール{i+1}: 取得{len(all_tweets)}件 (+{new}件)", flush=True)
            if new == 0:
                consecutive_zero += 1
            else:
                consecutive_zero = 0
            if consecutive_zero >= 10:
                print("スクロール限界に到達しました", flush=True)
                break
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
    print(f"\n完了: 合計 {len(merged)}件 を {OUTPUT_FILE} に保存", flush=True)


if __name__ == "__main__":
    main()
