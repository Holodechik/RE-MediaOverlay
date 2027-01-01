@echo off
setlocal
pushd "%~dp0.."
if errorlevel 1 (
  echo [ERROR] Cannot open the application folder.
  pause
  exit /b 1
)
if not exist ".venv\Scripts\python.exe" (
  echo [ERROR] The virtual environment was not found. Run install.bat first.
  pause
  popd
  exit /b 1
)
echo [INFO] Installing PyInstaller...
".venv\Scripts\python.exe" -m pip install --upgrade pyinstaller
if errorlevel 1 (
  echo [ERROR] Could not install PyInstaller.
  pause
  popd
  exit /b 1
)
echo [INFO] Building source-edition windowed executable...
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean --windowed --onefile ^
  --name RE-MediaOverlay --icon src/assets/icons/re.ico ^
  --add-data "src/assets;assets" ^
  --collect-all winrt --hidden-import winrt.windows.media.control ^
  --collect-submodules pycaw --collect-submodules comtypes ^
  --hidden-import PySide6.QtSvg src\main.py
if not errorlevel 1 start /wait "" "dist\RE-MediaOverlay.exe" --self-test
if errorlevel 1 (
  echo [ERROR] EXE build failed. Check the output above.
  pause
  popd
  exit /b 1
)
echo.
echo [OK] Build complete: dist\RE-MediaOverlay.exe
echo This EXE is built from the included Python source modules.
pause
popd
exit /b 0
