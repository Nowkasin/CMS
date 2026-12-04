@echo off
rem เข้ารหัสรหัสผ่าน SQL Server ใน .env (รันบนเครื่องที่ใช้งานจริง) ใส่ --ask เพื่อพิมพ์รหัสผ่านใหม่
chcp 65001 >nul
cd /d "%~dp0..\.."
if exist ..\venv\Scripts\python.exe (
    set PY=..\venv\Scripts\python.exe
) else (
    set PY=venv\Scripts\python.exe
)
%PY% deploy\server\encrypt_db_password.py %*
pause
