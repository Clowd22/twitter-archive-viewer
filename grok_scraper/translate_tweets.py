#!/usr/bin/env python3
"""
日本語以外のツイートを翻訳して、translated_text に保存する。

- fxtwitter API の翻訳機能（?lang=ja&translate=1）を使用
  → X の Grok 翻訳と同じものが取得できる（スラングにも比較的強い）
- 対象: 日本語以外のツイート（lang != "ja" または本文が日本語でないもの）
- 原文は保持し、翻訳は translated_text に併記
- 並列処理（5並列）で高速化

使い方:
  python translate_tweets.py              # 未翻訳の日本語以外を翻訳
  python translate_tweets.py --redo       # 翻訳済みも含めて全件翻訳し直す
  python translate_tweets.py --limit 50   # 最大50件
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


def is_japanese(text):
    """本文に日本語（ひらがな・カタカナ・漢字）が含まれるか"""
    return bool(re.search(r"[\u3040-\u30ff\u4e00-\u9fff]", text or ""))


def needs_translation(t):
    """翻訳が必要か（日本語以外の、取得可能な本文を持つもの）"""
    text = t.get("text", "")
    if not text:
        return False
    # 削除済み・非公開などで投稿者情報が取れていないツイートは翻訳不可
    if not t.get("author_screen_name"):
        return False
    lang = t.get("lang", "")
    if lang == "ja":
        return False
    # URL・メンション・ハッシュタグだけの本文は翻訳対象外
    stripped = re.sub(r"https?://\S+|@\w+|#\w+", "", text).strip()
    if not re.search(r"[^\W\d_]", stripped):
        return False
    if lang and lang != "ja":
        return True
    # lang 不明の場合は本文で判定
    return not is_japanese(text)


def translate_tweet(t):
    """fxtwitter API の Grok 翻訳で日本語に翻訳（失敗時は少し待ってリトライ）"""
    m = re.search(r"/status/(\d+)", t.get("url", ""))
    if not m:
        return None
    tid = m.group(1)
    url = f"https://api.fxtwitter.com/2/status/{tid}?lang=ja&translate=1"
    for attempt in range(3):
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                d = json.loads(resp.read())
            status = d.get("status", d)
            tr = status.get("translation")
            if tr and tr.get("text"):
                return tr["text"]
            return None  # 翻訳が存在しない（短いテキスト等）
        except urllib.error.HTTPError as e:
            if e.code == 429:
                time.sleep(3 * (attempt + 1))  # レート制限はバックオフしてリトライ
                continue
            return None
        except Exception:
            time.sleep(1)
            continue
    return None


def main():
    limit = None
    workers = 2
    redo = "--redo" in sys.argv
    if "--limit" in sys.argv:
        limit = int(sys.argv[sys.argv.index("--limit") + 1])
    if "--workers" in sys.argv:
        workers = int(sys.argv[sys.argv.index("--workers") + 1])

    data = json.load(open(LIKES_FILE, encoding="utf-8"))
    targets = [
        t for t in data
        if needs_translation(t)
        and t.get("translation_provider") != "grok"
        and (redo or not t.get("translated_text"))
    ]
    if limit:
        targets = targets[:limit]

    print(f"翻訳対象: {len(targets)}件（日本語以外のツイート）/ 並列数: {workers}", flush=True)

    done = 0
    translated = 0
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futures = {ex.submit(translate_tweet, t): t for t in targets}
        for f in as_completed(futures):
            t = futures[f]
            result = f.result()
            if result:
                t["translated_text"] = result
                t["translation_provider"] = "grok"
                translated += 1
            done += 1
            if done % 100 == 0:
                print(f"  進捗: {done}/{len(targets)}（翻訳成功: {translated}件）", flush=True)
                json.dump(data, open(LIKES_FILE, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

    json.dump(data, open(LIKES_FILE, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"\n完了: {done}件処理 / 翻訳成功 {translated}件", flush=True)

    # Discord に完了通知
    import subprocess
    try:
        subprocess.run(
            ["python3", "notify.py", "--success",
             f"日本語以外ツイートの翻訳が完了しました。{done}件処理 / 翻訳成功 {translated}件"],
            capture_output=True, timeout=30,
        )
    except Exception:
        pass


if __name__ == "__main__":
    main()
