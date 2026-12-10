@echo off
chcp 65001 >nul
title Akilli Guvenlik Kamerasi
cd /d "%~dp0"
echo ============================================
echo   Akilli Guvenlik Kamerasi
echo ============================================

rem ---------------------------------------------------------------
rem  1) STM32 kartini programla
rem     a) STM32CubeIDE veya STM32CubeProgrammer kuruluysa ST-LINK ile
rem     b) Hicbiri yoksa: kart USB'de "NOD_G491RE" diski olarak gorunur,
rem        .bin dosyasi o diske kopyalanir (surukle-birak programlama)
rem ---------------------------------------------------------------
set "CLI="
for /d %%D in ("C:\ST\STM32CubeIDE_*") do (
  for /f "delims=" %%F in ('dir /b /s "%%D\STM32_Programmer_CLI.exe" 2^>nul') do set "CLI=%%F"
)
if not defined CLI if exist "C:\Program Files\STMicroelectronics\STM32Cube\STM32CubeProgrammer\bin\STM32_Programmer_CLI.exe" set "CLI=C:\Program Files\STMicroelectronics\STM32Cube\STM32CubeProgrammer\bin\STM32_Programmer_CLI.exe"

if defined CLI (
  echo [1/2] Kart ST-LINK ile programlaniyor: firmware\GuvenlikAlarm.bin
  "%CLI%" -c port=SWD -w "firmware\GuvenlikAlarm.bin" 0x08000000 -v -rst -q
  if errorlevel 1 goto hata_kart
  goto python
)

set "NOD="
for /f "usebackq delims=" %%L in (`powershell -NoProfile -Command "(Get-CimInstance Win32_LogicalDisk | Where-Object VolumeName -like 'NOD_*' | Select-Object -First 1).DeviceID"`) do set "NOD=%%L"
if defined NOD (
  echo [1/2] Kart surukle-birak ile programlaniyor: %NOD%
  copy /y "firmware\GuvenlikAlarm.bin" "%NOD%\" >nul
  if errorlevel 1 goto hata_kart
  echo       Kart kendini programliyor, 8 sn bekleniyor...
  ping -n 9 127.0.0.1 >nul
  goto python
)
echo [UYARI] Kart bulunamadi. USB kablosunu takin. Kart programlanmadan devam ediliyor.

:python
rem ---------------------------------------------------------------
rem  2) Python sanal ortami (venv) yoksa kur, sonra uygulamayi baslat
rem ---------------------------------------------------------------
if exist "venv\Scripts\python.exe" goto calistir
set "PY=python"
where python >nul 2>nul || set "PY=py"
where %PY% >nul 2>nul || goto hata_python
echo [KURULUM] Sanal ortam (venv) olusturuluyor...
%PY% -m venv venv || goto hata_python
"venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
  echo [KURULUM] Sabit surumler bu Python'a uymadi, uyumlu surumler kuruluyor...
  "venv\Scripts\python.exe" -m pip install opencv-python pyserial pymongo montydb
)

:calistir
echo [2/2] Uygulama baslatiliyor...
"venv\Scripts\python.exe" app\main.py %*
pause
exit /b 0

:hata_kart
echo [HATA] Kart programlanamadi. USB kablosunu cikarip takin, tekrar deneyin.
pause
exit /b 1

:hata_python
echo [HATA] Python bulunamadi. https://www.python.org adresinden Python kurun
echo        (kurarken "Add python.exe to PATH" kutusunu isaretleyin).
pause
exit /b 1