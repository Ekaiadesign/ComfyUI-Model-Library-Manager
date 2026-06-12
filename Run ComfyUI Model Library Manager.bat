@echo off
setlocal
cd /d "%~dp0"

set "APP_TITLE=ComfyUI Model Library Manager"

if exist ".venv\Scripts\pythonw.exe" (
    start "%APP_TITLE%" ".venv\Scripts\pythonw.exe" "%~dp0main.py"
    exit /b 0
)

if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" "%~dp0main.py"
    exit /b %ERRORLEVEL%
)

where py >nul 2>nul
if %ERRORLEVEL%==0 (
    py -3 -c "import PySide6" >nul 2>nul
    if %ERRORLEVEL%==0 (
        start "%APP_TITLE%" py -3 "%~dp0main.py"
        exit /b 0
    )
)

where python >nul 2>nul
if %ERRORLEVEL%==0 (
    python -c "import PySide6" >nul 2>nul
    if %ERRORLEVEL%==0 (
        start "%APP_TITLE%" python "%~dp0main.py"
        exit /b 0
    )
)

echo.
echo A ready PySide6 installation was not found.
echo.
echo Double-click:
echo   Install dependencies and run.bat
echo.
pause
exit /b 1
