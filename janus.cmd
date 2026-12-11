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
python -u "%~dp0tools\janus_live_observer.py" %*
exit /b %errorlevel%
