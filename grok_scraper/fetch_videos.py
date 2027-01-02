#!/usr/bin/env python3
"""
いいねしたツイートの動画情報（サムネイル・再生時間・mp4 URL）を fxtwitter API で取得し、
likes_data.json の videos に保存する。

- 動画付きツイートのみ videos に要素を入れる（無いツイートは []）
- 5分（300秒）以内の動画は後で backup_videos.py が pCloud にバックアップする
- 並列処理（16並列）で高速化
- 進捗を定期的に保存（中断しても途中から再開可能）

使い方:
  python fetch_videos.py                    # 未取得のもの
  python fetch_videos.py --workers 16
  python fetch_videos.py --redo             # 全件取り直し
  python fetch_videos.py --limit 100        # 最大100件
"""

import re
import sys
import json
import time
import urllib.request
import urllib.error
from concurrent.futures import ThreadPoolExecutor, as_completed

LIKES_FILE = "../likes_data.json"
USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)"
VIDEO_MAX_SECONDS = 300  # 5分


def extract_videos(status):
    """fxtwitter の status から動画情報を抽出"""
    media = status.get("media") or {}
    raw = media.get("videos") or []
    out = []
    for v in raw:
        url = v.get("url") or ""
        variants = [f for f in (v.get("formats") or []) if f.get("container") == "mp4" and f.get("url")]
        if variants:
            best = max(variants, key=lambda f: f.get("bitrate") or 0)
            url = best.get("url") or url
        out.append({
            "url": url,
            "thumbnail": v.get("thumbnail_url") or "",
            "duration": v.get("duration"),
            "width": v.get("width"),
            "height": v.get("height"),
            "type": v.get("type") or "video",
        })
    return out


def fetch_video_data(tweet_id):
    """ツイートIDから動画情報を取得。戻り値: (videos, author_id) または None"""
    url = f"https://api.fxtwitter.com/2/status/{tweet_id}"
    for attempt in range(3):
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                d = json.loads(resp.read())
            status = d.get("status", d)
            author = status.get("author") or {}
            return extract_videos(status), author.get("id", "")
        except urllib.error.HTTPError as e:
            if e.code == 429:
                time.sleep(2 * (attempt + 1))
                continue
            return None  # 404/401 など取得不可
        except Exception:
            time.sleep(1)
            continue
    return None


def main():
    limit = None
    workers = 16
    redo = "--redo" in sys.argv
    if "--limit" in sys.argv:
        limit = int(sys.argv[sys.argv.index("--limit") + 1])
    if "--workers" in sys.argv:
        workers = int(sys.argv[sys.argv.index("--workers") + 1])

    data = json.load(open(LIKES_FILE, encoding="utf-8"))

    targets = []
    for t in data:
        m = re.search(r"/status/(\d+)", t.get("url", ""))
        if not m:
            continue
        if not t.get("author_screen_name") and not redo:
            continue  # 削除済み・非公開は取得不可と分かっているのでスキップ
        if not redo and t.get("videos_fetched"):
            continue  # APIでの動画情報取得済み（DOM取得のみの項目は対象に残す）
        targets.append((t, m.group(1)))
    if limit:
        targets = targets[:limit]

    print(f"対象: {len(targets)}件（動画情報未取得）/ 並列数: {workers} / 上限 {VIDEO_MAX_SECONDS}秒", flush=True)

    done = 0
    ok = 0
    with_videos = 0
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futures = {ex.submit(fetch_video_data, tid): t for t, tid in targets}
        for f in as_completed(futures):
            t = futures[f]
            result = f.result()
            if result is not None:
                videos, author_id = result
                if videos or not t.get("videos"):
                    t["videos"] = videos
                    t["has_video"] = bool(videos)
                t["videos_fetched"] = True
                if author_id and not t.get("author_id"):
                    t["author_id"] = author_id
                ok += 1
                if videos:
                    with_videos += 1
            done += 1
            if done % 200 == 0:
                print(f"  進捗: {done}/{len(targets)}（動画あり: {with_videos}件 / 成功: {ok}件）", flush=True)
                json.dump(data, open(LIKES_FILE, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

    json.dump(data, open(LIKES_FILE, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"\n完了: {done}件処理 / 動画あり {with_videos}件 / 成功 {ok}件", flush=True)

    import subprocess
    try:
        subprocess.run(
            ["python3", "notify.py", "--success",
             f"動画情報の取得が完了しました。{done}件処理 / 動画あり {with_videos}件"],
            capture_output=True, timeout=30,
        )
    except Exception:
        pass


if __name__ == "__main__":
    main()
