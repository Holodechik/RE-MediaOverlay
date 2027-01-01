@echo off
setlocal
pushd "%~dp0"
if errorlevel 1 (
  echo [ERROR] Cannot open the application folder.
  pause
  exit /b 1
)

where py >nul 2>nul
if errorlevel 1 (
  echo [ERROR] Python Launcher was not found.
  echo Install Python 3.11 or newer from https://www.python.org/downloads/windows/
  echo During setup, enable the Python Launcher option.
  pause
  popd
  exit /b 1
)

py -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>nul
if errorlevel 1 (
  echo [ERROR] Python 3.11 or newer is required.
  pause
  popd
  exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
  echo [INFO] Creating the virtual environment...
  py -3 -m venv ".venv"
  if errorlevel 1 (
    echo [ERROR] Could not create the virtual environment.
    pause
    popd
    exit /b 1
  )
)

echo [INFO] Installing dependencies...
".venv\Scripts\python.exe" -m pip install --upgrade pip
if errorlevel 1 (
  echo [ERROR] Could not upgrade pip. Check your internet connection.
  pause
  popd
  exit /b 1
)

".venv\Scripts\python.exe" -m pip install -r "requirements.txt"
if errorlevel 1 (
  echo [ERROR] Dependency installation failed. Check your internet connection and Python version.
  pause
  popd
  exit /b 1
)

echo.
echo [OK] Installation complete. Start RE:MediaOverlay with scripts\run.bat.
pause
popd
exit /b 0
