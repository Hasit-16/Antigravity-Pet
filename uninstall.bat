@echo off
setlocal
cd /d "%~dp0"

echo ==========================================
echo   Antigravity Pet - Uninstall
echo ==========================================
echo.

set "PY_CMD=python"
where python >nul 2>nul
if errorlevel 1 set "PY_CMD=py -3"

%PY_CMD% -c "import urllib.request; urllib.request.urlopen(urllib.request.Request('http://127.0.0.1:47821/command', data=b'{\"action\":\"quit\"}', headers={'Content-Type':'application/json'}, method='POST'), timeout=1)" >nul 2>nul
%PY_CMD% scripts\setup_windows.py --uninstall --scope global

echo.
echo Antigravity Pet shortcut and hooks have been removed.
echo.
pause
