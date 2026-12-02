# Option C: seeds the two frozen ML test sets, then runs five evaluations and prints their verdicts.
# Usage (from the repo folder):  .\scripts\run_ml.ps1
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)
if (-not $env:VIRTUAL_ENV) { & .\.venv\Scripts\Activate.ps1 }
$env:EVAL_DB = "data/evalcore.db"

python -m apps.ml.seed
if ($LASTEXITCODE -ne 0) {
    Write-Host "`nThe dataset is missing. Run once:  pip install pandas ; python -m apps.ml.fetch_data   then re-run this script." -ForegroundColor Yellow
    exit 1
}

$plan = @(
    @("GOOD: logistic regression on the holdout (sensitive=sex)", "ml_credit_holdout", "logreg", "sex"),
    @("random forest on the holdout (sensitive=sex)",            "ml_credit_holdout", "forest", "sex"),
    @("WEAK: unpruned decision tree (overfit)",                  "ml_credit_holdout", "tree",   "sex"),
    @("DRIFT: logistic regression on drifted inputs",            "ml_credit_drifted", "logreg", "sex"),
    @("logistic regression, NO sensitive attribute declared",    "ml_credit_holdout", "logreg", "")
)
$codes = @()
$n = 0
foreach ($p in $plan) {
    $n++
    Write-Host "`n===== $($p[0]) =====" -ForegroundColor Cyan
    $cmd = @("-m", "evalcore.cli", "run", "--app", "ml", "--testset", $p[1], "--target", "model=$($p[2])")
    if ($p[3]) { $cmd += "sensitive=$($p[3])" }
    $cmd += @("--seed", "7", "--out", "data\ml_run_$n.json")
    python @cmd
    $codes += $LASTEXITCODE
}
Write-Host "`nexit codes (0 = certified, 1 = not certified, 2 = could not run):"
Write-Host "  logreg=$($codes[0])  forest=$($codes[1])  tree=$($codes[2])  drifted=$($codes[3])  logreg-no-sensitive=$($codes[4])"
Write-Host "  expected pattern: logreg 0, tree 1, drifted 1, no-sensitive 0 (fairness shown as not applicable)"
