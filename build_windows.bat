@echo off
cd /d "%~dp0"
echo Installing PyInstaller (needs internet once)...
py -3 -m pip install --upgrade pyinstaller || goto fail
py -3 -m PyInstaller --noconfirm --onefile --name Chhobighor --add-data "web;web" chhobighor.py || goto fail
copy /Y config.json dist\config.json >nul
echo.
echo Done: dist\Chhobighor.exe  (keep config.json next to it)
goto end
:fail
echo.
echo Build failed. The app still runs with start_windows.bat.
:end
pause
