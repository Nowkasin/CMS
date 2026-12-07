# ติดตั้ง CMS บนเซิร์ฟเวอร์จริง

ใช้รูปแบบเดียวกับระบบเครื่องราชฯ (`royal_web`): IIS (URL Rewrite + ARR) → waitress (`serve.py`) → Windows Service ด้วย NSSM

ปลายทาง: `https://<เซิร์ฟเวอร์>/cms/` → IIS → `127.0.0.1:5010/cms/` → service `Python-CMS`

```
D:\webapp\cms\
├── app\        โค้ด (แตกจาก releases\cms_*.zip) + .env + db.sqlite3 + var\
├── venv\       Python virtual environment
├── releases\   cms_<วันเวลา>.zip และ backup_<วันเวลา>.zip
└── logs\       waitress-stdout.log / waitress-stderr.log
```

ต่างจาก royal_web:
- ข้อมูลธุรกิจอยู่ใน SQL Server `SWU_contract` เดิม ไม่มี `migrate_royal` และสคริปต์ deploy ไม่แตะ SQL Server เลย
- `db.sqlite3` เก็บแค่ผู้ใช้ Django และ session (ผู้ใช้ถูกสร้างใหม่ตอนล็อกอินผ่าน LDAP) **ไม่ต้องคัดลอกจากเครื่องพัฒนา** ให้ `migrate` สร้างใหม่บนเซิร์ฟเวอร์
- rule ของ IIS ใช้ได้สองแบบ ต้องตั้ง `.env` ให้ตรงกับ rule
  - ตัด prefix แบบระบบอื่นบน erpcore (`url="http://127.0.0.1:<port>/{R:1}"`) → ตั้ง `DJANGO_PROXY_STRIPS_PREFIX=True`
  - ส่ง path เต็ม `/cms/...` (`url="http://127.0.0.1:<port>/cms{R:1}"`) → ไม่ต้องตั้ง (ค่าเริ่มต้น False)
- port 5010 (ระบบทดสอบ 5011) เพราะ 5005/5006 เป็นของ royal_web
- zip สร้างด้วย `git archive` จึงมีเฉพาะไฟล์ที่ commit แล้ว ต้อง commit ก่อน publish ทุกครั้ง

---

## 0. เตรียมเครื่อง (ครั้งแรกครั้งเดียว)

| ต้องมี | ตรวจ |
|---|---|
| Python 64-bit รุ่นเดียวกับเครื่องพัฒนา (ตอนนี้ 3.14) | `py -3.14 --version` |
| ODBC Driver 17 for SQL Server (หรือ 18 แล้วตั้ง `DB_ODBC_DRIVER` และ `DB_TRUST_SERVER_CERT=True` ถ้า certificate ของ SQL Server ไม่ผ่านการตรวจ) | Control Panel > ODBC Data Sources > Drivers |
| NSSM (`nssm` ใน PATH หรือ `C:\Tools\NSSM\nssm.exe`) | `nssm version` |
| IIS + URL Rewrite + Application Request Routing (ARR) | IIS Manager มีไอคอน URL Rewrite |
| เครื่องต่อ SQL Server (1433) และ LDAP บัวศรี (389) ได้ | `Test-NetConnection <DB_HOST> -Port 1433` |

ถ้าเครื่องเดียวกับ royal_web ข้อ NSSM / IIS / ARR มีอยู่แล้ว
ARR: IIS Manager > (ชื่อเครื่อง) > Application Request Routing Cache > Server Proxy Settings ติ๊ก **Enable proxy** (ครั้งเดียว)

## 1. ทำไฟล์เวอร์ชันและวางโค้ด

เครื่องพัฒนา (branch ที่จะขึ้น เช่น `release/2026-12` และ commit ครบแล้ว):
```
deploy\server\publish.bat
```
ครั้งแรกบนเครื่องพัฒนาต้อง `.\venv\Scripts\python.exe -m pip install -r requirements.txt` (ลง Tailwind CLI ไว้ build CSS ไม่ต้องมี Node.js) -- publish จะ build `static/meters/css/tailwind.css` ใหม่
และหยุดถ้าไฟล์เปลี่ยน (มี class ใหม่ที่ยังไม่ commit) เซิร์ฟเวอร์ไม่ต้องมี Node และไม่ต้องออกอินเทอร์เน็ตเพื่อโหลด Tailwind
ได้ `releases\cms_<วันเวลา>.zip` (มี `VERSION.txt` บอก branch/commit) คัดลอกไปที่ `D:\webapp\cms\releases\`
ครั้งแรก: แตก zip ไปที่ `D:\webapp\cms\app\` เอง (ครั้งต่อไปใช้ `update_server.bat`)

## 2. สร้าง venv และติดตั้ง package

```
cd /d D:\webapp\cms
py -3.14 -m venv venv
venv\Scripts\python.exe -m pip install --upgrade pip
venv\Scripts\python.exe -m pip install -r app\requirements.txt
```
เซิร์ฟเวอร์ออกอินเทอร์เน็ตไม่ได้: บนเครื่องที่ออกได้ `pip download -r requirements.txt -d wheels` แล้วคัดลอกไปติดตั้งด้วย
`pip install --no-index --find-links wheels -r app\requirements.txt`

## 3. ตั้งค่า .env

คัดลอก `app\.env.example` เป็น `app\.env` แล้วแทนค่า `CHANGE-ME` ทุกบรรทัด (ฐาน PRD, LDAP, ชื่อเซิร์ฟเวอร์)
สร้าง SECRET_KEY: `D:\webapp\cms\venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(50))"`
ตรวจ `CMS_ADMIN_GROUP_IDS` ว่า GroupId ผู้ดูแลระบบบน PRD ตรงกับ DEV หรือไม่

## 4. ป้องกันรหัสผ่าน (Command Prompt แบบ Run as administrator)

```
cd /d D:\webapp\cms\app
deploy\server\encrypt_db_password.bat     (DB_PASSWORD -> DB_PASSWORD_ENC ถอดได้เฉพาะเครื่องนี้)
deploy\server\lock_env.bat                (ให้อ่าน .env ได้เฉพาะ Administrators และ SYSTEM)
```

## 5. สคริปต์ฐานข้อมูล (DBA รัน ก่อนเปิดใช้โค้ดใหม่)

แต่ละโฟลเดอร์ใน `deploy\` มี README บอกวิธีรัน ตรวจก่อนว่าโฟลเดอร์ไหนรันบน PRD ไปแล้ว
- `2026-12-meter-ct` → `2026-12-meter-loss` → `2026-12-ct-master` (01 และ 03 -- ไม่รัน 03 จะไม่มีใครเข้าหน้าอัตรา CT ได้)
- `space-dashboard`
- รอบก่อนที่ยังไม่เคยรันบน PRD เช่น `2026-12-invoice-menu`, `2026-12-dishwash-fee` (ตรวจ `2026-11-cms-menu`, `2026-12-activity-log-groups`, `2026-12-meter-billing-columns` ด้วย)
- **ห้าม** รันโฟลเดอร์ `dev-*` บน PRD (ไม่อยู่ใน zip อยู่แล้ว)

## 6. เตรียม Django และไฟล์ static

```
cd /d D:\webapp\cms\app
..\venv\Scripts\python.exe manage.py migrate
..\venv\Scripts\python.exe manage.py collectstatic --noinput
..\venv\Scripts\python.exe manage.py check --deploy
```
`migrate` สร้างเฉพาะตารางของ Django ใน `db.sqlite3` ไม่แตะ SQL Server

## 7. ลง Windows Service

```
cd /d D:\webapp\cms\app
deploy\server\install_service.bat
nssm start Python-CMS
```
ตรวจบนเซิร์ฟเวอร์: `http://127.0.0.1:5010/cms/login/` ต้องเห็นหน้าเข้าสู่ระบบ

## 8. เพิ่ม rule ใน IIS

เปิด `web.config` ของเว็บไซต์ (ตัวเดียวกับที่มี rule ของ royal_web) แล้วเพิ่ม rule `CMS Reverse Proxy` จาก
`app\deploy\server\iis_rewrite_rule.xml` ใต้ `<system.webServer><rewrite><rules>`
ถ้า IIS ยังไม่อนุญาต server variable `HTTP_X_FORWARDED_PROTO` / `HTTP_X_FORWARDED_FOR` ให้เพิ่มที่ URL Rewrite > View Server Variables (royal_web เพิ่มไว้แล้ว)

## 9. ทดสอบหลังติดตั้ง

1. `https://<เซิร์ฟเวอร์>/cms/` เห็นหน้าเข้าสู่ระบบ มีโลโก้ ฟอนต์ และสีครบ (static โหลดได้) ไม่มีป้าย DEV
2. ล็อกอินด้วยบัวศรีไอดี เห็นเมนูตามสิทธิ์ K2
3. เปิดหน้ามิเตอร์ ใบแจ้งหนี้ (พิมพ์ได้ 1 หน้า A4) อัตรา CT และประวัติการใช้งาน
4. ดาวน์โหลด Excel ได้ / อัปโหลด Excel ถึงขั้นตรวจสอบ (ยังไม่กดยืนยัน)

## อัปเดตเวอร์ชันภายหลัง

1. เครื่องพัฒนา: commit แล้ว `deploy\server\publish.bat` คัดลอก zip ไป `D:\webapp\cms\releases\`
2. ถ้ามีสคริปต์ฐานข้อมูลรอบนั้น: ปิดปรับปรุงก่อน `..\venv\Scripts\python.exe manage.py maintenance on --message "ปรับปรุงระบบ"` แล้วให้ DBA รัน
3. เซิร์ฟเวอร์: `D:\webapp\cms\app\deploy\server\update_server.bat` (Run as administrator)
   สำรองโค้ดเดิม (รวม .env/db.sqlite3) เป็น `releases\backup_<วันเวลา>.zip` → หยุด service → แตกเวอร์ชันใหม่ (ไม่ทับ .env, db.sqlite3, var\)
   → pip / migrate / collectstatic / check → เปิด service และตรวจว่าเว็บตอบ
4. เปิดระบบ: `manage.py maintenance off`
5. ย้อนกลับ: `update_server.bat -Zip "D:\webapp\cms\releases\backup_<วันเวลา>.zip"` (ย้อนเฉพาะโค้ด สคริปต์ฐานข้อมูลใช้ไฟล์ rollback ในโฟลเดอร์นั้น)

## ระบบทดสอบบนเซิร์ฟเวอร์ (ไม่บังคับ)

รันคู่กับระบบจริง: `/cms-test/` → port 5011 → service `Python-CMSTest` → ฐาน DEV
```
D:\webapp\cms-test\app   (แตก zip ชุดเดียวกัน)   D:\webapp\cms-test\venv   (ขั้นที่ 2)
```
`.env` ต่างจากระบบจริง: ค่าฐาน DEV, `DJANGO_SCRIPT_NAME=cms-test`, `WAITRESS_PORT=5011`, `CMS_ENVIRONMENT=TEST`, SECRET_KEY ใหม่
ติดตั้ง: `deploy\server\install_service.bat Python-CMSTest` และ rule `CMS Test Reverse Proxy`
อัปเดต: `D:\webapp\cms-test\app\deploy\server\update_server.bat -Service Python-CMSTest` ลองบนระบบทดสอบก่อนเสมอ

## แก้ปัญหา

| อาการ | ดูที่ |
|---|---|
| 502 | service หยุด: `nssm status Python-CMS` และ `D:\webapp\cms\logs\waitress-stderr.log` |
| 404 ทุกหน้า | `DJANGO_SCRIPT_NAME` ไม่ตรงกับ path ใน rule IIS |
| ERR_TOO_MANY_REDIRECTS | rule ของ IIS ตัด `/cms` ออกแต่ `.env` ไม่ได้ตั้ง `DJANGO_PROXY_STRIPS_PREFIX=True` (หรือกลับกัน) แก้แล้วรีสตาร์ท service และลบ cookie |
| หน้าเว็บไม่มีสี/ฟอนต์ | ยังไม่ได้ `collectstatic` |
| 400 Bad Request | ชื่อเซิร์ฟเวอร์ไม่อยู่ใน `DJANGO_ALLOWED_HOSTS` |
| 403 CSRF ตอนกดปุ่ม | `DJANGO_CSRF_TRUSTED_ORIGINS` ไม่ตรงกับที่อยู่ที่เปิด (http/https) |
| ล็อกอินแล้วเด้งกลับหน้าเข้าสู่ระบบ | เปิดผ่าน http แต่ตั้ง `DJANGO_HTTPS=True` |
| ล็อกอินบัวศรีไม่ได้ | เครื่องต่อ LDAP ไม่ได้ หรือ `LDAP_*` ใน .env ผิด |
| ล็อกอินไม่ได้ log มี `IM002 Data source name not found` | เครื่องไม่มี ODBC Driver ชื่อตาม `DB_ODBC_DRIVER` ดูด้วย `Get-OdbcDriver` |
| ล็อกอินไม่ได้ log มี `certificate chain was issued by an authority that is not trusted` | ใช้ Driver 18 -- ตั้ง `DB_TRUST_SERVER_CERT=True` แล้วรีสตาร์ต service |
| ถอดรหัส DB_PASSWORD_ENC ไม่ได้ | `.env` คัดลอกมาจากเครื่องอื่น ให้รัน `encrypt_db_password.bat --ask` ใหม่ |
| log ของแอป | `D:\webapp\cms\app\var\logs\cms.log` |
