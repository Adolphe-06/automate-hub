@echo off
setlocal
title Binance Spot Demo - Scan automatique
set "ADOLPHE_TRADING_ENGINE_DIR=%~dp0"
echo.
echo Telechargement du lanceur securise depuis GitHub...
echo.

powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; $ProgressPreference='SilentlyContinue'; try { $scriptPath = Join-Path $env:TEMP 'RUN_BINANCE_DEMO_SCAN.ps1'; Invoke-WebRequest -UseBasicParsing 'https://raw.githubusercontent.com/Adolphe-06/automate-hub/trading-engine-foundation/trading_engine/tools/RUN_BINANCE_DEMO_SCAN.ps1' -OutFile $scriptPath; if (-not (Test-Path -LiteralPath $scriptPath)) { throw 'Le fichier PowerShell ne s''est pas telecharge.' }; & $scriptPath } catch { Write-Host ''; Write-Host 'ERREUR AU LANCEMENT :' -ForegroundColor Red; Write-Host $_.Exception.Message -ForegroundColor Yellow }"

echo.
echo Le lanceur est termine. Lis le message ci-dessus.
pause
endlocal
