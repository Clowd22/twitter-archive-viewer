#!/usr/bin/env python3
"""
バックグラウンド処理の監視スクリプト（予期せぬ停止・ハング・成功率低下を検知して Discord 通知）。

使い方:
  python watchdog.py --name translate --pid 12345 --log /path/to/log --stall 300 --check 60

検知内容:
  - プロセスが終了した（完了ログがあれば成功通知、なければエラー通知）
  - ログが一定時間更新されない（ハングの疑い → 警告）
  - 一定件数処理しても成功数が増えない（レート制限・失敗の疑い → 警告）
"""

import argparse
import os
import re
import subprocess
import time

NOTIFY = os.path.join(os.path.dirname(os.path.abspath(__file__)), "notify.py")


def notify(level, msg):
    try:
        subprocess.run(
            ["python3", NOTIFY, f"--{level}", msg, "監視"],
            capture_output=True, timeout=30,
        )
    except Exception:
        pass


def is_alive(pid):
    return subprocess.run(["kill", "-0", str(pid)], capture_output=True).returncode == 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True)
    ap.add_argument("--pid", type=int, required=True)
    ap.add_argument("--log", required=True)
    ap.add_argument("--check", type=int, default=60, help="チェック間隔（秒）")
    ap.add_argument("--stall", type=int, default=300, help="ログ停滞の警告閾値（秒）")
    ap.add_argument("--min-progress", type=int, default=500, help="成功0のまま何件処理したら警告するか")
    args = ap.parse_args()

    last_success = None
    last_done = None
    stall_warned = False
    low_success_warned = False

    while True:
        time.sleep(args.check)

        log = ""
        try:
            with open(args.log, encoding="utf-8", errors="ignore") as f:
                log = f.read()
        except Exception:
            pass

        alive = is_alive(args.pid)
        completed = "完了:" in log

        if not alive:
            if completed:
                notify("success", f"[{args.name}] 正常に完了しました。")
            else:
                notify("error", f"[{args.name}] が予期せず停止しました（完了ログなし）。ログを確認してください。")
            return

        # ログの更新停滞チェック
        try:
            mtime = os.path.getmtime(args.log)
        except Exception:
            mtime = None
        if mtime is not None:
            age = time.time() - mtime
            if age > args.stall:
                if not stall_warned:
                    notify("error", f"[{args.name}] のログが {int(age)} 秒間更新されていません（ハングの疑い）。")
                    stall_warned = True
            else:
                stall_warned = False

        # 進捗・成功数のチェック
        #   翻訳: 「進捗: X/Y（... 成功: Z件）」
        #   バックアップ: 「進捗: X/Y（DL成功 Z / 失敗 W ...）」
        matches = re.findall(r"進捗: (\d+)/(\d+)（(?:[^）]*?成功: (\d+)件|DL成功 (\d+))", log)
        if matches:
            last = matches[-1]
            done, total = int(last[0]), int(last[1])
            success = int(last[2] or last[3])
            if last_done is not None and last_success is not None:
                if done - last_done >= args.min_progress and success == last_success:
                    if not low_success_warned:
                        notify("error",
                               f"[{args.name}] の成功率が低下しています（直近 {done - last_done} 件処理で成功0）。"
                               f"レート制限の可能性があります。")
                        low_success_warned = True
                elif success > last_success:
                    low_success_warned = False
            last_done = done
            last_success = success


if __name__ == "__main__":
    main()
