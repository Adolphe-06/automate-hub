@echo off
setlocal
title Binance Spot Demo - Scan automatique
set "PS_SCRIPT=%TEMP%\RUN_BINANCE_DEMO_SCAN.ps1"
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; $ProgressPreference='SilentlyContinue'; Invoke-WebRequest -UseBasicParsing 'https://raw.githubusercontent.com/Adolphe-06/automate-hub/trading-engine-foundation/trading_engine/tools/RUN_BINANCE_DEMO_SCAN.ps1' -OutFile $env:TEMP\RUN_BINANCE_DEMO_SCAN.ps1; & $env:TEMP\RUN_BINANCE_DEMO_SCAN.ps1"
endlocal
