#!/usr/bin/env python3
"""
いいね画像を Cloudflare R2 にアップロードし、likes_data.json の画像URLを差し替える。

- pbs.twimg.com の画像URLから画像をダウンロード
- R2（S3互換）にアップロード
- likes_data.json の images を R2 公開URLに置き換え

使い方:
  python upload_media.py --limit 50   # 最大50枚まで
  python upload_media.py              # 全画像
"""

import os
import re
import sys
import json
import time
import hashlib
import requests
import boto3
from concurrent.futures import ThreadPoolExecutor, as_completed

LIKES_FILE = "../likes_data.json"
PUBLIC_URL = os.environ.get("R2_PUBLIC_URL", "https://pub-4d49649a60e1402a8dc7be14304907a1.r2.dev")


def get_s3():
    return boto3.client(
        "s3",
        endpoint_url=os.environ["R2_ENDPOINT"],
        aws_access_key_id=os.environ["R2_ACCESS_KEY_ID"],
        aws_secret_access_key=os.environ["R2_SECRET_ACCESS_KEY"],
        region_name="auto",
    )


def upload_one(s3, url, bucket):
    """1枚の画像をダウンロードしてR2にアップロードし、R2 URLを返す"""
    try:
        resp = requests.get(url, timeout=30, headers={"User-Agent": "Mozilla/5.0"})
        if resp.status_code != 200:
            return None
        data = resp.content
        # 拡張子を判定
        ext = ".jpg"
        if url.endswith(".png"):
            ext = ".png"
        elif url.endswith(".gif"):
            ext = ".gif"
        # ファイル名 = URLハッシュ + 拡張子
        key = hashlib.md5(url.encode()).hexdigest()[:16] + ext
        s3.put_object(Bucket=bucket, Key=key, Body=data, ContentType="image/jpeg")
        return f"{PUBLIC_URL}/{key}"
    except Exception:
        return None


def main():
    limit = None
    if "--limit" in sys.argv:
        limit = int(sys.argv[sys.argv.index("--limit") + 1])

    data = json.load(open(LIKES_FILE, encoding="utf-8"))
    s3 = get_s3()
    bucket = os.environ["R2_BUCKET"]

    # 全画像URLを収集（重複排除）
    all_urls = []
    for t in data:
        for u in t.get("images", []):
            if u.startswith("http") and u not in all_urls:
                all_urls.append(u)
    if limit:
        all_urls = all_urls[:limit]

    print(f"対象画像: {len(all_urls)}枚", flush=True)

    # アップロード（並列）
    url_map = {}
    done = 0
    with ThreadPoolExecutor(max_workers=5) as ex:
        futures = {ex.submit(upload_one, s3, u, bucket): u for u in all_urls}
        for f in as_completed(futures):
            u = futures[f]
            try:
                r2url = f.result()
                if r2url:
                    url_map[u] = r2url
            except Exception:
                pass
            done += 1
            if done % 20 == 0:
                print(f"  進捗: {done}/{len(all_urls)}", flush=True)

    # likes_data.json のURLを差し替え
    replaced = 0
    for t in data:
        new_images = [url_map.get(u, u) for u in t.get("images", [])]
        if new_images != t.get("images", []):
            replaced += 1
        t["images"] = new_images

    json.dump(data, open(LIKES_FILE, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"\n完了: {len(url_map)}枚アップロード / {replaced}件のツイートのURLを差し替え", flush=True)


if __name__ == "__main__":
    main()
