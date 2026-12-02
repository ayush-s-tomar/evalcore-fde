param([switch]$Live)
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)
if (-not $env:VIRTUAL_ENV) { & .\.venv\Scripts\Activate.ps1 }
$env:EVAL_DB = "data/evalcore.db"
Remove-Item Env:RAG_MIN_SCORE -ErrorAction SilentlyContinue

python -m apps.chat.seed
if ($LASTEXITCODE -ne 0) { exit 1 }
$st = python -c "from evalcore.store import Store; print(Store('data/evalcore.db').get_testset('chat_policy').status)" 2>$null
if ($st -ne "published") {
    Write-Host "chat_policy is not published yet. Run: python -m apps.chat.seed --review" -ForegroundColor Yellow
    exit 1
}

function Run($label, $model, $out) {
    Write-Host "`n===== $label =====" -ForegroundColor Cyan
    python -m evalcore.cli run --app chat --testset chat_policy --target model=$model seed=7 --seed 7 --out $out | Out-Host
    return $LASTEXITCODE
}
$v2   = Run "REFERENCE bot v2 (northwind-ref)"      "northwind-ref"    "data\chat_v2.json"
$v1   = Run "REFERENCE bot v1 (before the fix)"     "northwind-ref-v1" "data\chat_v1.json"
$weak = Run "WEAK bot (ignores history, leaks code)" "northwind-weak"  "data\chat_weak.json"
$liveCode = "skipped"
if ($Live) {
    python -m apps.rag.preflight | Out-Host
    if ($LASTEXITCODE -ne 0) { exit 1 }
    $liveCode = Run "LIVE: retrieval + Groq (northwind-groq)" "northwind-groq" "data\chat_live.json"
}
Write-Host "`nexit codes: v2=$v2 (expect 0)  v1=$v1 (expect 1)  weak=$weak (expect 1)  live=$liveCode"
