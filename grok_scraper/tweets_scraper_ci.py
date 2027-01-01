#!/usr/bin/env python3
"""
GitHub Actions 用のツイートスクレイピング（@e_s_d_f プロフィール）

x.com/e_s_d_f のプロフィールページをスクロールし、ツイートを収集して
viewer_data.json に新規分を追記する。

環境変数:
  TWITTER_AUTH_TOKEN / TWITTER_CT0 / TWITTER_TWID : X のログインCookie（任意）
"""

import os
import re
import sys
import json
import time
import datetime
try:
    from patchright.sync_api import sync_playwright
except ImportError:
    from playwright.sync_api import sync_playwright

USERNAME = "e_s_d_f"
OUTPUT_FILE = "../viewer_data.json"
MAX_SCROLL = 120
SCROLL_WAIT_MS = 2500


def id_to_date(tid):
    ms = (tid >> 22) + 1288834974657
    dt = datetime.datetime.fromtimestamp(ms / 1000, datetime.timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%S.000Z")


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
    return cookies


def extract_tweets(page):
    return page.evaluate("""() => {
        const results = [];
        document.querySelectorAll('article').forEach(art => {
            let url = '';
            const links = art.querySelectorAll('a[href*="/status/"]');
            links.forEach(a => {
                const m = a.getAttribute('href').match(/(\\/\\w+\\/status\\/\\d+)/);
                if (m && !url) url = 'https://x.com' + m[1];
            });
            if (!url) return;
            const lines = (art.innerText || '').split('\\n').map(s => s.trim()).filter(s => s);
            // 先頭の「固定」「haru_ca」「@e_s_d_f」「日時」を除去
            let start = 0;
            while (start < lines.length && (lines[start] === '固定' || lines[start] === 'haru_ca' || lines[start].startsWith('@'))) start += 1;
            // 日時行を除去
            if (start < lines.length && /^\\d|^[0-9]{4}年|時間|分|秒|日|昨日|月|年/.test(lines[start])) start += 1;
            let end = lines.length;
            while (end > start && /^[\\d.,万]+$/.test(lines[end-1])) end -= 1;
            const text = lines.slice(start, end).join(' ');
            const images = [];
            art.querySelectorAll('img').forEach(i => {
                const src = i.getAttribute('src') || '';
                if (/pbs\\.twimg\\.com\\/(media|ext_tw_video_thumb|amplify_video_thumb|tweet_video_thumb)\\//.test(src)) {
                    images.push(src);
                }
            });
            results.push({ text, url, images });
        });
        return results;
    }""")


def main():
    cookies = get_cookies()
    seen_urls = set()
    new_tweets = []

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
        if cookies:
            context.add_cookies(cookies)
        page = context.new_page()
        # stealth: navigator.webdriver を隠す
        page.add_init_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
        page.goto(f"https://x.com/{USERNAME}", wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(8000)
        # ツイート（article）要素の出現を待つ
        try:
            page.wait_for_selector('article', timeout=20000)
            page.wait_for_timeout(3000)
        except Exception:
            pass
        print(f"プロフィールを開きました: https://x.com/{USERNAME}", flush=True)
        print(f"  article数: {page.locator('article').count()}", flush=True)

        consecutive_zero = 0
        for i in range(MAX_SCROLL):
            tweets = extract_tweets(page)
            new = 0
            for t in tweets:
                if t["url"] and t["url"] not in seen_urls:
                    seen_urls.add(t["url"])
                    new_tweets.append(t)
                    new += 1
            print(f"  スクロール{i+1}: 取得{len(new_tweets)}件 (+{new}件)", flush=True)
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

    # 既存データとマージ
    try:
        with open(OUTPUT_FILE, encoding="utf-8") as f:
            existing = json.load(f)
    except Exception:
        existing = []
    existing_urls = {t.get("original_url", "").replace("twitter.com", "x.com") for t in existing}

    added = 0
    for t in new_tweets:
        url = t["url"].replace("twitter.com", "x.com")
        if url in existing_urls:
            continue
        m = re.search(r"/status/(\d+)", url)
        tid = int(m.group(1)) if m else 0
        existing.insert(0, {
            "date": id_to_date(tid) if tid else "",
            "text": t["text"],
            "images": t["images"],
            "original_url": url,
            "status": "success",
        })
        added += 1

    json.dump(existing, open(OUTPUT_FILE, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"\n完了: 新規 {added}件 追加 / 総件数 {len(existing)}件", flush=True)


if __name__ == "__main__":
    main()
