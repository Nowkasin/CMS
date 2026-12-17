"""
เข้ารหัสรหัสผ่าน SQL Server ใน .env ด้วย Windows DPAPI (ถอดได้เฉพาะเครื่องนี้) -- แบบเดียวกับ royal_web
- ถ้ามีบรรทัด DB_PASSWORD=... จะเข้ารหัสค่านั้นให้เลย
- ถ้าไม่มี (หรือสั่ง --ask) จะถามรหัสผ่านโดยไม่แสดงบนจอ
ผล: แทนบรรทัด DB_PASSWORD ด้วย DB_PASSWORD_ENC (รหัสผ่านตัวจริงจะไม่อยู่ในไฟล์อีก)
ต้องรันบนเครื่องที่จะใช้งานจริง เพราะค่าที่เข้ารหัสใช้ข้ามเครื่องไม่ได้
"""
import getpass
import re
import sys
from pathlib import Path

APP = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(APP))

from meters.dpapi import protect, unprotect  # noqa: E402

path = APP / ".env"
if not path.exists():
    sys.exit(f"ไม่พบ {path}")

raw = path.read_bytes()
bom = raw.startswith(b"\xef\xbb\xbf")
text = raw.decode("utf-8-sig")
nl = "\r\n" if "\r\n" in text else "\n"
lines = text.splitlines()

plain = re.compile(r"^\s*DB_PASSWORD\s*=\s*(.*)$")
enc = re.compile(r"^\s*DB_PASSWORD_ENC\s*=")
current = next((plain.match(x).group(1).strip() for x in lines if plain.match(x)), None)
if current is None or "--ask" in sys.argv:
    current = getpass.getpass("รหัสผ่าน SQL Server: ")
    if current != getpass.getpass("ยืนยันรหัสผ่านอีกครั้ง: "):
        sys.exit("รหัสผ่านไม่ตรงกัน ไม่ได้แก้ไฟล์")
if not current:
    sys.exit("ไม่มีรหัสผ่าน ไม่ได้แก้ไฟล์")

token = protect(current)
assert unprotect(token) == current
lines = [x for x in lines if not plain.match(x) and not enc.match(x)]
idx = next((i + 1 for i, x in enumerate(lines) if re.match(r"^\s*DB_USER\s*=", x)), len(lines))
lines[idx:idx] = [
    "# รหัสผ่านเข้ารหัสด้วย Windows DPAPI ถอดได้เฉพาะเครื่องนี้ (สร้างใหม่ด้วย deploy\\server\\encrypt_db_password.bat)",
    f"DB_PASSWORD_ENC={token}",
]
path.write_bytes((b"\xef\xbb\xbf" if bom else b"") + (nl.join(lines) + nl).encode("utf-8"))
print(f"เข้ารหัสรหัสผ่านใน {path.name} แล้ว (ไม่มีรหัสผ่านตัวจริงในไฟล์อีก)")
