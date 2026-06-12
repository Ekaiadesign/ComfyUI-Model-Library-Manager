@echo off
setlocal
cd /d "%~dp0"

echo ComfyUI Model Library Manager
echo =========================
echo.
echo Preparing the portable environment in this folder...
echo.

if not exist ".venv\Scripts\python.exe" (
    where py >nul 2>nul
    if %ERRORLEVEL%==0 (
        py -3 -m venv .venv
    ) else (
        where python >nul 2>nul
        if %ERRORLEVEL%==0 (
            python -m venv .venv
        ) else (
            echo Python was not found.
            echo Install Python 3.11 or newer and run this file again.
            pause
            exit /b 1
        )
    )
)

".venv\Scripts\python.exe" -m pip install --upgrade pip
if not %ERRORLEVEL%==0 goto error

".venv\Scripts\python.exe" -m pip install -r requirements.txt
if not %ERRORLEVEL%==0 goto error

echo.
echo Dependencies installed. Opening the app...
echo.
start "ComfyUI Model Library Manager" ".venv\Scripts\pythonw.exe" "%~dp0main.py"
exit /b 0

:error
echo.
echo Dependencies could not be installed.
echo Check your internet connection or run this file from a folder with write permissions.
pause
exit /b 1
