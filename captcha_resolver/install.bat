@echo off
setlocal
cd /d "%~dp0"

echo [1/3] Node.js 20+ kontrol ediliyor...
where node >nul 2>nul || (echo HATA: Node.js 20 veya uzeri kurulu olmali.& exit /b 1)
node -e "if(Number(process.versions.node.split('.')[0])<20) process.exit(1)" || (echo HATA: Node.js 20 veya uzeri gerekli.& exit /b 1)

echo [2/3] Node bagimliliklari kuruluyor (node_modules)...
call npm ci --omit=dev --no-audit --no-fund
if errorlevel 1 (echo HATA: npm ci basarisiz.& exit /b 1)

rem onnxruntime-node tum platformlarin ikililerini getirir (~250 MB); yalnizca bu makineninki tutulur.
node -e "const fs=require('fs'),p=require('path'),r=p.join('node_modules','onnxruntime-node','bin');if(fs.existsSync(r))for(const n of fs.readdirSync(r))for(const o of fs.readdirSync(p.join(r,n))){const d=p.join(r,n,o);if(o!==process.platform){fs.rmSync(d,{recursive:true,force:true});continue}for(const a of fs.readdirSync(d))if(a!==process.arch)fs.rmSync(p.join(d,a),{recursive:true,force:true})}"

echo [3/3] Yerel OCR eklentileri kontrol ediliyor...
node -e "require('onnxruntime-node'); require('sharp'); console.log('ONNX Runtime ve Sharp native eklentileri yuklendi.')"
if errorlevel 1 (
  echo HATA: Yerel OCR eklentisi yuklenemedi.
  echo npm ci sirasinda onnxruntime-node ve sharp kurulum scriptlerinin calistigini kontrol edin.
  echo Gerekirse x64 Microsoft Visual C++ 2015-2022 Redistributable kurup install.bat dosyasini yeniden calistirin:
  echo https://aka.ms/vs/17/release/vc_redist.x64.exe
  exit /b 1
)

echo.
echo Kurulum tamamlandi. Model yerel model\pin-ocr.onnx dosyasindan yuklenir; model indirilmez.
echo Baslatmak icin start.bat dosyasini calistirin.
endlocal
