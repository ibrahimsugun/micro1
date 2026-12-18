@echo off
setlocal
cd /d "%~dp0"
set HF_HUB_OFFLINE=1
set TRANSFORMERS_OFFLINE=1
set HF_HUB_DISABLE_TELEMETRY=1
if not exist "node_modules" (
  echo HATA: Once install.bat dosyasini calistirin.
  exit /b 1
)
node -e "require('onnxruntime-node'); require('sharp')" >nul 2>nul
if errorlevel 1 (
  echo HATA: OCR icin gereken Windows native eklentisi yuklenemedi.
  echo install.bat dosyasini yeniden calistirin. Sorun surerse x64 Microsoft Visual C++ 2015-2022 Redistributable kurun:
  echo https://aka.ms/vs/17/release/vc_redist.x64.exe
  exit /b 1
)
node server.mjs
endlocal
