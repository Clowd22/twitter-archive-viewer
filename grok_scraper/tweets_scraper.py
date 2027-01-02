#!/usr/bin/env python3
"""
ローカル実行用のツイートスクレイピング（@e_s_d_f プロフィール）

ユーザーの Chrome（ログイン済み）を使い、x.com/e_s_d_f をスクロール収集して
viewer_data.json に新規分を追記する。ローカルの住宅IPなので bot 判定されにくい。
"""

import re
import json
import datetime
import os
import browser_cookie3
try:
    from patchright.sync_api import sync_playwright
except ImportError:
    from playwright.sync_api import sync_playwright

USERNAME = "e_s_d_f"
OUTPUT_FILE = "../viewer_data.json"
MAX_SCROLL = 150
SCROLL_WAIT_MS = 2500


def id_to_date(tid):
    ms = (tid >> 22) + 1288834974657
    dt = datetime.datetime.fromtimestamp(ms / 1000, datetime.timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%S.000Z")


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
            let start = 0;
            while (start < lines.length && (lines[start] === '固定' || lines[start] === 'haru_ca' || lines[start].startsWith('@'))) start += 1;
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
    new_tweets = []

    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=False)
        context = browser.new_context(viewport={'width': 1280, 'height': 900})
        context.add_cookies(cookies)
        page = context.new_page()
        page.goto(f"https://x.com/{USERNAME}", wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(8000)
        try:
            page.wait_for_selector('article', timeout=20000)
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
