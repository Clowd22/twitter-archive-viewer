#!/usr/bin/env python3
"""
@e_s_d_f 過去ツイート収集スクリプト（期間指定版）

Grok の x_search + web_search で、期間を分割して検索し、
取得したツイートURL・本文を pool.json にプールする。

【ポイント】
- 期間は「プロンプトで明示」＋「from_date/to_date パラメータ」を併用
  （from_date だけではモデルが期間を無視して最近の投稿を返すため）
- 一度検索した期間は searched に記録し、再実行時はスキップ
- 既存 viewer_data.json のURL、プール済みURLは重複排除

【使い方】
  python collect.py --dry-run    # 検索予定だけ表示
  python collect.py              # 実際に検索（未検索の期間だけ）
  python collect.py --limit N    # 最大N回だけ検索
"""

import os
import re
import sys
import time
import json

try:
    from openai import OpenAI
except ImportError:
    print("[エラー] openai ライブラリが必要です。 pip install openai")
    sys.exit(1)

BASE_URL = "https://api.x.ai/v1"
MODEL = os.getenv("XAI_MODEL", "grok-4.7")
ACCOUNT = "e_s_d_f"

# 重点取得期間（2022年は四半期、2023年前半は月ごと）
PERIODS = [
    ("2022-01-01", "2022-03-31"),
    ("2022-04-01", "2022-06-30"),
    ("2022-07-01", "2022-09-30"),
    ("2022-10-01", "2022-12-31"),
    ("2023-01-01", "2023-01-31"),
    ("2023-02-01", "2023-02-28"),
    ("2023-03-01", "2023-03-31"),
    ("2023-04-01", "2023-04-30"),
    ("2023-05-01", "2023-05-31"),
    ("2023-06-01", "2023-06-30"),
]

POOL_FILE = "pool.json"
VIEWER_DATA = "../viewer_data.json"


def get_client():
    api_key = os.getenv("XAI_API_KEY")
    if not api_key:
        print("[エラー] XAI_API_KEY が設定されていません。")
        print('  source .env  または  export XAI_API_KEY="xai-..."')
        sys.exit(1)
    return OpenAI(api_key=api_key, base_url=BASE_URL)


def load_existing_urls():
    """既存 viewer_data.json のツイートURLを取得（重複排除用）"""
    urls = set()
    try:
        with open(VIEWER_DATA, encoding="utf-8") as f:
            data = json.load(f)
        for t in data:
            u = t.get("original_url", "")
            if u:
                urls.add(u.replace("twitter.com", "x.com"))
    except Exception as e:
        print(f"  [警告] 既存データ読み込みスキップ: {e}")
    return urls


def load_pool():
    try:
        with open(POOL_FILE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {"tweets": [], "searched": []}


def save_pool(pool):
    with open(POOL_FILE, "w", encoding="utf-8") as f:
        json.dump(pool, f, ensure_ascii=False, indent=2)


def extract_urls(text):
    """回答本文からツイートURLを抽出"""
    return set(re.findall(r"https://x\.com/e_s_d_f/status/\d+", text))


def search(client, start, end):
    prompt = (
        f"@e_s_d_f（haru_ca）が{start}から{end}の間に投稿したツイートを教えてください。"
        f"この期間外の投稿は含めないでください。各投稿の投稿日時とツイートURLと本文を記載してください。"
    )
    return client.responses.create(
        model=MODEL,
        input=prompt,
        tools=[
            {"type": "x_search", "allowed_x_handles": [ACCOUNT], "from_date": start, "to_date": end},
            {"type": "web_search"},
        ],
    )


def main():
    dry_run = "--dry-run" in sys.argv
    limit = None
    if "--limit" in sys.argv:
        try:
            limit = int(sys.argv[sys.argv.index("--limit") + 1])
        except (IndexError, ValueError):
            limit = None
    client = None if dry_run else get_client()

    existing = load_existing_urls()
    pool = load_pool()
    pooled_urls = {u for t in pool["tweets"] for u in (t.get("urls") or [])}
    searched = set(pool.get("searched", []))

    print(f"期間分割数: {len(PERIODS)}")
    print(f"既存データURL数: {len(existing)}")
    print(f"プール済みURL数: {len(pooled_urls)}")
    print(f"検索済み期間: {len(searched)}\n")

    total_new = 0
    run_count = 0
    for start, end in PERIODS:
        if limit is not None and run_count >= limit:
            print(f"\n[停止] 指定回数 {limit} 回に到達しました。")
            break
        key = f"{start}|{end}"
        if key in searched:
            print(f"[スキップ] {start}〜{end}（検索済み）")
            continue
        if dry_run:
            print(f"[予定] {start}〜{end}")
            continue
        print(f"[検索] {start}〜{end} ...", flush=True)
        run_count += 1
        try:
            resp = search(client, start, end)
            text = resp.output_text or ""
            urls = extract_urls(text)
            new_urls = sorted(urls - existing - pooled_urls)
            total_new += len(new_urls)

            pool["tweets"].append({
                "period": f"{start}〜{end}",
                "answer": text,
                "urls": new_urls,
                "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
            })
            pool["searched"].append(key)
            save_pool(pool)

            print(f"  → 取得URL: {len(urls)}件 / 新規: {len(new_urls)}件")
            print(f"  → 使用量: input={resp.usage.input_tokens} output={resp.usage.output_tokens}")
        except Exception as e:
            print(f"  → エラー: {e}")
        time.sleep(1)

    print(f"\n完了。新規取得URL合計: {total_new}件 / 実行回数: {run_count}回")
    print(f"プール保存先: {POOL_FILE}")


if __name__ == "__main__":
    main()
