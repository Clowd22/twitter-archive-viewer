#!/usr/bin/env python3
"""
Xアーカイブの like.js を、likes_data.json 形式に変換する。

like.js: window.YTD.like.part0 = [ { "like": { tweetId, fullText, expandedUrl } } ]
likes_data.json: [ { text, url, date, images, has_video } ]
"""

import os
import re
import json
import datetime
import sys

ARCHIVE_DATA = sys.argv[1] if len(sys.argv) > 1 else None
OUTPUT_FILE = "../likes_data.json"


def id_to_date(tid):
    ms = (tid >> 22) + 1288834974657
    dt = datetime.datetime.fromtimestamp(ms / 1000, datetime.timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%S.000Z")


def main():
    if not ARCHIVE_DATA:
        print("使い方: python convert_like_js.py <アーカイブのdataディレクトリ>")
        sys.exit(1)

    like_js = os.path.join(ARCHIVE_DATA, "like.js")
    with open(like_js, encoding="utf-8") as f:
        content = f.read()

    prefix = "window.YTD.like.part0 = "
    idx = content.index(prefix)
    json_str = content[idx + len(prefix):].rstrip().rstrip(";")
    likes = json.loads(json_str)

    print(f"いいね総数: {len(likes)}件", flush=True)

    # 変換
    tweets = []
    for l in likes:
        like = l["like"]
        url = like.get("expandedUrl", "").replace("twitter.com", "x.com")
        tid = like.get("tweetId", "0")
        date = id_to_date(int(tid)) if tid.isdigit() else ""
        tweets.append({
            "text": like.get("fullText", ""),
            "url": url,
            "date": date,
            "images": [],
            "has_video": False,
        })

    # 日付順（新しい順）にソート
    tweets.sort(key=lambda t: t.get("date", ""), reverse=True)

    json.dump(tweets, open(OUTPUT_FILE, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"変換完了: {len(tweets)}件 を {OUTPUT_FILE} に保存", flush=True)


if __name__ == "__main__":
    main()
