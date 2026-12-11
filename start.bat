@echo off
setlocal
cd /d "%~dp0"
title Agent Room

set "PY=py -3"
%PY% -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>&1 && goto havepython
set "PY=python"
%PY% -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>&1 && goto havepython

echo Python 3.10 or newer was not found. Trying to install it...
winget install -e --id Python.Python.3.13 --scope user
echo.
echo Close this window and run start.bat again.
echo If the install failed, get Python from python.org and tick "Add python.exe to PATH".
pause
exit /b 1

:havepython
if exist ".venv\Scripts\python.exe" goto install
echo Creating the virtual environment...
%PY% -m venv .venv || goto failed

:install
set "VPY=.venv\Scripts\python.exe"
echo Installing packages...
"%VPY%" -m pip install -r requirements.txt && goto fonts
rem no internet is fine if the packages were installed before
"%VPY%" -c "import fastapi, uvicorn" || goto failed

:fonts
if exist "web\fonts\web-0-*.woff2" goto env
echo Downloading fonts...
"%VPY%" scripts\get_fonts.py || echo Font download failed, using the backup fonts.

:env
"%VPY%" scripts\setup_env.py || goto failed

echo.
set "PORT="
for /f %%p in ('%VPY% scripts\free_port.py') do set "PORT=%%p"
if not defined PORT goto failed
echo Agent Room, running from %cd%
echo Open http://127.0.0.1:%PORT%  -  press Ctrl+C to stop.
start "" /min cmd /c "timeout /t 4 /nobreak >nul && start http://127.0.0.1:%PORT%"
"%VPY%" -m uvicorn server:api --port %PORT% || goto failed
exit /b 0

:failed
echo.
echo Something failed. Check the messages above.
pause
exit /b 1
