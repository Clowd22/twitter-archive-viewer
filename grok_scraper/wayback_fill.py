#!/usr/bin/env python3
"""
Wayback Machine のスナップショットから、not_found ツイートの本文を補完する。

og:description メタタグに含まれるツイート本文を抽出し、
viewer_data.json の not_found を success に更新する。
"""

import json
import re
import html
import time
import subprocess

VIEWER_DATA = "../viewer_data.json"
CDX_FILE = "/Users/apple/.local/share/opencode/tool-output/tool_2cb29fe43001a4cY7a2Zyb0x8b"
SLEEP_SEC = 6  # Wayback レート制限回避の待機


def load_wayback_map():
    """CDX 一覧から ツイートID → 最古のタイムスタンプ を取得"""
    text = open(CDX_FILE, encoding="utf-8").read()
    records = re.findall(r'\["https://twitter\.com/e_s_d_f/status/(\d+)","(\d{14})","(\d+)"\]', text)
    wb = {}
    for tid, ts, sc in records:
        if sc == "200" and (tid not in wb or ts < wb[tid]):
            wb[tid] = ts
    return wb


def fetch_og_description(tid, ts):
    """スナップショットから og:description を取得"""
    url = f"https://web.archive.org/web/{ts}/https://twitter.com/e_s_d_f/status/{tid}"
    try:
        result = subprocess.run(
            ["curl", "-sL", "-A", "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)", url],
            capture_output=True, text=True, timeout=60,
        )
        content = result.stdout
        m = re.search(r'<meta property="og:description" content="([^"]*)"', content)
        if m:
            return html.unescape(m.group(1))
    except Exception as e:
        print(f"  [エラー] {tid}: {e}")
    return None


def clean_text(raw):
    """og:description の本文を整形"""
    if not raw:
        return ""
    t = raw.strip()
    # 先頭・末尾の引用符を除去
    t = t.strip('"“”\'')
    # 先頭のリプライ先メンション（@xxx）を除去（半角スペースまで）
    t = re.sub(r'^@\w+\s+', '', t)
    return t.strip()


def main():
    wb = load_wayback_map()
    viewer = json.load(open(VIEWER_DATA, encoding="utf-8"))

    target = []
    for t in viewer:
        if t.get("status") != "not_found":
            continue
        m = re.search(r'/status/(\d+)', t.get("original_url", ""))
        if m and m.group(1) in wb:
            target.append((t, m.group(1), wb[m.group(1)]))

    print(f"補完対象: {len(target)}件")

    filled = 0
    for t, tid, ts in target:
        raw = fetch_og_description(tid, ts)
        text = clean_text(raw)
        if text:
            t["text"] = text
            t["status"] = "success"
            filled += 1
            print(f"  ✓ {tid}: {text[:30]}...")
        else:
            print(f"  ✗ {tid}: 本文抽出失敗")
        time.sleep(SLEEP_SEC)

    json.dump(viewer, open(VIEWER_DATA, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"\n補完完了: {filled}件 / 総件数: {len(viewer)}")


if __name__ == "__main__":
    main()
