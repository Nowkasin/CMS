# แพ็กโค้ด CMS เป็น zip หนึ่งเวอร์ชัน (บนเครื่องพัฒนา) เก็บไว้ที่ CMS\releases -- แบบเดียวกับ royal_web
# ใช้ git archive: zip มีเฉพาะไฟล์ที่ commit แล้ว จึงไม่มี .env, db.sqlite3, venv, var\, เอกสาร Excel/Word หรือ sql\ ติดไปแน่นอน
# ใช้: deploy\server\publish.bat  แล้วนำ zip ไปวางที่ D:\webapp\cms\releases บนเซิร์ฟเวอร์ แล้วรัน update_server.bat
param([string]$Note = "")
$ErrorActionPreference = "Stop"
$app = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
Push-Location $app
try {
    $branch = git rev-parse --abbrev-ref HEAD
    $commit = git rev-parse --short HEAD
    # CSS ของ Tailwind ต้องตรงกับ class ใน template ที่ commit ไว้ ไม่งั้นบนเซิร์ฟเวอร์บางหน้าจะไม่มีสี
    if (-not (Test-Path "node_modules\.bin\tailwindcss.cmd")) { throw "ยังไม่ได้ติดตั้ง Tailwind: รัน npm install ก่อน" }
    npm run build:css --silent
    if ($LASTEXITCODE) { throw "npm run build:css ล้มเหลว" }
    git diff --quiet HEAD -- static/meters/css/tailwind.css
    if ($LASTEXITCODE) { throw "tailwind.css เปลี่ยนหลัง build (มี class ใหม่) -- commit static/meters/css/tailwind.css แล้ว publish ใหม่" }
    if (git status --porcelain --untracked-files=no) {
        Write-Host "คำเตือน: มีไฟล์ที่แก้แต่ยังไม่ commit -- zip จะมีเฉพาะสิ่งที่ commit แล้ว ($commit)" -ForegroundColor Yellow
    }
    $releases = Join-Path $app "releases"
    New-Item -ItemType Directory -Force $releases | Out-Null
    $stamp = Get-Date -Format "yyyyMMdd_HHmm"
    $name = "cms_$stamp.zip"
    # ASCII เท่านั้น: PowerShell 5.1 ส่งอาร์กิวเมนต์ภาษาไทยให้ git เพี้ยน
    $version = "CMS $stamp branch $branch commit $commit built on $env:COMPUTERNAME $Note"
    # ไม่เอาเครื่องมือฝั่งพัฒนา (.claude, .github), สคริปต์ทดลอง และสคริปต์ SQL ที่ใช้เฉพาะ DEV
    git archive --format=zip -o (Join-Path $releases $name) "--add-virtual-file=VERSION.txt:$version" HEAD -- . `
        ":(exclude).claude" ":(exclude).github" ":(exclude)_t.py" ":(exclude,glob)deploy/dev-*/**"
    if ($LASTEXITCODE) { throw "git archive ล้มเหลว ($LASTEXITCODE)" }
} finally { Pop-Location }
$size = [math]::Round((Get-Item (Join-Path $releases $name)).Length / 1KB)
Write-Host "สร้างเวอร์ชัน $name ($size KB) จาก $branch@$commit ที่ $releases"
Write-Host "ขั้นถัดไป: คัดลอกไฟล์นี้ไปที่ D:\webapp\cms\releases บนเซิร์ฟเวอร์ แล้วรัน D:\webapp\cms\app\deploy\server\update_server.bat (Run as administrator)"
