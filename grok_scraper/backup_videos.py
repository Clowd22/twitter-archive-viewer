#!/usr/bin/env python3
"""
動画（5分＝300秒以内）とサムネイルを pCloud の Public Folder にバックアップするスクリプト。

- likes_data.json の videos（fetch_videos.py が取得）を対象
- 5分（300秒）以内の動画: mp4本体 + サムネイル をダウンロードして pCloud へ
- 5分を超える動画: サムネイルのみバックアップ（本体は保存しない）
- 並列ダウンロード＋バッチ単位の rclone 一括アップロード
- アップロード後、URL を filedn.com のダイレクトリンクに置換
- 再実行可能（filedn.com に置換済みのものはスキップ）

使い方:
  python backup_videos.py
  python backup_videos.py --batch-size 40 --workers 4
  python backup_videos.py --limit 10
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
PCLOUD_PUBLIC_DIR = "Public Folder/media"
FILEDN_BASE = "https://filedn.com/ljwMqlYTJoJJfOpvUNq964V"
USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)"
VIDEO_MAX_SECONDS = 300  # 5分


def media_filename(url, prefix=""):
    """URLから一意なファイル名を生成"""
    lower = url.lower()
    ext = ".bin"
    m = re.search(r"[?&]format=([a-z0-9]+)", lower)
    if m:
        ext = "." + m.group(1)
    elif ".mp4" in lower:
        ext = ".mp4"
    elif ".jpg" in lower:
        ext = ".jpg"
    elif ".jpeg" in lower:
        ext = ".jpeg"
    elif ".png" in lower:
        ext = ".png"
    elif ".webp" in lower:
        ext = ".webp"
    elif ".gif" in lower:
        ext = ".gif"
    h = hashlib.md5(url.encode()).hexdigest()[:16]
    return f"{prefix}{h}{ext}"


def download_to(url, path):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=120) as resp:
            if resp.status == 200:
                data = resp.read()
                with open(path, "wb") as f:
                    f.write(data)
                return len(data)
    except Exception:
        pass
    return 0


def collect_tasks(data):
    """未バックアップの動画・サムネイルのタスクを集める: url -> (filename, kind)"""
    tasks = {}
    for t in data:
        for v in t.get("videos", []) or []:
            duration = v.get("duration") or 0
            within = duration and duration <= VIDEO_MAX_SECONDS
            if within:
                url = v.get("url") or ""
                if url and "filedn.com" not in url and url not in tasks:
                    tasks[url] = (media_filename(url), "video")
            thumb = v.get("thumbnail") or ""
            if thumb and "filedn.com" not in thumb and thumb not in tasks:
                tasks[thumb] = (media_filename(thumb, "thumb_"), "thumb")
    return tasks


def apply_urls(data, done_map):
    for t in data:
        for v in t.get("videos", []) or []:
            url = v.get("url") or ""
            if url in done_map:
                v["url"] = f"{FILEDN_BASE}/media/{done_map[url]}"
            thumb = v.get("thumbnail") or ""
            if thumb in done_map:
                v["thumbnail"] = f"{FILEDN_BASE}/media/{done_map[thumb]}"


def upload_batch(staging_dir, transfers=8):
    cmd = [
        "rclone", "move", staging_dir, f"pcloud:{PCLOUD_PUBLIC_DIR}/",
        "--transfers", str(transfers), "--checkers", "16",
        "--ignore-existing",
        "--retries", "3",
    ]
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=3600)
        if r.returncode != 0:
            print("  rclone警告:", r.stderr.decode(errors="ignore")[-300:], flush=True)
        return r.returncode == 0
    except Exception as e:
        print("  rclone例外:", e, flush=True)
        return False


def main():
    limit = None
    batch_size = 40
    workers = 4
    if "--limit" in sys.argv:
        limit = int(sys.argv[sys.argv.index("--limit") + 1])
    if "--batch-size" in sys.argv:
        batch_size = int(sys.argv[sys.argv.index("--batch-size") + 1])
    if "--workers" in sys.argv:
        workers = int(sys.argv[sys.argv.index("--workers") + 1])

    data = json.load(open(LIKES_FILE, encoding="utf-8"))
    tasks = collect_tasks(data)
    items = list(tasks.items())
    if limit:
        items = items[:limit]

    videos_n = sum(1 for _, (fn, kind) in items if kind == "video")
    thumbs_n = len(items) - videos_n
    print(f"対象: {len(items)}件（動画 {videos_n} / サムネイル {thumbs_n}）/ バッチ {batch_size} / 並列 {workers}", flush=True)

    total_done = 0
    total_failed = 0
    started = time.time()

    for b_start in range(0, len(items), batch_size):
        batch = items[b_start:b_start + batch_size]
        staging = tempfile.mkdtemp(prefix="video_batch_")
        done_map = {}

        def work(item):
            url, (fname, kind) = item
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
        print(f"  進捗: {b_start + len(batch)}/{len(items)}（DL成功 {total_done} / 失敗 {total_failed} / {rate:.2f}件/秒）", flush=True)

    print(f"\n完了: DL成功 {total_done} / 失敗 {total_failed}", flush=True)

    try:
        subprocess.run(
            ["python3", "notify.py", "--success",
             f"動画バックアップが完了しました。DL成功 {total_done}件 / 失敗 {total_failed}件"],
            capture_output=True, timeout=30,
        )
    except Exception:
        pass


if __name__ == "__main__":
    main()
