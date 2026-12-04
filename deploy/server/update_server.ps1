# อัปเดต CMS บนเซิร์ฟเวอร์จากไฟล์เวอร์ชันล่าสุดใน D:\webapp\cms\releases (Run as administrator) -- แบบเดียวกับ royal_web
#   1. สำรองโค้ดปัจจุบัน (รวม .env และ db.sqlite3) เป็น releases\backup_<วันเวลา>.zip
#   2. หยุด service แล้วแตกไฟล์เวอร์ชันใหม่ทับ app\ (ไม่แตะ .env, db.sqlite3 และ var\)
#   3. ติดตั้ง package, migrate (เฉพาะ SQLite ของ Django), collectstatic, check แล้วเปิด service และตรวจว่าเว็บตอบ
# สคริปต์นี้ไม่แตะ SQL Server -- สคริปต์ใน deploy\2026-* ต้องให้ DBA รันเองก่อนอัปเดตโค้ด
# ย้อนกลับ: รันอีกครั้งพร้อม -Zip <ไฟล์ backup_...zip หรือ cms_...zip เวอร์ชันเก่า>
param([string]$Zip = "", [string]$Service = "Python-CMS")
$ErrorActionPreference = "Stop"
$app = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$root = Split-Path -Parent $app
$releases = Join-Path $root "releases"
$py = Join-Path $root "venv\Scripts\python.exe"
if (-not (Test-Path $py)) { throw "ไม่พบ $py (สร้าง venv ตาม DEPLOY.md ขั้นที่ 2)" }
$nssm = if (Test-Path "C:\Tools\NSSM\nssm.exe") { "C:\Tools\NSSM\nssm.exe" } else { "nssm" }

if (-not $Zip) {
    $latest = Get-ChildItem $releases -Filter "cms_*.zip" | Sort-Object Name | Select-Object -Last 1
    if (-not $latest) { throw "ไม่พบไฟล์ cms_*.zip ใน $releases" }
    $Zip = $latest.FullName
}
Write-Host "เวอร์ชันที่จะติดตั้ง: $Zip"

$stamp = Get-Date -Format "yyyyMMdd_HHmm"
$backup = Join-Path $releases "backup_$stamp.zip"
Write-Host "1/5 สำรองโค้ดปัจจุบัน -> $backup"
$items = Get-ChildItem $app -Force | Where-Object { $_.Name -notin @("staticfiles", "var", "__pycache__") }
Compress-Archive -Path $items.FullName -DestinationPath $backup -Force

Write-Host "2/5 หยุด service $Service"
& $nssm stop $Service | Out-Null

Write-Host "3/5 แตกไฟล์เวอร์ชันใหม่"
$tmp = Join-Path $env:TEMP "cms_update_$stamp"
Expand-Archive -Path $Zip -DestinationPath $tmp -Force
foreach ($keep in @(".env", "db.sqlite3", "var")) { Remove-Item -Recurse (Join-Path $tmp $keep) -ErrorAction SilentlyContinue }
robocopy $tmp $app /E /NFL /NDL /NJH /NJS /NP | Out-Null
if ($LASTEXITCODE -ge 8) { & $nssm start $Service | Out-Null; throw "คัดลอกไฟล์ไม่สำเร็จ ($LASTEXITCODE) เปิด service เวอร์ชันเดิมแล้ว" }
Remove-Item -Recurse -Force $tmp

Write-Host "4/5 ติดตั้ง package / migrate / collectstatic / check"
Push-Location $app
try {
    foreach ($cmd in @(
        @("-m", "pip", "install", "-q", "-r", "requirements.txt"),
        @("manage.py", "migrate", "--noinput"),
        @("manage.py", "collectstatic", "--noinput"),
        @("manage.py", "check")
    )) {
        & $py @cmd | Out-Null
        if ($LASTEXITCODE) { throw "คำสั่ง $($cmd -join ' ') ไม่สำเร็จ -- service ยังหยุดอยู่ ย้อนกลับด้วย update_server.bat -Zip `"$backup`"" }
    }
} finally { Pop-Location }

Write-Host "5/5 เปิด service $Service"
& $nssm start $Service | Out-Null
Start-Sleep 5
try {
    $envFile = Join-Path $app ".env"
    $portMatch = Select-String -Path $envFile -Pattern "^\s*WAITRESS_PORT\s*=\s*(\d+)"
    $port = if ($portMatch) { $portMatch.Matches[0].Groups[1].Value } else { "5010" }
    $prefixMatch = Select-String -Path $envFile -Pattern "^\s*DJANGO_SCRIPT_NAME\s*=\s*(\S+)"
    $prefix = if ($prefixMatch) { "/" + $prefixMatch.Matches[0].Groups[1].Value.Trim("/") } else { "" }
    $code = (Invoke-WebRequest "http://127.0.0.1:$port$prefix/login/" -UseBasicParsing).StatusCode
    Write-Host "เว็บตอบ $code - อัปเดตเสร็จ ($(Split-Path $Zip -Leaf))"
} catch {
    Write-Host "เว็บยังไม่ตอบ ดู log ที่ $root\logs\waitress-stderr.log  ย้อนกลับ: update_server.bat -Zip `"$backup`""
}
