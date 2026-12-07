@echo off
rem Uninstall the Windows Service (Run as administrator)
chcp 65001 >nul
set SVC=%~1
if "%SVC%"=="" set SVC=Python-CMS

set NSSM=
if exist "C:\Tools\NSSM\nssm.exe" set NSSM=C:\Tools\NSSM\nssm.exe
if not defined NSSM for /f "delims=" %%I in ('where nssm 2^>nul') do if not defined NSSM set NSSM=%%I
if not defined NSSM (echo ไม่พบ nssm.exe & pause & exit /b 1)

"%NSSM%" stop %SVC%
"%NSSM%" remove %SVC% confirm
echo ถอนการติดตั้ง Service %SVC% เรียบร้อยแล้ว
pause
