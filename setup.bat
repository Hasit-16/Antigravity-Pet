@echo off
setlocal
cd /d "%~dp0"

echo ==========================================
echo   Antigravity Pet - One-Click Setup
echo ==========================================
echo.

set "PY_CMD="
where python >nul 2>nul
if %errorlevel%==0 (
    set "PY_CMD=python"
) else (
    where py >nul 2>nul
    if %errorlevel%==0 (
        set "PY_CMD=py -3"
    )
)

if "%PY_CMD%"=="" (
    echo [Error] Python 3.11+ was not found on PATH.
    echo Please install Python from https://www.python.org/downloads/ and re-run setup.bat.
    pause
    exit /b 1
)

echo [1/3] Installing Python dependencies...
%PY_CMD% -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 (
    echo [Error] Failed to install dependencies.
    pause
    exit /b 1
)

echo.
echo [2/3] Creating Start Menu shortcut and wiring Antigravity hooks...
%PY_CMD% scripts\setup_windows.py --scope global
if errorlevel 1 (
    echo [Error] Windows setup failed.
    pause
    exit /b 1
)

echo.
echo [3/3] Launching Antigravity Pet...
for /f "delims=" %%I in ('%PY_CMD% -c "import sys; from pathlib import Path; p=Path(sys.executable); w=p.parent/'pythonw.exe'; print(w if w.exists() else p)"') do set "PYW_EXE=%%I"
start "" "%PYW_EXE%" "%~dp0launch_clover.pyw"

echo.
echo Setup complete!
echo You can now press the Windows key and search "Antigravity Pet" anytime to launch it.
echo.
pause
