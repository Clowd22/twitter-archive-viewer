#!/usr/bin/env python3
"""
Discord Webhook に通知を送るスクリプト

使い方:
  python notify.py "メッセージ"           # 通常メッセージ
  python notify.py "メッセージ" "タイトル"  # 埋め込み（エラー用）
  python notify.py --success "メッセージ"  # 成功（緑）
  python notify.py --error "メッセージ"    # エラー（赤）
"""

import os
import sys
import json
import urllib.request

# .env があれば読み込む（スクリプト単体実行時も環境変数を取得できるように）
try:
    _env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
    if os.path.exists(_env_path):
        with open(_env_path, encoding="utf-8") as _f:
            for _line in _f:
                _line = _line.strip()
                if _line and not _line.startswith("#") and "=" in _line:
                    _k, _v = _line.split("=", 1)
                    os.environ.setdefault(_k.strip(), _v.strip())
except Exception:
    pass

DISCORD_WEBHOOK_URL = os.environ.get("DISCORD_WEBHOOK_URL", "")


def send(message, title=None, color=None):
    if not DISCORD_WEBHOOK_URL:
        print("[エラー] DISCORD_WEBHOOK_URL が設定されていません", file=sys.stderr)
        return False
    payload = {
        "username": "task-alert",
        "content": message,
    }
    if title or color is not None:
        embed = {
            "title": title or "通知",
            "description": message,
            "color": color if color is not None else 0x5865F2,  # Discord ブルー
        }
        payload = {"username": "task-alert", "embeds": [embed]}
    try:
        req = urllib.request.Request(
            DISCORD_WEBHOOK_URL,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "User-Agent": "task-alert-bot/1.0",
            },
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status == 204
    except Exception as e:
        print(f"[エラー] 通知送信失敗: {e}", file=sys.stderr)
        return False


def main():
    args = sys.argv[1:]
    if not args:
        print("使い方: python notify.py [--success|--error] \"メッセージ\" [\"タイトル\"]")
        sys.exit(1)

    mode = None
    if args[0] in ("--success", "--error", "--info"):
        mode = args[0]
        args = args[1:]

    message = args[0] if args else ""
    title = args[1] if len(args) > 1 else None

    if mode == "--success":
        color = 0x57F287  # 緑
        title = title or "✅ 成功"
    elif mode == "--error":
        color = 0xED4245  # 赤
        title = title or "❌ エラー"
    elif mode == "--info":
        color = 0x5865F2  # ブルー
        title = title or "ℹ️ 情報"
    else:
        color = None

    ok = send(message, title, color)
    print("通知を送信しました" if ok else "通知の送信に失敗しました")


if __name__ == "__main__":
    main()
