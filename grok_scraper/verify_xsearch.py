#!/usr/bin/env python3
"""
x_search API 検証スクリプト（@e_s_d_f 専用ツイート取得の検証）

Grok の x_search ツールを使って、シャドウバン(NSFW)されている可能性のある
アカウント @e_s_d_f のツイートを取得できるか検証する。

【準備】
  1. console.x.ai で API キーを発行（xai-... 形式）
  2. openai ライブラリをインストール: pip install openai

【使い方】
  export XAI_API_KEY="xai-..."
  python verify_xsearch.py            # ワード検索 + アカウント指定
  python verify_xsearch.py --models   # 利用可能なモデル一覧を確認
  python verify_xsearch.py --range    # 期間指定で過去投稿を取得する検証
"""

import os
import sys

try:
    from openai import OpenAI
except ImportError:
    print("[エラー] openai ライブラリが必要です。 `pip install openai` を実行してください。")
    sys.exit(1)

BASE_URL = "https://api.x.ai/v1"
MODEL = os.getenv("XAI_MODEL", "grok-4.7")
ACCOUNT = "e_s_d_f"  # 取得対象アカウント（@なし）


def get_client():
    api_key = os.getenv("XAI_API_KEY")
    if not api_key:
        print("[エラー] 環境変数 XAI_API_KEY が設定されていません。")
        print('  export XAI_API_KEY="xai-..."')
        sys.exit(1)
    return OpenAI(api_key=api_key, base_url=BASE_URL)


def list_models(client):
    print("=== 利用可能なモデル一覧 ===")
    try:
        models = client.models.list()
        for m in models.data:
            print("  ", m.id)
    except Exception as e:
        print("  モデル一覧の取得に失敗:", e)


def run_word_search(client):
    print("=== 検証: ワード検索 + アカウント指定 ===")
    print(f"モデル: {MODEL}")
    prompt = (
        f"@e_s_d_f のツイートで「専用」というワードを含むものを取得して、"
        f"投稿日時と本文を箇条書きで教えてください。"
    )
    print("送信中... (回答まで数十秒かかります)", flush=True)
    resp = client.responses.create(
        model=MODEL,
        input=prompt,
        tools=[{"type": "x_search", "allowed_x_handles": [ACCOUNT]}],
    )
    print("\n--- 回答 ---\n")
    print(resp.output_text)
    print("\n--- 使用量 ---")
    print_usage(resp)


def run_range_search(client):
    print("=== 検証: 期間指定で過去投稿を取得 ===")
    prompt = (
        f"@e_s_d_f のツイートを取得して、投稿日時と本文を箇条書きで教えてください。"
    )
    # 2022年以前など古い期間を指定して試す
    tools = [{
        "type": "x_search",
        "allowed_x_handles": [ACCOUNT],
        "from_date": "2022-01-01",
        "to_date": "2022-12-31",
    }]
    print("送信中... (回答まで数十秒かかります)", flush=True)
    resp = client.responses.create(
        model=MODEL,
        input=prompt,
        tools=tools,
    )
    print("\n--- 回答 ---\n")
    print(resp.output_text)
    print("\n--- 使用量 ---")
    print_usage(resp)


def run_combined_search(client):
    print("=== 検証: x_search + web_search 併用 ===")
    print(f"モデル: {MODEL}")
    prompt = (
        f"@e_s_d_f のツイートで「専用」というワードを含むものを取得して、"
        f"投稿日時と本文を箇条書きで教えてください。"
    )
    print("送信中... (回答まで数十秒かかります)", flush=True)
    resp = client.responses.create(
        model=MODEL,
        input=prompt,
        tools=[
            {"type": "x_search", "allowed_x_handles": [ACCOUNT]},
            {"type": "web_search"},
        ],
    )
    print("\n--- 回答 ---\n")
    print(resp.output_text)
    print("\n--- 使用量 ---")
    print_usage(resp)


def print_usage(resp):
    usage = resp.usage
    print(f"  入力トークン: {usage.input_tokens}")
    print(f"  出力トークン: {usage.output_tokens}")
    details = getattr(usage, "server_side_tool_usage_details", None)
    if details:
        print(f"  x_posts_fetched(取得ポスト数): {getattr(details, 'x_posts_fetched', 'N/A')}")
        print(f"  x_users_fetched(取得ユーザー数): {getattr(details, 'x_users_fetched', 'N/A')}")


def main():
    args = sys.argv[1:]
    client = get_client()
    if "--models" in args:
        list_models(client)
    elif "--range" in args:
        run_range_search(client)
    elif "--web" in args:
        run_combined_search(client)
    else:
        run_word_search(client)


if __name__ == "__main__":
    main()
