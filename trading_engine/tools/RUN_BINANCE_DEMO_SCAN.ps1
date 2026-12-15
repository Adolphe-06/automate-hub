$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"

# The BAT launcher passes the extracted trading_engine folder.
# No Git checkout is required; this supports GitHub ZIP downloads.
$projectDir = $env:ADOLPHE_TRADING_ENGINE_DIR
if ([string]::IsNullOrWhiteSpace($projectDir)) {
    $projectDir = (Get-Location).Path
}
$projectDir = (Resolve-Path -LiteralPath $projectDir).Path

Write-Host ""
Write-Host "BINANCE SPOT DEMO - SCAN AUTOMATIQUE EN LECTURE SEULE" -ForegroundColor Cyan
Write-Host "Projet detecte : $projectDir" -ForegroundColor Gray
Write-Host "Mode ZIP compatible : aucun depot Git requis." -ForegroundColor Green
Write-Host ""

$projectFile = Join-Path $projectDir "pyproject.toml"
if (-not (Test-Path -LiteralPath $projectFile)) {
    throw "Le dossier selectionne ne contient pas pyproject.toml : $projectDir"
}

$python = Join-Path $projectDir ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $python)) {
    Write-Host "Environnement .venv absent : preparation automatique..." -ForegroundColor Yellow

    $pythonLauncher = Get-Command py -ErrorAction SilentlyContinue
    $systemPython = Get-Command python -ErrorAction SilentlyContinue

    if ($pythonLauncher) {
        & py -3.11 --version *> $null
        if ($LASTEXITCODE -eq 0) {
            & py -3.11 -m venv (Join-Path $projectDir ".venv")
        } else {
            throw "Python 3.11 est requis. Installe Python 3.11 puis relance ce fichier."
        }
    } elseif ($systemPython) {
        & python --version
        if ($LASTEXITCODE -ne 0) { throw "Python est introuvable ou ne fonctionne pas." }
        $versionText = (& python -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')").Trim()
        if ([version]$versionText -lt [version]"3.11") {
            throw "Python 3.11 ou plus recent est requis. Version detectee : $versionText"
        }
        & python -m venv (Join-Path $projectDir ".venv")
    } else {
        throw "Python 3.11 ou plus recent n'est pas installe. Installe Python, puis relance ce fichier."
    }

    if ($LASTEXITCODE -ne 0) { throw "La creation de l'environnement Python a echoue." }
    $python = Join-Path $projectDir ".venv\Scripts\python.exe"
    if (-not (Test-Path -LiteralPath $python)) { throw "L'environnement .venv n'a pas ete cree correctement." }

    Write-Host "Installation automatique des dependances du projet..." -ForegroundColor Yellow
    & $python -m pip install --upgrade pip
    if ($LASTEXITCODE -ne 0) { throw "La mise a jour de pip a echoue." }
    & $python -m pip install -e .
    if ($LASTEXITCODE -ne 0) { throw "L'installation des dependances du projet a echoue." }
    Write-Host "Environnement Python pret." -ForegroundColor Green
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
