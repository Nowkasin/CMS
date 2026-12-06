@echo off
rem Uninstall the Windows Service (Run as administrator)
chcp 65001 >nul
set SVC=%~1
if "%SVC%"=="" set SVC=Python-CMS

set NSSM=nssm
if exist "C:\Tools\NSSM\nssm.exe" set NSSM=C:\Tools\NSSM\nssm.exe

%NSSM% stop %SVC%
%NSSM% remove %SVC% confirm
echo ถอนการติดตั้ง Service %SVC% เรียบร้อยแล้ว
pause
