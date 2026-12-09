@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion
cd /d "%~dp0"

echo ============================================
echo   webnovel for WorkBuddy - Installer
echo ============================================
echo.

set "PY="
if exist "%USERPROFILE%\.workbuddy\binaries\python\envs\default\Scripts\python.exe" (
  set "PY=%USERPROFILE%\.workbuddy\binaries\python\envs\default\Scripts\python.exe"
)
if not defined PY (
  for /d %%D in ("%USERPROFILE%\.workbuddy\binaries\python\versions\*") do (
    if exist "%%D\python.exe" set "PY=%%D\python.exe"
  )
)
if not defined PY (
  where python >nul 2>nul && set "PY=python"
)
if not defined PY (
  echo [ERROR] Python not found.
  echo         Install WorkBuddy first, or install Python 3.10+ and run again.
  pause
  exit /b 1
)
echo [1/4] Python: !PY!

echo [2/4] Checking dependencies...
"!PY!" -c "import pydantic, filelock, aiohttp" >nul 2>nul
if errorlevel 1 (
  echo       Missing packages, installing...
  "!PY!" -m pip install -r "runtime\scripts\requirements.txt" --quiet
  "!PY!" -c "import pydantic, filelock, aiohttp" >nul 2>nul
  if errorlevel 1 (
    echo [ERROR] Cannot install dependencies. Check your network or pip mirror.
    pause
    exit /b 1
  )
)
echo       OK

echo [3/4] Installing skills and runtime...
"!PY!" -X utf8 "install.py"
if errorlevel 1 (
  echo [ERROR] Install failed. See messages above.
  pause
  exit /b 1
)

echo [4/4] Self-check...
"!PY%" -X utf8 "verify.py"

echo.
echo ============================================
echo   Done.
echo   1. Open a NEW conversation (restart only if commands do not appear).
echo   2. Open the FOLDER of your book (the one with .webnovel inside).
echo   3. Type: /webnovel-doctor
echo ============================================
echo.
pause
