@echo off
rem Install the Windows Service with NSSM (Run as administrator)
rem   install_service.bat                -> service Python-CMS (production)
rem   install_service.bat Python-CMSTest -> service Python-CMSTest (test system on DBDEV)
rem Layout: D:\webapps\cms\CMS (code + venv\)  D:\webapps\cms\logs
chcp 65001 >nul

set SVC=%~1
if "%SVC%"=="" set SVC=Python-CMS

set NSSM=
if exist "C:\Tools\NSSM\nssm.exe" set NSSM=C:\Tools\NSSM\nssm.exe
if not defined NSSM for /f "delims=" %%I in ('where nssm 2^>nul') do if not defined NSSM set NSSM=%%I
if not defined NSSM (echo ไม่พบ nssm.exe -- วางไว้ที่ C:\Tools\NSSM\nssm.exe ดู DEPLOY.md ขั้นที่ 0 & pause & exit /b 1)

set APP=%~dp0..\..
for %%I in ("%APP%") do set APP=%%~fI
for %%I in ("%APP%\..") do set ROOT=%%~fI

rem venv อยู่ในโฟลเดอร์โค้ด (เครื่องจริง) หรือโฟลเดอร์ระดับบน (โครงแบบ royal_web)
set PY=%APP%\venv\Scripts\python.exe
if not exist "%PY%" set PY=%ROOT%\venv\Scripts\python.exe
if not exist "%PY%" (echo ไม่พบ venv ที่ %APP%\venv หรือ %ROOT%\venv & pause & exit /b 1)

set LOGS=%ROOT%\logs
if not exist "%LOGS%" mkdir "%LOGS%"

echo Installing service: %SVC% ...
echo   python: %PY%
echo   app:    %APP%
"%NSSM%" install %SVC% "%PY%"
"%NSSM%" set %SVC% AppParameters "serve.py"
"%NSSM%" set %SVC% AppDirectory "%APP%"
"%NSSM%" set %SVC% DisplayName "CMS Contract Management (%SVC%)"
"%NSSM%" set %SVC% Description "Waitress WSGI server for CMS"
"%NSSM%" set %SVC% Start SERVICE_AUTO_START
"%NSSM%" set %SVC% AppStdout "%LOGS%\waitress-stdout.log"
"%NSSM%" set %SVC% AppStderr "%LOGS%\waitress-stderr.log"
"%NSSM%" set %SVC% AppRotateFiles 1
"%NSSM%" set %SVC% AppRotateBytes 10485760

echo.
echo ติดตั้ง Service %SVC% เรียบร้อยแล้ว
echo เริ่มต้น service: "%NSSM%" start %SVC%
pause
