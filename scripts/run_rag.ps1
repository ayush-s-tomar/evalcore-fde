# One command: checks the setup, seeds the reviewed test set, runs the good and the weak target.
# Usage (from the repo folder):  .\scripts\run_rag.ps1
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)
if (-not $env:VIRTUAL_ENV) { & .\.venv\Scripts\Activate.ps1 }

function Need($name) {
    if (-not [Environment]::GetEnvironmentVariable($name, "Process") -and -not ((Test-Path .env) -and (Select-String -Path .env -Pattern "^$name=" -Quiet))) {
        $s = Read-Host "Enter $name (input is hidden)" -AsSecureString
        $plain = [System.Net.NetworkCredential]::new("", $s).Password
        [Environment]::SetEnvironmentVariable($name, $plain, "Process")
    }
}
Need "GROQ_API_KEY"
Need "COHERE_API_KEY"
$env:EVAL_DB = "data/evalcore.db"
if (-not $env:RAG_MIN_SCORE) { $env:RAG_MIN_SCORE = "0.524" }

python -m apps.rag.preflight
if ($LASTEXITCODE -ne 0) { exit 1 }
python -m apps.rag.seed
if ($LASTEXITCODE -ne 0) { exit 1 }
$ts = python -c "from evalcore.store import Store; s=Store('data/evalcore.db'); print(s.get_testset('rag_policy').status)" 2>$null
if ($ts -ne "published") {
    Write-Host "`nrag_policy is not published yet. Run:  python -m apps.rag.seed --review   then re-run this script." -ForegroundColor Yellow
    exit 1
}

Write-Host "`n===== GOOD target (k=4, refusal on) =====" -ForegroundColor Cyan
python -m evalcore.cli run --app rag --testset rag_policy --target k=4 refusal=on --seed 7 --out data\run_good.json
$good = $LASTEXITCODE
Write-Host "`n===== WEAK target (k=1, refusal off) =====" -ForegroundColor Cyan
python -m evalcore.cli run --app rag --testset rag_policy --target k=1 refusal=off --seed 7 --out data\run_weak.json
$weak = $LASTEXITCODE
Write-Host "`nexit codes: good=$good (0 = certified, 1 = not certified)   weak=$weak"
