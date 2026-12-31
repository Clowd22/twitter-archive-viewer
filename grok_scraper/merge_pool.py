#!/usr/bin/env python3
"""
pool.json の新規取得分を viewer_data.json に統合する。

- 既存 viewer_data.json に無いURLだけを追加
- 日時はツイートID（snowflake）から推測
- 本文は pool.json の回答本文から URL 周辺を抽出
"""

import os
import re
import json
import datetime

VIEWER_DATA = "../viewer_data.json"
POOL_FILE = "pool.json"


def id_to_date(tid):
    ms = (tid >> 22) + 1288834974657  # Twitter snowflake epoch
    dt = datetime.datetime.fromtimestamp(ms / 1000, datetime.timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%S.000Z")


def extract_text_near_url(answer, url):
    """回答本文から、URLの直後にある本文らしきテキストを抽出する"""
    idx = answer.find(url)
    if idx < 0:
        return ""
    after = answer[idx + len(url):]
    # URLの後の「本文:」や改行後から、次のURL or 見出しまでを本文とみなす
    # 「本文:」ラベルを探す
    m = re.search(r"本文[:：]\s*\n?\s*(.+?)(?=\n\s*(?:日時|URL|https://|@e_s_d_f|\d+\.\s|$))", after, re.DOTALL)
    if m:
        return m.group(1).strip()
    # ラベルが無い場合は、URL直後の行を取得
    lines = [l.strip() for l in after.splitlines() if l.strip()]
    if lines:
        return lines[0]
    return ""


def main():
    viewer = json.load(open(VIEWER_DATA, encoding="utf-8"))
    existing = {t.get("original_url", "").replace("twitter.com", "x.com") for t in viewer}
    pool = json.load(open(POOL_FILE, encoding="utf-8"))

    new_tweets = []
    seen = set(existing)
    for entry in pool.get("tweets", []):
        answer = entry.get("answer", "")
        for u in entry.get("urls", []):
            u = u.replace("twitter.com", "x.com")
            if u in seen:
                continue
            seen.add(u)
            m = re.search(r"/status/(\d+)", u)
            tid = int(m.group(1)) if m else 0
            date = id_to_date(tid) if tid else ""
            text = extract_text_near_url(answer, u)
            new_tweets.append({
                "date": date,
                "text": text,
                "images": [],
                "original_url": u,
                "status": "success",
            })

    viewer.extend(new_tweets)
    # 日付順（古い順）にソート
    viewer.sort(key=lambda t: t.get("date", ""))
    json.dump(viewer, open(VIEWER_DATA, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

    with_text = sum(1 for t in new_tweets if t["text"])
    print(f"統合完了: 新規 {len(new_tweets)}件 追加（本文抽出できたもの {with_text}件）")
    print(f"viewer_data.json 総件数: {len(viewer)}")


if __name__ == "__main__":
    main()
