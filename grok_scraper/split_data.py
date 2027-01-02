#!/usr/bin/env python3
"""
likes_data.json を年ごとに分割して、ビューアの初期表示を高速化する。

- likes_chunks/index.json: 年の一覧と件数
- likes_chunks/YYYY.json: 年ごとのツイート

使い方:
  python split_data.py
"""

import os
import json

LIKES_FILE = "../likes_data.json"
OUT_DIR = "../likes_chunks"


def main():
    data = json.load(open(LIKES_FILE, encoding="utf-8"))
    os.makedirs(OUT_DIR, exist_ok=True)

    years = {}
    for t in data:
        y = (t.get("date") or "unknown")[:4]
        years.setdefault(y, []).append(t)

    index = []
    for y in sorted(years.keys(), reverse=True):
        fname = f"{y}.json"
        with open(os.path.join(OUT_DIR, fname), "w", encoding="utf-8") as f:
            json.dump(years[y], f, ensure_ascii=False)
        index.append({"year": y, "file": fname, "count": len(years[y])})

    with open(os.path.join(OUT_DIR, "index.json"), "w", encoding="utf-8") as f:
        json.dump(index, f, ensure_ascii=False, indent=2)

    print(f"分割完了: {len(years)}年 / {len(data)}件")


if __name__ == "__main__":
    main()
