@echo off
rem Pack the committed code into releases\cms_<date>.zip (run on the development machine)
chcp 65001 >nul
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0publish.ps1" %*
pause
