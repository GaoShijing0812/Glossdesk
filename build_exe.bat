@echo off
REM Build a standalone GlossDesk.exe with PyInstaller (Windows).
REM Uses the PyCharm Python 3.13 environment where project deps are installed.
set "PY=D:\PyCharm 2025.1.3.1\python.exe"

echo [1/2] Installing PyInstaller...
"%PY%" -m pip install --upgrade pyinstaller || goto :err

echo [2/2] Building exe...
"%PY%" -m PyInstaller --noconfirm --clean --windowed --name GlossDesk ^
  --collect-all rapidocr_onnxruntime ^
  --collect-all onnxruntime ^
  --collect-all cv2 ^
  --add-data "glossdesk\blocklist.txt;glossdesk" ^
  main.py || goto :err

echo.
echo Built: dist\GlossDesk\GlossDesk.exe
goto :eof

:err
echo Build failed.
exit /b 1
