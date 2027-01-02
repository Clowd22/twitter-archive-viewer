#!/usr/bin/env python3
"""
画像・アイコンを pCloud の Public Folder にバックアップするスクリプト。

- likes_data.json の各ツイートの images（画像URL）と author_avatar（アイコンURL）を、
  ダウンロードして pCloud の Public Folder にアップロード
- ダイレクトリンク（filedn.com）を likes_data.json に埋め込む
- rclone 経由でアップロード

使い方:
  python backup_media.py --limit 50   # 最大50件だけ
  python backup_media.py              # 全件を一括
  python backup_media.py --loop       # 逐次処理（fetch_images.py と並行運用向け）
"""

import os
import re
import sys
import json
import time
import hashlib
import subprocess
import tempfile
import urllib.request

LIKES_FILE = "../likes_data.json"
PCLOUD_PUBLIC_DIR = "Public Folder/media"  # pCloud 内のバックアップ先
FILEDN_BASE = "https://filedn.com/ljwMqlYTJoJJfOpvUNq964V"
USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)"


def download(url):
    """URLから画像をダウンロードして、バイト列を返す"""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=30) as resp:
            if resp.status == 200:
                return resp.read()
    except Exception:
        pass
    return None


def upload_to_pcloud(data, filename):
    """rclone 経由で pCloud の Public Folder にアップロードし、ダイレクトリンクを返す"""
    # 一時ファイルに保存（アップロード先と同じファイル名にする）
    tmp = os.path.join(tempfile.gettempdir(), filename)
    with open(tmp, "wb") as f:
        f.write(data)
    try:
        subprocess.run(
            ["rclone", "copy", tmp, f"pcloud:{PCLOUD_PUBLIC_DIR}/"],
            check=True, capture_output=True, timeout=120,
        )
        return f"{FILEDN_BASE}/media/{filename}"
    except Exception:
        return None
    finally:
        try:
            os.remove(tmp)
        except Exception:
            pass


def media_filename(url):
    """URLから、一意なファイル名を生成"""
    ext = ".jpg"
    if ".png" in url:
        ext = ".png"
    elif ".gif" in url:
        ext = ".gif"
    elif ".mp4" in url:
        ext = ".mp4"
    h = hashlib.md5(url.encode()).hexdigest()[:16]
    return f"{h}{ext}"


def process_one(t, uploaded_counter):
    """1ツイート分の画像・アイコンをバックアップする。アップロード件数を返す"""
    uploaded = 0
    # 画像をバックアップ
    new_images = []
    for u in t.get("images", []):
        if u and "filedn.com" not in u:
            data_bytes = download(u)
            if data_bytes:
                fname = media_filename(u)
                pub_url = upload_to_pcloud(data_bytes, fname)
                if pub_url:
                    new_images.append(pub_url)
                    uploaded += 1
                    continue
        new_images.append(u)
    t["images"] = new_images

    # アイコンをバックアップ
    avatar = t.get("author_avatar", "")
    if avatar and "filedn.com" not in avatar:
        data_bytes = download(avatar)
        if data_bytes:
            fname = "avatar_" + media_filename(avatar)
            pub_url = upload_to_pcloud(data_bytes, fname)
            if pub_url:
                t["author_avatar"] = pub_url
                uploaded += 1
    return uploaded


def collect_targets(data):
    """未バックアップの画像・アイコンを持つツイートを抽出"""
    targets = []
    for t in data:
        has_local_image = any(u and "filedn.com" not in u for u in t.get("images", []))
        has_local_avatar = t.get("author_avatar") and "filedn.com" not in t.get("author_avatar", "")
        if has_local_image or has_local_avatar:
            targets.append(t)
    return targets


def loop_mode():
    """逐次処理モード：取得済みの画像を、順次アップロードし続ける"""
    print("逐次処理モード開始（fetch_images.py と並行運用）", flush=True)
    idle_count = 0
    while True:
        data = json.load(open(LIKES_FILE, encoding="utf-8"))
        targets = collect_targets(data)
        if targets:
            idle_count = 0
            uploaded = 0
            for t in targets:
                uploaded += process_one(t, None)
            json.dump(data, open(LIKES_FILE, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
            if uploaded:
                print(f"  アップロード: {uploaded}件（未処理残り: {len(collect_targets(data))}件）", flush=True)
        else:
            idle_count += 1
            # fetch_images.py が動いていなければ、待機後に再チェック
            print(f"  アップロード対象なし（{idle_count}回目）", flush=True)
            time.sleep(30)
        time.sleep(3)


def main():
    if "--loop" in sys.argv:
        loop_mode()
        return

    limit = None
    if "--limit" in sys.argv:
        limit = int(sys.argv[sys.argv.index("--limit") + 1])

    data = json.load(open(LIKES_FILE, encoding="utf-8"))
    targets = collect_targets(data)
    if limit:
        targets = targets[:limit]

    print(f"対象: {len(targets)}件（画像・アイコンのバックアップ）", flush=True)

    done = 0
    uploaded = 0
    for t in targets:
        uploaded += process_one(t, None)
        done += 1
        if done % 20 == 0:
            print(f"  進捗: {done}/{len(targets)}（アップロード: {uploaded}件）", flush=True)
            json.dump(data, open(LIKES_FILE, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

    json.dump(data, open(LIKES_FILE, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"\n完了: {done}件処理 / アップロード {uploaded}件", flush=True)

    # Discord に完了通知
    try:
        subprocess.run(
            ["python3", "notify.py", "--success",
             f"pCloud バックアップが完了しました。{done}件処理 / アップロード {uploaded}件"],
            capture_output=True, timeout=30,
        )
    except Exception:
        pass


if __name__ == "__main__":
    main()
