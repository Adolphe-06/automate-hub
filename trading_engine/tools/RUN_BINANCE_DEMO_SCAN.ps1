$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"

$repoRoot = "C:\Users\ADMIN\automate-hub\automate-hub-trading-engine-foundation"
$projectDir = Join-Path $repoRoot "trading_engine"
$python = Join-Path $projectDir ".venv\Scripts\python.exe"

Write-Host ""
Write-Host "BINANCE SPOT DEMO - SCAN AUTOMATIQUE EN LECTURE SEULE" -ForegroundColor Cyan
Write-Host "Aucune commande manuelle ne sera necessaire apres cette authentification."
Write-Host ""

if (-not (Test-Path -LiteralPath $repoRoot)) {
    Write-Host "Dossier du projet introuvable : $repoRoot" -ForegroundColor Red
    Read-Host "Entree pour fermer"
    exit 1
}
if (-not (Test-Path -LiteralPath $python)) {
    Write-Host "Environnement Python .venv introuvable." -ForegroundColor Red
    Read-Host "Entree pour fermer"
    exit 1
}

$branchName = (& git -C $repoRoot branch --show-current 2>$null | Out-String).Trim()
if ($LASTEXITCODE -ne 0 -or $branchName -ne "trading-engine-foundation") {
    Write-Host "La branche locale n'est pas trading-engine-foundation. Aucun fichier n'a ete modifie." -ForegroundColor Red
    Read-Host "Entree pour fermer"
    exit 1
}

$dirty = & git -C $repoRoot status --porcelain
if ($LASTEXITCODE -ne 0) {
    Write-Host "Impossible de verifier l'etat Git du projet." -ForegroundColor Red
    Read-Host "Entree pour fermer"
    exit 1
}
if ($dirty) {
    Write-Host "Le depot contient des modifications locales non validees." -ForegroundColor Yellow
    Write-Host "Par securite, la mise a jour automatique est suspendue pour ne rien ecraser."
    Write-Host "Aucune modification locale n'a ete supprimee."
    Read-Host "Entree pour fermer"
    exit 1
}

Write-Host "Mise a jour du scanner depuis GitHub..." -ForegroundColor Yellow
& git -C $repoRoot pull --ff-only origin trading-engine-foundation
if ($LASTEXITCODE -ne 0) {
    Write-Host "Mise a jour impossible. Le scan n'a pas ete lance." -ForegroundColor Red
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
