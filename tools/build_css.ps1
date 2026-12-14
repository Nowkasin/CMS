# สร้าง static/meters/css/tailwind.css จาก tools/tailwind.input.css + tailwind.config.js
# ใช้ Tailwind CLI แบบไฟล์เดียวผ่าน pytailwindcss (pip) ไม่ต้องมี Node.js
# รันทุกครั้งที่เพิ่มหรือเปลี่ยน class ใน template/JS/Python แล้ว commit ไฟล์ CSS ด้วย:  .\tools\build_css.ps1
# ล็อก Tailwind v3.4.19 ให้ทุกเครื่องได้ CSS เหมือนกัน -- ถ้าเปลี่ยนเวอร์ชันต้องตรวจหน้าจอทั้งระบบ
$ErrorActionPreference = "Stop"
$TailwindVersion = "v3.4.19"
$app = Split-Path -Parent $PSScriptRoot
$cli = Join-Path $app "venv\Scripts\tailwindcss.exe"
if (-not (Test-Path $cli)) {
    throw "ยังไม่ได้ติดตั้ง Tailwind: รัน .\venv\Scripts\python.exe -m pip install -r requirements.txt ก่อน"
}
# pytailwindcss อ่านเวอร์ชันจากตัวแปรนี้ ครั้งแรกจะดาวน์โหลดไฟล์ Tailwind เวอร์ชันนี้จาก GitHub (ต้องออกอินเทอร์เน็ตครั้งเดียว)
$env:TAILWINDCSS_VERSION = $TailwindVersion
Push-Location $app
try {
    # กฎสีโหมดกลางคืนสร้างจาก class ที่ใช้จริง ต้องทำก่อน Tailwind อ่านไฟล์ input
    & (Join-Path $app "venv\Scripts\python.exe") tools/dark_mode_css.py
    if ($LASTEXITCODE) { throw "สร้างกฎโหมดกลางคืนล้มเหลว ($LASTEXITCODE)" }
    & $cli -i tools/tailwind.input.css -o static/meters/css/tailwind.css --minify
    if ($LASTEXITCODE) { throw "build Tailwind ล้มเหลว ($LASTEXITCODE)" }
} finally {
    Pop-Location
}
