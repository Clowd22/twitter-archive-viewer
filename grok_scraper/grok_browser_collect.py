#!/usr/bin/env python3
"""
ブラウザ版 Grok 自動化スクリプト（無料・API課金なし）

X の無料 Grok（x.com/i/grok）を Playwright で操作し、
@e_s_d_f の過去ツイートを期間ごとに細かく検索して pool.json にプールする。

【特徴】
- APIクレジットを消費しない（Xの無料Grokを使用）
- 期間を月ごとに細かく分割し、ちりつも的に取得
- ワード検索にも対応（--word で1ワードずつ、または keywords.txt 併用）
- 既存・プール済みURLは重複排除、検索済み期間はスキップ

【使い方】
  python grok_browser_collect.py --dry-run   # 質問予定だけ表示
  python grok_browser_collect.py             # 期間検索を実行
  python grok_browser_collect.py --limit N   # 最大N回
"""

import browser_cookie3
import re
import json
import time
import sys
import datetime
from playwright.sync_api import sync_playwright

ACCOUNT = "e_s_d_f"
POOL_FILE = "pool.json"
VIEWER_DATA = "../viewer_data.json"
ANSWER_WAIT_SEC = 90  # 1質問あたりの回答待ち時間（秒）


def gen_periods():
    """月ごとの期間リスト（2021-01 〜 2023-06）"""
    periods = []
    for y, m_start, m_end in [(2021, 1, 12), (2022, 1, 12), (2023, 1, 6)]:
        for m in range(m_start, m_end + 1):
            start = datetime.date(y, m, 1)
            if m == 12:
                end = datetime.date(y, m, 31)
            else:
                end = datetime.date(y, m + 1, 1) - datetime.timedelta(days=1)
            periods.append((start.isoformat(), end.isoformat()))
    return periods


def load_keywords():
    try:
        with open("keywords.txt", encoding="utf-8") as f:
            return [l.strip() for l in f if l.strip() and not l.startswith("#")]
    except Exception:
        return []


def load_existing_urls():
    urls = set()
    try:
        with open(VIEWER_DATA, encoding="utf-8") as f:
            data = json.load(f)
        for t in data:
            u = t.get("original_url", "")
            if u:
                urls.add(u.replace("twitter.com", "x.com"))
    except Exception:
        pass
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
    return set(re.findall(r"https://x\.com/e_s_d_f/status/\d+", text))


def make_question(period, keyword=None):
    start, end = period
    if keyword:
        return (
            f"@e_s_d_f（haru_ca）が{start}から{end}の間に投稿した、"
            f"「{keyword}」を含むツイートを教えてください。各投稿の投稿日時とツイートURLと本文を記載してください。"
        )
    return (
        f"@e_s_d_f（haru_ca）が{start}から{end}の間に投稿したツイートを教えてください。"
        f"各投稿の投稿日時とツイートURLと本文を記載してください。"
    )


def wait_for_answer(page):
    """回答が完了するまで待つ。停止ボタンが消えるのを検知する"""
    for _ in range(ANSWER_WAIT_SEC // 5):
        page.wait_for_timeout(5000)
        try:
            stop = page.locator('[aria-label="Stop"], [data-testid="stopButton"]').count()
        except Exception:
            stop = 0
        # 送信直後は入力欄が空になり、生成が始まる。生成終了で停止ボタンが消える
        if stop == 0:
            # 生成中かどうか、入力欄の状態で判定（簡易）
            pass


def main():
    dry_run = "--dry-run" in sys.argv
    limit = None
    if "--limit" in sys.argv:
        try:
            limit = int(sys.argv[sys.argv.index("--limit") + 1])
        except (IndexError, ValueError):
            limit = None
    use_word = "--word" in sys.argv

    periods = gen_periods()
    keywords = load_keywords()
    existing = load_existing_urls()
    pool = load_pool()
    pooled_urls = {u for t in pool["tweets"] for u in (t.get("urls") or [])}
    searched = set(pool.get("searched", []))

    # 質問リストを構築（期間 × ワード）
    questions = []
    if use_word and keywords:
        for kw in keywords:
            for p in periods:
                questions.append((p, kw))
    else:
        for p in periods:
            questions.append((p, None))

    print(f"期間数: {len(periods)} / ワード数: {len(keywords)}")
    print(f"質問総数: {len(questions)}")
    print(f"既存URL: {len(existing)} / プール済み: {len(pooled_urls)} / 検索済み: {len(searched)}\n")

    if dry_run:
        for p, kw in questions[:20]:
            print(f"[予定] {kw or '(期間のみ)'} {p[0]}〜{p[1]}")
        return

    # Cookie 抽出
    cj = browser_cookie3.chrome(domain_name='.x.com')
    cookies = [{'name': c.name, 'value': c.value, 'domain': c.domain, 'path': c.path or '/'} for c in cj]

    total_new = 0
    run_count = 0
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=False)
        context = browser.new_context(viewport={'width': 1440, 'height': 900})
        context.add_cookies(cookies)
        page = context.new_page()
        page.goto("https://x.com/i/grok", wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(7000)

        for period, kw in questions:
            if limit is not None and run_count >= limit:
                print(f"\n[停止] {limit} 回に到達しました。")
                break
            start, end = period
            key = f"{kw or ''}|{start}|{end}"
            if key in searched:
                continue
            run_count += 1
            question = make_question(period, kw)
            print(f"[質問 {run_count}] {kw or '(期間のみ)'} {start}〜{end}", flush=True)

            box = page.locator('[contenteditable="true"]').first
            box.click()
            page.wait_for_timeout(400)
            page.keyboard.type(question, delay=8)
            page.wait_for_timeout(600)
            page.keyboard.press("Enter")
            page.wait_for_timeout(ANSWER_WAIT_SEC * 1000)

            txt = page.evaluate("document.body.innerText")
            urls = extract_urls(txt)
            new_urls = sorted(urls - existing - pooled_urls)
            total_new += len(new_urls)

            pool["tweets"].append({
                "period": f"{start}〜{end}",
                "keyword": kw,
                "answer": txt,
                "urls": new_urls,
                "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
            })
            pool["searched"].append(key)
            save_pool(pool)
            print(f"  → 取得URL: {len(urls)}件 / 新規: {len(new_urls)}件", flush=True)

            # 次の質問のために、新しい会話を開始（入力欄をクリア）
            time.sleep(2)

        browser.close()

    print(f"\n完了。新規取得URL合計: {total_new}件 / 実行回数: {run_count}回")


if __name__ == "__main__":
    main()
