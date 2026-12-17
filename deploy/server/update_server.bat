@echo off
rem Update the server from the latest D:\webapps\cms\releases\cms_*.zip (Run as administrator)
rem Test system:  update_server.bat -Service Python-CMSTest
rem Rollback:     update_server.bat -Zip "D:\webapps\cms\releases\backup_YYYYMMDD_HHMM.zip"
chcp 65001 >nul
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0update_server.ps1" %*
pause
