@echo off
setlocal
cd /d "%~dp0"
title KIS minute-bar collector - restart with new version
echo ==========================================================
echo   Restart the collector with the new collector.py
echo   (collected data is kept; it continues where it stopped)
echo ==========================================================
echo [1/3] Stopping the running collector ...
powershell -NoProfile -ExecutionPolicy Bypass -Command "Get-CimInstance Win32_Process | Where-Object { $_.ProcessId -ne $PID -and $_.Name -like 'python*' -and $_.CommandLine -like '*stocks*collector.py*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force; Write-Host ('   stopped PID ' + $_.ProcessId) }"
if exist state\STOP del state\STOP
timeout /t 3 /nobreak >nul
echo [2/3] Re-registering auto restart (every 10 min) ...
schtasks /Create /TN "KIS_Minute_Collector" /TR "wscript.exe \"%~dp0run_hidden.vbs\"" /SC MINUTE /MO 10 /F >nul
echo [3/3] Starting the new version in background ...
wscript.exe "%~dp0run_hidden.vbs"
echo.
echo   Done. You can close this window.
echo   Check: logs\collector.log should show "2026-11-27" version start line.
echo ==========================================================
pause
