@echo off
setlocal
cd /d "%~dp0"

echo ComfyUI Model Library Manager - Build portable EXE
echo ==============================================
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

".venv\Scripts\python.exe" -m pip install pyinstaller
if not %ERRORLEVEL%==0 goto error

".venv\Scripts\python.exe" -m PyInstaller --noconfirm --windowed --name ComfyUIModelLibraryManager --icon "data\assets\ekaiadesign_logo.ico" main.py
if not %ERRORLEVEL%==0 goto error

xcopy "data" "dist\ComfyUIModelLibraryManager\data\" /E /I /Y >nul
if not %ERRORLEVEL%==0 goto error

powershell -NoProfile -ExecutionPolicy Bypass -Command "Compress-Archive -Path 'dist\ComfyUIModelLibraryManager\*' -DestinationPath 'dist\ComfyUIModelLibraryManager-portable.zip' -Force"
if not %ERRORLEVEL%==0 goto error

echo.
echo EXE created at:
echo   %~dp0dist\ComfyUIModelLibraryManager\ComfyUIModelLibraryManager.exe
echo.
echo Portable update ZIP created at:
echo   %~dp0dist\ComfyUIModelLibraryManager-portable.zip
echo.
echo Upload the ZIP as a GitHub Release asset so Tools can update the app.
pause
exit /b 0

:error
echo.
echo The portable EXE could not be created.
pause
exit /b 1
