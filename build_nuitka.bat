@echo off
REM ===========================================================================
REM  MSN Micro - Nuitka ile TEK DOSYA (onefile), native-derlenmis exe.
REM
REM  Neden Nuitka: Python'u C'ye derler -> cikarilacak .pyc / decompile
REM  edilebilir kaynak YOKTUR. PyInstaller'in aksine kaynak kodu geri donmez.
REM
REM  Onefile = tek exe, tum bagimliliklar icinde. Yaninda sadece profiles.ini /
REM  program ayarlari olusur. (Not: onefile acilista Temp'e acildigi icin bazi
REM  antivirusler yanlis-pozitif uyarabilir; kesin cozum kod imzalama.)
REM
REM  Kullanim:   build_nuitka.bat
REM  Cikti:      dist\BirlesikKO.exe  (TEK DOSYA - tek basina calisir)
REM ===========================================================================

setlocal
cd /d "%~dp0"

echo [1/2] Nuitka ve bagimliliklar kuruluyor...
python -m pip install --upgrade nuitka >nul 2>&1

echo [2/2] Derleniyor (bu islem birkac dakika surebilir)...

python -m nuitka ^
  --standalone ^
  --onefile ^
  --enable-plugin=pyqt5 ^
  --windows-console-mode=disable ^
  --windows-icon-from-ico=program.ico ^
  --include-data-dir=app/ui/assets=app/ui/assets ^
  --include-data-dir=app/skills/data=app/skills/data ^
  --include-data-dir=app/templates=app/templates ^
  --include-data-dir=KO_Skill_Icons=KO_Skill_Icons ^
  --include-data-files=interception.dll=interception.dll ^
  --include-data-files=program.png=program.png ^
  --include-data-files=app/services/win_ocr.ps1=app/services/win_ocr.ps1 ^
  --output-dir=dist ^
  --output-filename=BirlesikKO.exe ^
  --company-name="MSN Micro" ^
  --product-name="MSN Micro" ^
  --file-version=1.0.0.0 ^
  --product-version=1.0.0.0 ^
  --python-flag=no_asserts ^
  --python-flag=no_docstrings ^
  --assume-yes-for-downloads ^
  --remove-output ^
  main.py

if errorlevel 1 (
  echo.
  echo HATA: Derleme basarisiz. PACKAGING.md'deki sorun giderme bolumune bakin.
  exit /b 1
)

echo.
echo TAMAM -> dist\BirlesikKO.exe  (TEK DOSYA - tek basina calisir)
endlocal
