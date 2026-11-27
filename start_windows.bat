@echo off
title Chhobighor
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (
  py -3 chhobighor.py
  goto end
)
where python >nul 2>nul
if %errorlevel%==0 (
  python chhobighor.py
  goto end
)
echo.
echo   Python 3 is not installed.
echo   Get it from https://www.python.org/downloads/ and tick "Add python.exe to PATH",
echo   then double-click this file again.
:end
echo.
pause
