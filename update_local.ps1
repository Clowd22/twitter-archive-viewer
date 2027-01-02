# Windows 版 自動更新ランナー（タスクスケジューラ「ログオン時」用）
# 処理: いいね/ツイートスクレイピング → 画像・投稿者取得 → pCloudバックアップ → git push → Discord通知
$ErrorActionPreference = "Continue"

$repo      = "C:\Users\shu\Documents\python_lesson\twitter-archive-viewer"
$grok      = Join-Path $repo "grok_scraper"
$py        = Join-Path $repo ".venv\Scripts\python.exe"
$rcloneDir = "C:\Users\shu\AppData\Local\Microsoft\WinGet\Packages\Rclone.Rclone_Microsoft.Winget.Source_8wekyb3d8bbwe\rclone-v1.76.1-windows-amd64"
$env:PATH  = "$rcloneDir;$env:PATH"

# .env を読み込んで環境変数に設定（TWITTER_AUTH_TOKEN / CT0 / TWID など）
$envFile = Join-Path $grok ".env"
if (Test-Path $envFile) {
    Get-Content $envFile | ForEach-Object {
        $line = $_.Trim()
        if ($line -and -not $line.StartsWith("#") -and $line.Contains("=")) {
            $parts = $line.Split("=", 2)
            [Environment]::SetEnvironmentVariable($parts[0].Trim(), $parts[1].Trim(), "Process")
        }
    }
}

$logDir = Join-Path $repo "logs"
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$log = Join-Path $logDir ("update-{0}.log" -f (Get-Date -Format "yyyyMMdd-HHmmss"))
"=== start: $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') ===" | Add-Content -Path $log -Encoding utf8

$script:failed = New-Object System.Collections.Generic.List[string]
function Step([string]$label, [scriptblock]$run) {
    "=== $label ===" | Add-Content -Path $log -Encoding utf8
    & $run *>> $log
    $code = $LASTEXITCODE
    "  [exit $code]" | Add-Content -Path $log -Encoding utf8
    if ($code -ne 0) { $script:failed.Add($label) }
}

Set-Location $grok
Step "likes_scraper"        { & $py likes_scraper.py --max-scroll 150 }
Step "tweets_scraper"       { & $py tweets_scraper.py }
Step "fetch_images"         { & $py fetch_images.py }
Step "backup_media_pcloud"  { & $py backup_media.py }

Set-Location $repo
& git add likes_data.json viewer_data.json *>> $log
& git diff --cached --quiet
if ($LASTEXITCODE -ne 0) {
    "=== git commit & push ===" | Add-Content -Path $log -Encoding utf8
    & git commit -m "auto update (Windows task)" *>> $log
    & git push *>> $log
    if ($LASTEXITCODE -ne 0) { $script:failed.Add("git push") }
} else {
    "変更なし（commit スキップ）" | Add-Content -Path $log -Encoding utf8
}

if ($script:failed.Count -gt 0) {
    & $py (Join-Path $grok "notify.py") --error ("ローカル定期実行でエラーが発生しました: " + ($script:failed -join ", ")) "タスク実行エラー" *>> $log
} else {
    & $py (Join-Path $grok "notify.py") --success "ローカル定期実行が正常に完了しました。" "タスク実行完了" *>> $log
}
"=== end: $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') ===" | Add-Content -Path $log -Encoding utf8
