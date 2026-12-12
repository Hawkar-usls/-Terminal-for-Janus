@echo off
setlocal
set PYTHONUTF8=1
chcp 65001 >nul
title JANUS Terminal - Live Observer
where python >nul 2>&1
if errorlevel 1 (
  echo Python 3 is required.
  exit /b 1
)
rem One-shot and explicit run modes remain read-only observer entrypoints.
for %%A in (%*) do (
  if "%%~A"=="--once" goto observer
  if "%%~A"=="--run" goto observer
)
python -u "%~dp0tools\janus_live_supervisor.py" %*
exit /b %errorlevel%
:observer
python -u "%~dp0tools\janus_live_observer.py" %*
exit /b %errorlevel%
