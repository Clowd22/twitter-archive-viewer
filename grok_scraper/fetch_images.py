#!/usr/bin/env python3
"""
いいねしたツイートの画像URLを fxtwitter API で取得し、likes_data.json の images に埋め込む。

- fxtwitter API（無料・認証なし）で、ツイートIDから画像URLを取得
- pbs.twimg.com の直リンク（ホットリンク可能）を images に保存
- 並列処理（10並列）で高速化
- 進捗を定期的に保存（中断しても途中から再開可能）

使い方:
  python fetch_images.py --limit 100   # 最大100件だけ
  python fetch_images.py               # 全件
  python fetch_images.py --workers 20  # 並列数を指定（デフォルト10）
"""

import os
import re
import sys
import json
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

LIKES_FILE = "../likes_data.json"
USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)"


def fetch_tweet_data(tweet_id):
    """ツイートIDから、画像URL・投稿者情報・引用リツイート情報を取得"""
    url = f"https://api.fxtwitter.com/status/{tweet_id}"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            d = json.loads(resp.read())
        tweet = d.get("tweet", {})
        media = tweet.get("media", {})
        photos = media.get("photos", [])
        author = tweet.get("author", {})

        # 引用リツイート情報
        quote = tweet.get("quote")
        quote_data = None
        if quote:
            q_author = quote.get("author", {})
            q_media = quote.get("media", {})
            quote_data = {
                "author_name": q_author.get("name", ""),
                "author_screen_name": q_author.get("screen_name", ""),
                "author_avatar": q_author.get("avatar_url", ""),
                "text": quote.get("text", ""),
                "images": [p.get("url", "") for p in q_media.get("photos", []) if p.get("url")],
            }

        return {
            "images": [p.get("url", "") for p in photos if p.get("url")],
            "author_id": author.get("id", ""),
            "author_name": author.get("name", ""),
            "author_screen_name": author.get("screen_name", ""),
            "author_avatar": author.get("avatar_url", ""),
            "quote": quote_data,
            "lang": tweet.get("lang", ""),
        }
    except Exception:
        return None  # 取得失敗（削除済み等）


def main():
    limit = None
    workers = 10
    if "--limit" in sys.argv:
        limit = int(sys.argv[sys.argv.index("--limit") + 1])
    if "--workers" in sys.argv:
        workers = int(sys.argv[sys.argv.index("--workers") + 1])

    data = json.load(open(LIKES_FILE, encoding="utf-8"))

    # 投稿者情報・引用リツイート・言語情報が未取得のツイートを抽出
    targets = []
    for t in data:
        m = re.search(r"/status/(\d+)", t.get("url", ""))
        if m and (not t.get("author_screen_name") or "quote" not in t or "lang" not in t):
            targets.append((t, m.group(1)))
    if limit:
        targets = targets[:limit]

    print(f"対象: {len(targets)}件（投稿者情報・引用・言語未取得のもの）/ 並列数: {workers}", flush=True)

    done = 0
    has_image = 0
    has_quote = 0
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futures = {ex.submit(fetch_tweet_data, tid): (t, tid) for t, tid in targets}
        for f in as_completed(futures):
            t, tid = futures[f]
            result = f.result()
            if result:
                t["images"] = result["images"]
                t["author_id"] = result.get("author_id", "")
                t["author_name"] = result["author_name"]
                t["author_screen_name"] = result["author_screen_name"]
                t["author_avatar"] = result["author_avatar"]
                t["quote"] = result["quote"]
                t["lang"] = result["lang"]
                if result["images"]:
                    has_image += 1
                if result["quote"]:
                    has_quote += 1
            done += 1
            if done % 200 == 0:
                print(f"  進捗: {done}/{len(targets)}（画像あり: {has_image}件 / 引用: {has_quote}件）", flush=True)
                json.dump(data, open(LIKES_FILE, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

    json.dump(data, open(LIKES_FILE, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"\n完了: {done}件処理 / 画像あり {has_image}件 / 引用 {has_quote}件", flush=True)

    # Discord に完了通知
    import subprocess
    try:
        subprocess.run(
            ["python3", "notify.py", "--success",
             f"画像・投稿者情報・引用リツイートの取得が完了しました。{done}件処理 / 画像あり {has_image}件 / 引用 {has_quote}件"],
            capture_output=True, timeout=30,
        )
    except Exception:
        pass


if __name__ == "__main__":
    main()
