$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"

# The BAT launcher passes the extracted trading_engine folder.
# No Git checkout is required; this also supports GitHub ZIP downloads.
$projectDir = $env:ADOLPHE_TRADING_ENGINE_DIR
if ([string]::IsNullOrWhiteSpace($projectDir)) {
    $projectDir = (Get-Location).Path
}
$projectDir = (Resolve-Path -LiteralPath $projectDir).Path
$python = Join-Path $projectDir ".venv\Scripts\python.exe"

Write-Host ""
Write-Host "BINANCE SPOT DEMO - SCAN AUTOMATIQUE EN LECTURE SEULE" -ForegroundColor Cyan
Write-Host "Projet detecte : $projectDir" -ForegroundColor Gray
Write-Host "Mode ZIP compatible : aucun depot Git requis." -ForegroundColor Green
Write-Host ""

if (-not (Test-Path -LiteralPath $python)) {
    Write-Host "Environnement Python .venv introuvable dans le dossier du projet." -ForegroundColor Red
    Write-Host "Dossier attendu : $projectDir\.venv\Scripts\python.exe" -ForegroundColor Yellow
    Read-Host "Entree pour fermer"
    exit 1
}
if (-not (Test-Path -LiteralPath (Join-Path $projectDir "pyproject.toml"))) {
    Write-Host "Le dossier selectionne ne semble pas etre trading_engine." -ForegroundColor Red
    Read-Host "Entree pour fermer"
    exit 1
}

$keySecure = Read-Host "Cle API Binance Demo (saisie masquee)" -AsSecureString
$secretSecure = Read-Host "Secret API Binance Demo (saisie masquee)" -AsSecureString
$keyPtr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($keySecure)
$secretPtr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secretSecure)
try {
    $env:BINANCE_API_KEY = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($keyPtr)
    $env:BINANCE_API_SECRET = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($secretPtr)
} finally {
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($keyPtr)
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($secretPtr)
}

if ([string]::IsNullOrWhiteSpace($env:BINANCE_API_KEY) -or
    [string]::IsNullOrWhiteSpace($env:BINANCE_API_SECRET)) {
    Write-Host "Identifiants absents. Le scan n'a pas demarre." -ForegroundColor Red
    Remove-Item Env:BINANCE_API_KEY, Env:BINANCE_API_SECRET -ErrorAction SilentlyContinue
    Read-Host "Entree pour fermer"
    exit 1
}

$lastScanned = -1
$stagnantBatches = 0
$consecutiveErrors = 0
$finished = $false

try {
    Set-Location -LiteralPath $projectDir
    while (-not $finished) {
        Write-Host ""
        Write-Host "Traitement du prochain lot de 10 symboles..." -ForegroundColor Cyan
        $output = & $python -m trading_engine.exchange.scan_symbol_history_cli --max-symbols-per-run 10 2>&1
        $exitCode = $LASTEXITCODE
        $joined = ($output | Out-String)
        $output | ForEach-Object { Write-Host "$_" }

        if ($joined -match "Current-listed-symbol scan:\s*COMPLETE") {
            $finished = $true
            break
        }

        $match = [regex]::Match($joined, "Symbols scanned successfully \(cumulative\):\s*(\d+)/(\d+)")
        if ($match.Success) {
            $scanned = [int]$match.Groups[1].Value
            if ($scanned -gt $lastScanned) {
                $stagnantBatches = 0
                $lastScanned = $scanned
            } else {
                $stagnantBatches++
            }
        }

        if ($exitCode -eq 2) {
            $consecutiveErrors++
            if ($consecutiveErrors -ge 3) {
                Write-Host "Arret apres trois erreurs consecutives. Les resultats deja enregistres sont conserves." -ForegroundColor Red
                break
            }
        } else {
            $consecutiveErrors = 0
        }

        if ($stagnantBatches -ge 3) {
            Write-Host "Le scan ne progresse plus apres trois lots. Les symboles en echec restent a reprendre." -ForegroundColor Yellow
            break
        }

        Start-Sleep -Seconds 5
    }
} finally {
    Remove-Item Env:BINANCE_API_KEY -ErrorAction SilentlyContinue
    Remove-Item Env:BINANCE_API_SECRET -ErrorAction SilentlyContinue
}

Write-Host ""
if ($finished) {
    Write-Host "SCAN DES PAIRES SPOT ACTUELLEMENT COTEES TERMINE." -ForegroundColor Green
    Write-Host "Les paires delistees et les mouvements Wallet restent a traiter separement."
    Read-Host "Entree pour fermer"
    exit 0
}

Write-Host "Le scan s'est arrete sans perdre les symboles deja enregistres." -ForegroundColor Yellow
Read-Host "Entree pour fermer"
exit 1
