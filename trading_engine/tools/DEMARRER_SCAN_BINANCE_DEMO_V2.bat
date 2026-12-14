@echo off
setlocal
title Binance Spot Demo - Scan automatique V2
set "ADOLPHE_TRADING_ENGINE_DIR=%~dp0"
echo.
echo LANCEUR V2 - COMPATIBLE AVEC LE DOSSIER ZIP EXTRAIT
echo Telechargement du script de scan depuis GitHub...
echo.

powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; $ProgressPreference='SilentlyContinue'; try { $scriptPath = Join-Path $env:TEMP 'RUN_BINANCE_DEMO_SCAN.ps1'; Invoke-WebRequest -UseBasicParsing 'https://raw.githubusercontent.com/Adolphe-06/automate-hub/trading-engine-foundation/trading_engine/tools/RUN_BINANCE_DEMO_SCAN.ps1' -OutFile $scriptPath; if (-not (Test-Path -LiteralPath $scriptPath)) { throw 'Le script PowerShell ne s''est pas telecharge.' }; & $scriptPath } catch { Write-Host ''; Write-Host 'ERREUR AU LANCEMENT :' -ForegroundColor Red; Write-Host $_.Exception.Message -ForegroundColor Yellow }"

echo.
echo Fin du lanceur. Lis le message affiche ci-dessus.
pause
endlocal
