@echo off
setlocal
title Binance Spot Demo - Scan automatique V2
set "ADOLPHE_TRADING_ENGINE_DIR=%~dp0"
echo.
echo LANCEUR V2 - COMPATIBLE AVEC LE DOSSIER ZIP EXTRAIT
echo Telechargement du script de scan corrige depuis GitHub...
echo.

powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; $ProgressPreference='SilentlyContinue'; try { $scriptPath = Join-Path $env:TEMP 'RUN_BINANCE_DEMO_SCAN.ps1'; $url = 'https://raw.githubusercontent.com/Adolphe-06/automate-hub/trading-engine-foundation/trading_engine/tools/RUN_BINANCE_DEMO_SCAN.ps1?version=ab41e4d7a73afd1001f8f54a7b9dc6b696834dcc'; Invoke-WebRequest -UseBasicParsing $url -OutFile $scriptPath; $downloaded = Get-Content -LiteralPath $scriptPath -Raw; if ($downloaded -notmatch 'Synchronisation du code du projet depuis GitHub') { throw 'Le script telecharge est ancien ou incomplet. Aucun scan lance.' }; Write-Host 'Version corrigee du script confirmee.' -ForegroundColor Green; & $scriptPath } catch { Write-Host ''; Write-Host 'ERREUR AU LANCEMENT :' -ForegroundColor Red; Write-Host $_.Exception.Message -ForegroundColor Yellow }"

echo.
echo Fin du lanceur. Lis le message affiche ci-dessus.
pause
endlocal
