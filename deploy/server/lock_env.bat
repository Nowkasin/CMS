@echo off
rem จำกัดสิทธิ์ไฟล์ .env ให้อ่านได้เฉพาะ Administrators และ SYSTEM (บัญชีที่ NSSM ใช้รัน service โดยปริยาย)
rem และบัญชีที่ระบุเพิ่ม (ถ้า service รันด้วยบัญชีอื่น) เช่น  lock_env.bat DOMAIN\svc_cms
rem รันใน Command Prompt แบบ Run as administrator
chcp 65001 >nul

set FILE=%~dp0..\..\.env
if not exist "%FILE%" (echo ไม่พบไฟล์ .env & exit /b 1)

echo กำหนดสิทธิ์ความปลอดภัยให้ %FILE% ...
icacls "%FILE%" /inheritance:r /grant:r "*S-1-5-32-544:F" "*S-1-5-18:F"
if not "%~1"=="" icacls "%FILE%" /grant:r "%~1:R"
icacls "%FILE%"
