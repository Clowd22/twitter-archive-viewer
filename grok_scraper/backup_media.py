#!/usr/bin/env python3
"""
画像・アイコンを pCloud の Public Folder にバックアップするスクリプト（高速版）。

- likes_data.json の各ツイートの images（画像URL）と author_avatar（アイコンURL）を
  並列ダウンロードしてローカルに一時保存
- バッチ単位で rclone により一括アップロード（1ファイルごとの rclone 起動を廃止）
- アップロード済みのファイルはダイレクトリンク（filedn.com）に置換
- 再実行可能（filedn.com に置換済みのものはスキップ、pCloud に既にあるファイルもスキップ）

使い方:
  python backup_media.py                 # 全件
  python backup_media.py --limit 100     # 最大100ファイルだけ
  python backup_media.py --batch-size 500 --workers 16
"""

import os
import re
import sys
import json
import time
import shutil
import hashlib
import tempfile
import subprocess
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

LIKES_FILE = "../likes_data.json"
PCLOUD_PUBLIC_DIR = "Public Folder/media"  # pCloud 内のバックアップ先
FILEDN_BASE = "https://filedn.com/ljwMqlYTJoJJfOpvUNq964V"
USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)"


def media_filename(url, prefix=""):
    """URLから一意なファイル名を生成"""
    lower = url.lower()
    ext = ".jpg"
    m = re.search(r"[?&]format=([a-z0-9]+)", lower)
    if m:
        ext = "." + m.group(1)
    elif ".png" in lower:
        ext = ".png"
    elif ".gif" in lower:
        ext = ".gif"
    elif ".webp" in lower:
        ext = ".webp"
    elif ".mp4" in lower:
        ext = ".mp4"
    h = hashlib.md5(url.encode()).hexdigest()[:16]
    return f"{prefix}{h}{ext}"


def download_to(url, path):
    """URLから画像をダウンロードして path に保存。成功ならバイト数、失敗なら 0"""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=30) as resp:
            if resp.status == 200:
                data = resp.read()
                with open(path, "wb") as f:
                    f.write(data)
                return len(data)
    except Exception:
        pass
    return 0


def collect_urls(data):
    """未バックアップのURLとファイル名の対応を集める"""
    mapping = {}
    for t in data:
        for u in t.get("images", []):
            if u and "filedn.com" not in u and u not in mapping:
                mapping[u] = media_filename(u)
        av = t.get("author_avatar", "")
        if av and "filedn.com" not in av and av not in mapping:
            mapping[av] = media_filename(av, "avatar_")
    return mapping


def apply_urls(data, done_map):
    """done_map（元URL → ファイル名）を使って likes_data.json のURLを置換"""
    for t in data:
        if t.get("images"):
            t["images"] = [
                f"{FILEDN_BASE}/media/{done_map[u]}" if u in done_map else u
                for u in t["images"]
            ]
        av = t.get("author_avatar", "")
        if av in done_map:
            t["author_avatar"] = f"{FILEDN_BASE}/media/{done_map[av]}"


def upload_batch(staging_dir):
    """staging_dir の内容を rclone で pCloud に一括アップロード"""
    cmd = [
        "rclone", "move", staging_dir, f"pcloud:{PCLOUD_PUBLIC_DIR}/",
        "--transfers", "16", "--checkers", "16",
        "--ignore-existing",
        "--retries", "3",
    ]
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=1800)
        if r.returncode != 0:
            print("  rclone警告:", r.stderr.decode(errors="ignore")[-300:], flush=True)
        return r.returncode == 0
    except Exception as e:
        print("  rclone例外:", e, flush=True)
        return False


def main():
    limit = None
    batch_size = 1000
    workers = 16
    if "--limit" in sys.argv:
        limit = int(sys.argv[sys.argv.index("--limit") + 1])
    if "--batch-size" in sys.argv:
        batch_size = int(sys.argv[sys.argv.index("--batch-size") + 1])
    if "--workers" in sys.argv:
        workers = int(sys.argv[sys.argv.index("--workers") + 1])

    data = json.load(open(LIKES_FILE, encoding="utf-8"))
    mapping = collect_urls(data)
    items = list(mapping.items())
    if limit:
        items = items[:limit]

    print(f"対象: {len(items)}件（未バックアップの画像・アイコン）/ バッチ {batch_size} / 並列 {workers}", flush=True)

    total_done = 0
    total_failed = 0
    started = time.time()

    for b_start in range(0, len(items), batch_size):
        batch = items[b_start:b_start + batch_size]
        staging = tempfile.mkdtemp(prefix="media_batch_")
        done_map = {}

        def work(item):
            url, fname = item
            path = os.path.join(staging, fname)
            size = download_to(url, path)
            return url, fname, size

        with ThreadPoolExecutor(max_workers=workers) as ex:
            futures = [ex.submit(work, it) for it in batch]
            for f in as_completed(futures):
                url, fname, size = f.result()
                if size > 0:
                    done_map[url] = fname

        downloaded = len(done_map)
        ok = upload_batch(staging) if downloaded else True
        # アップロード後に残っているローカルファイルを掃除
        shutil.rmtree(staging, ignore_errors=True)

        if ok:
            apply_urls(data, done_map)
            total_done += downloaded
            total_failed += (len(batch) - downloaded)
        else:
            print("  バッチのアップロードに失敗（次バッチへ継続）", flush=True)

        json.dump(data, open(LIKES_FILE, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        elapsed = time.time() - started
        rate = total_done / elapsed if elapsed > 0 else 0
        print(f"  進捗: {b_start + len(batch)}/{len(items)}（DL成功 {total_done} / 失敗 {total_failed} / {rate:.1f}件/秒）", flush=True)

    print(f"\n完了: DL成功 {total_done} / 失敗 {total_failed}", flush=True)

    # Discord に完了通知
    try:
        subprocess.run(
            ["python3", "notify.py", "--success",
             f"pCloud バックアップが完了しました。DL成功 {total_done}件 / 失敗 {total_failed}件"],
            capture_output=True, timeout=30,
        )
    except Exception:
        pass


if __name__ == "__main__":
    main()
