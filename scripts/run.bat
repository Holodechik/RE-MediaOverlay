@echo off
setlocal
pushd "%~dp0.."
if errorlevel 1 exit /b 1

if not exist ".venv\Scripts\pythonw.exe" (
  echo [ERROR] The virtual environment was not found. Run install.bat first.
  pause
  popd
  exit /b 1
)

if /I "%~1"=="--test" goto tests

REM Start directly so VBScript is optional on Windows 11.
start "" ".venv\Scripts\pythonw.exe" "src\launch_hidden.pyw"
if errorlevel 1 goto failed
popd
exit /b 0

:tests
set "PYTHONPATH=%CD%\src;%PYTHONPATH%"
set "PYTHONDONTWRITEBYTECODE=1"
set "PYTHONUTF8=1"
set "QT_QPA_PLATFORM=offscreen"
set "RMP_VK_TOKEN="
set "RMP_YANDEX_TOKEN="
".venv\Scripts\python.exe" src\main.py --self-test
if errorlevel 1 goto failed
for %%T in (tests\test_*.py) do (
  echo [TEST] %%T
  ".venv\Scripts\python.exe" "%%T"
  if errorlevel 1 goto failed
)
echo [OK] Tests completed.
popd
exit /b 0

:failed
echo [ERROR] A check failed.
popd
exit /b 1
