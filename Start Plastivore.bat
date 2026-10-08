@echo off
REM One-click launcher for Plastivore.
REM Starts the server (run.ps1: warm-up + validation gate + serve), waits
REM until it actually responds, then opens it in your default browser.
REM Close the "Plastivore Server" window to stop the server.

setlocal
cd /d "%~dp0"

set URL=http://127.0.0.1:8765/

REM If it is already running, just open the browser - do not start a second
REM server that would fail to bind port 8765.
powershell -NoProfile -Command ^
  "if (Get-NetTCPConnection -LocalPort 8765 -State Listen -ErrorAction SilentlyContinue) { exit 0 } else { exit 1 }"
if %ERRORLEVEL% EQU 0 (
  echo Plastivore is already running. Opening it...
  start "" "%URL%"
  exit /b 0
)

echo Starting Plastivore server...
start "Plastivore Server" powershell -NoExit -ExecutionPolicy Bypass -File "%~dp0run.ps1"

echo Waiting for %URL% to come up (warm-up can take up to ~40s on battery)...
powershell -NoProfile -Command ^
  "$deadline = (Get-Date).AddSeconds(150);" ^
  "while ((Get-Date) -lt $deadline) {" ^
  "  try {" ^
  "    $r = Invoke-WebRequest -UseBasicParsing -Uri '%URL%' -TimeoutSec 2;" ^
  "    if ($r.StatusCode -eq 200) { exit 0 }" ^
  "  } catch {}" ^
  "  Start-Sleep -Seconds 1" ^
  "}" ^
  "exit 1"

if %ERRORLEVEL% EQU 0 (
  start "" "%URL%"
) else (
  echo.
  echo Plastivore did not come up within 150 seconds.
  echo Check the "Plastivore Server" window for the actual error.
  echo.
  pause
)
