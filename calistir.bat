@echo off
chcp 65001 >nul
title Akilli Guvenlik Kamerasi
cd /d "%~dp0"
echo ============================================
echo   Akilli Guvenlik Kamerasi
echo ============================================

rem --- 1) STM32 kartini programla (STM32CubeIDE ile gelen ST programlayici) ---
set "CLI="
for /d %%D in ("C:\ST\STM32CubeIDE_*") do (
  for /f "delims=" %%F in ('dir /b /s "%%D\STM32_Programmer_CLI.exe" 2^>nul') do set "CLI=%%F"
)
if not defined CLI (
  echo [UYARI] STM32CubeIDE bulunamadi, kart programlama atlandi.
) else (
  echo [1/2] Kart programlaniyor: firmware\GuvenlikAlarm.bin
  "%CLI%" -c port=SWD -w "firmware\GuvenlikAlarm.bin" 0x08000000 -v -rst -q
  if errorlevel 1 (
    echo [HATA] Kart programlanamadi. USB kablosunu kontrol edin.
    pause
    exit /b 1
  )
)

rem --- 2) Python uygulamasini venv ile baslat ---
if not exist "venv\Scripts\python.exe" (
  echo [KURULUM] Sanal ortam olusturuluyor...
  python -m venv venv
  "venv\Scripts\python.exe" -m pip install -r requirements.txt
)
echo [2/2] Uygulama baslatiliyor...
"venv\Scripts\python.exe" app\main.py %*
pause
