# ติดตั้ง CMS บนเซิร์ฟเวอร์จริง

ใช้รูปแบบเดียวกับระบบเครื่องราชฯ (`royal_web`): IIS (URL Rewrite + ARR) → waitress (`serve.py`) → Windows Service ด้วย NSSM

ปลายทาง: `https://erpcore.swu.ac.th/cms/` → IIS (ตัด `/cms` ออก) → `127.0.0.1:5007/` → service `Python-CMS`

```
D:\webapps\cms\
├── CMS\        โค้ด (แตกจาก releases\cms_*.zip) + .env + db.sqlite3 + var\ + venv\
├── releases\   cms_<วันเวลา>.zip และ backup_<วันเวลา>.zip
└── logs\       waitress-stdout.log / waitress-stderr.log
```

ต่างจาก royal_web:
- ข้อมูลธุรกิจอยู่ใน SQL Server `SWU_contract` เดิม ไม่มี `migrate_royal` และสคริปต์ deploy ไม่แตะ SQL Server เลย
- `db.sqlite3` เก็บแค่ผู้ใช้ Django และ session (ผู้ใช้ถูกสร้างใหม่ตอนล็อกอินผ่าน LDAP) **ไม่ต้องคัดลอกจากเครื่องพัฒนา** ให้ `migrate` สร้างใหม่บนเซิร์ฟเวอร์
- venv อยู่ใน `CMS\venv` (สคริปต์ยังรองรับ venv ระดับบน `D:\webapps\cms\venv` แบบ royal_web ด้วย)
- rule ของ IIS ใช้ได้สองแบบ ต้องตั้ง `.env` ให้ตรงกับ rule
  - ตัด prefix แบบระบบอื่นบน erpcore (`url="http://127.0.0.1:5007/{R:1}"`) → ตั้ง `DJANGO_PROXY_STRIPS_PREFIX=True` **(เครื่องจริงใช้แบบนี้)**
  - ส่ง path เต็ม `/cms/...` (`url="http://127.0.0.1:5007/cms/{R:1}"`) → ไม่ต้องตั้ง (ค่าเริ่มต้น False)
- port 5007 (ระบบทดสอบ 5011) เพราะ 5005/5006 เป็นของ royal_web
- zip สร้างด้วย `git archive` จึงมีเฉพาะไฟล์ที่ commit แล้ว ต้อง commit ก่อน publish ทุกครั้ง

---

## 0. เตรียมเครื่อง (ครั้งแรกครั้งเดียว)

| ต้องมี | ตรวจ |
|---|---|
| Python 64-bit รุ่นเดียวกับเครื่องพัฒนา (ตอนนี้ 3.14) | `py -3.14 --version` |
| ODBC Driver 17 for SQL Server (หรือ 18 แล้วตั้ง `DB_ODBC_DRIVER` และ `DB_TRUST_SERVER_CERT=True` ถ้า certificate ของ SQL Server ไม่ผ่านการตรวจ) | `Get-OdbcDriver` |
| NSSM ที่ `C:\Tools\NSSM\nssm.exe` (หรืออยู่ใน PATH) | `C:\Tools\NSSM\nssm.exe version` |
| IIS + URL Rewrite + Application Request Routing (ARR) | IIS Manager มีไอคอน URL Rewrite |
| เครื่องต่อ SQL Server (1433) และ LDAP บัวศรี (389) ได้ | `Test-NetConnection <DB_HOST> -Port 1433` |

NSSM ยังไม่มี: หาจาก service ที่มีอยู่ก่อน `Get-CimInstance Win32_Service | Where-Object PathName -like '*nssm*' | Select-Object Name, PathName`
ถ้าไม่เจอ ดาวน์โหลด `nssm-2.24.zip` จาก https://nssm.cc/download แล้ววาง `win64\nssm.exe` ไว้ที่ `C:\Tools\NSSM\nssm.exe`
ARR: IIS Manager > (ชื่อเครื่อง) > Application Request Routing Cache > Server Proxy Settings ติ๊ก **Enable proxy** (ครั้งเดียว)

## 1. ทำไฟล์เวอร์ชันและวางโค้ด

เครื่องพัฒนา (branch ที่จะขึ้น เช่น `release/2026-12` และ commit ครบแล้ว):
```
deploy\server\publish.bat
```
ครั้งแรกบนเครื่องพัฒนาต้อง `.\venv\Scripts\python.exe -m pip install -r requirements.txt` (ลง Tailwind CLI ไว้ build CSS ไม่ต้องมี Node.js) -- publish จะ build `static/meters/css/tailwind.css` ใหม่
และหยุดถ้าไฟล์เปลี่ยน (มี class ใหม่ที่ยังไม่ commit) เซิร์ฟเวอร์ไม่ต้องมี Node และไม่ต้องออกอินเทอร์เน็ตเพื่อโหลด Tailwind
ได้ `releases\cms_<วันเวลา>.zip` (มี `VERSION.txt` บอก branch/commit) คัดลอกไปที่ `D:\webapps\cms\releases\`
ครั้งแรก: แตก zip ไปที่ `D:\webapps\cms\CMS\` เอง (ครั้งต่อไปใช้ `update_server.bat`)

## 2. สร้าง venv และติดตั้ง package

```
cd /d D:\webapps\cms\CMS
py -3.14 -m venv venv
venv\Scripts\python.exe -m pip install --upgrade pip
venv\Scripts\python.exe -m pip install -r requirements.txt
```
เซิร์ฟเวอร์ออกอินเทอร์เน็ตไม่ได้: บนเครื่องที่ออกได้ `pip download -r requirements.txt -d wheels` แล้วคัดลอกไปติดตั้งด้วย
`pip install --no-index --find-links wheels -r requirements.txt`

## 3. ตั้งค่า .env

คัดลอก `CMS\.env.example` เป็น `CMS\.env` แล้วแทนค่า `CHANGE-ME` ทุกบรรทัด (ฐาน PRD, LDAP, ชื่อเซิร์ฟเวอร์)
ค่าที่ต้องตรงกับเครื่องจริง: `DJANGO_SCRIPT_NAME=/cms`, `DJANGO_PROXY_STRIPS_PREFIX=True`, `WAITRESS_PORT=5007`,
`DJANGO_ALLOWED_HOSTS` และ `DJANGO_CSRF_TRUSTED_ORIGINS=https://erpcore.swu.ac.th` (ไม่มี `/cms` และ `/` ท้าย)
สร้าง SECRET_KEY: `D:\webapps\cms\CMS\venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(50))"`
ตรวจ `CMS_ADMIN_GROUP_IDS` ว่า GroupId ผู้ดูแลระบบบน PRD ตรงกับ DEV หรือไม่

## 4. ป้องกันรหัสผ่าน (Command Prompt แบบ Run as administrator)

```
cd /d D:\webapps\cms\CMS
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
cd /d D:\webapps\cms\CMS
venv\Scripts\python.exe manage.py migrate
venv\Scripts\python.exe manage.py collectstatic --noinput
venv\Scripts\python.exe manage.py check --deploy
```
`migrate` สร้างเฉพาะตารางของ Django ใน `db.sqlite3` ไม่แตะ SQL Server
`serve.py` **ไม่** รัน `collectstatic` ให้ -- ทุกครั้งที่ไฟล์ใน `static/` เปลี่ยนต้องรันเอง (หรือใช้ `update_server.bat`)

## 7. ลง Windows Service

ทดสอบด้วยมือก่อน: `venv\Scripts\python.exe serve.py` แล้วเปิด `http://127.0.0.1:5007/login/` บนเซิร์ฟเวอร์
(เมื่อ `DJANGO_PROXY_STRIPS_PREFIX=True` ไม่มี `/cms` นำหน้า) เห็นหน้าเข้าสู่ระบบแล้วกด Ctrl+C ปิด

```
cd /d D:\webapps\cms\CMS
deploy\server\install_service.bat
C:\Tools\NSSM\nssm.exe start Python-CMS
C:\Tools\NSSM\nssm.exe status Python-CMS          (ต้องได้ SERVICE_RUNNING)
```
หรือใช้หน้าจอ: `C:\Tools\NSSM\nssm.exe install Python-CMS` แล้วกรอก Path = `D:\webapps\cms\CMS\venv\Scripts\python.exe`,
Startup directory = `D:\webapps\cms\CMS`, Arguments = `serve.py`, แท็บ I/O ใส่ไฟล์ใน `D:\webapps\cms\logs\`
ดูค่าของ service อื่นเพื่อเทียบ: `C:\Tools\NSSM\nssm.exe edit <ชื่อ service>` (ปิดด้วย X อย่ากด Edit service)

## 8. เพิ่ม rule ใน IIS

เปิด `web.config` ของเว็บไซต์ (ตัวเดียวกับที่มี rule ของ royal_web) แล้วเพิ่ม rule `CMS Reverse Proxy` จาก
`CMS\deploy\server\iis_rewrite_rule.xml` ใต้ `<system.webServer><rewrite><rules>`
ถ้า IIS ยังไม่อนุญาต server variable `HTTP_X_FORWARDED_PROTO` / `HTTP_X_FORWARDED_FOR` ให้เพิ่มที่ URL Rewrite > View Server Variables (royal_web เพิ่มไว้แล้ว)

## 9. ทดสอบหลังติดตั้ง

1. `https://erpcore.swu.ac.th/cms/` เห็นหน้าเข้าสู่ระบบ มีโลโก้ ฟอนต์ และสีครบ (static โหลดได้) ไม่มีป้าย DEV
2. ล็อกอินด้วยบัวศรีไอดี เห็นเมนูตามสิทธิ์ K2
3. หน้าประวัติการใช้งาน รายการ "เข้าสู่ระบบ" แสดง IP เครื่องผู้ใช้ (ไม่ใช่ 127.0.0.1)
4. เปิดหน้ามิเตอร์ ใบแจ้งหนี้ (พิมพ์ได้ 1 หน้า A4) อัตรา CT และหน้าพื้นที่
5. ดาวน์โหลด Excel ได้ / อัปโหลด Excel ถึงขั้นตรวจสอบ (ยังไม่กดยืนยัน)
6. `services.msc` → `CMS Contract Management (Python-CMS)` Startup Type เป็น Automatic

## อัปเดตเวอร์ชันภายหลัง

1. เครื่องพัฒนา: commit แล้ว `deploy\server\publish.bat` คัดลอก zip ไป `D:\webapps\cms\releases\`
   ถ้าต้องปิดระบบ: ประกาศล่วงหน้าบนเซิร์ฟเวอร์ `venv\Scripts\python.exe manage.py maintenance announce "2026-12-14 08:00" "2026-12-14 12:00" --message "..."` (แถบประกาศขึ้น 3 วันก่อน หายเองเมื่อถึงเวลา ยกเลิกด้วย `maintenance announce off`)
2. ถ้ามีสคริปต์ฐานข้อมูลรอบนั้น: ปิดปรับปรุงก่อน `venv\Scripts\python.exe manage.py maintenance on --message "ปรับปรุงระบบ"` แล้วให้ DBA รัน
3. เซิร์ฟเวอร์: `D:\webapps\cms\CMS\deploy\server\update_server.bat` (Run as administrator)
   สำรองโค้ดเดิม (รวม .env/db.sqlite3 ไม่รวม venv) เป็น `releases\backup_<วันเวลา>.zip` → หยุด service → แตกเวอร์ชันใหม่ (ไม่ทับ .env, db.sqlite3, var\, venv\)
   → pip / migrate / collectstatic / check → เปิด service และตรวจว่าเว็บตอบ
4. เปิดระบบ: `manage.py maintenance off`
5. ย้อนกลับ: `update_server.bat -Zip "D:\webapps\cms\releases\backup_<วันเวลา>.zip"` (ย้อนเฉพาะโค้ด สคริปต์ฐานข้อมูลใช้ไฟล์ rollback ในโฟลเดอร์นั้น)

แก้แค่ `.env`: `C:\Tools\NSSM\nssm.exe restart Python-CMS` (ค่าใน `.env` ถูกอ่านตอนเริ่ม service เท่านั้น)

## ระบบทดสอบบนเซิร์ฟเวอร์ (ไม่บังคับ)

รันคู่กับระบบจริง: `/cms-test/` → port 5011 → service `Python-CMSTest` → ฐาน DEV
```
D:\webapps\cms-test\CMS   (แตก zip ชุดเดียวกัน + venv\ ตามขั้นที่ 2)
```
`.env` ต่างจากระบบจริง: ค่าฐาน DEV, `DJANGO_SCRIPT_NAME=cms-test`, `WAITRESS_PORT=5011`, `CMS_ENVIRONMENT=TEST`, SECRET_KEY ใหม่
ติดตั้ง: `deploy\server\install_service.bat Python-CMSTest` และ rule `CMS Test Reverse Proxy`
อัปเดต: `D:\webapps\cms-test\CMS\deploy\server\update_server.bat -Service Python-CMSTest` ลองบนระบบทดสอบก่อนเสมอ

## แก้ปัญหา

| อาการ | ดูที่ |
|---|---|
| 502 | service หยุด: `C:\Tools\NSSM\nssm.exe status Python-CMS` และ `D:\webapps\cms\logs\waitress-stderr.log` |
| 404 ทุกหน้า | `DJANGO_SCRIPT_NAME` ไม่ตรงกับ path ใน rule IIS หรือ port ใน rule ไม่ตรงกับ `WAITRESS_PORT` |
| ERR_TOO_MANY_REDIRECTS | rule ของ IIS ตัด `/cms` ออกแต่ `.env` ไม่ได้ตั้ง `DJANGO_PROXY_STRIPS_PREFIX=True` (หรือกลับกัน) แก้แล้วรีสตาร์ท service และลบ cookie |
| เครื่องพัฒนา `runserver` วน redirect | `.env` ในเครื่องพัฒนามี `DJANGO_PROXY_STRIPS_PREFIX=True` -- ค่านี้ใช้บนเซิร์ฟเวอร์เท่านั้น |
| หน้าเว็บไม่มีสี/ฟอนต์ หรือ static ได้ 302 | ยังไม่ได้ `collectstatic` |
| 400 Bad Request | ชื่อเซิร์ฟเวอร์ไม่อยู่ใน `DJANGO_ALLOWED_HOSTS` |
| 403 CSRF ตอนกดปุ่ม | `DJANGO_CSRF_TRUSTED_ORIGINS` ไม่ตรงกับที่อยู่ที่เปิด (http/https) |
| ล็อกอินแล้วเด้งกลับหน้าเข้าสู่ระบบ | เปิดผ่าน http แต่ตั้ง `DJANGO_HTTPS=True` |
| ล็อกอินบัวศรีไม่ได้ | เครื่องต่อ LDAP ไม่ได้ หรือ `LDAP_*` ใน .env ผิด |
| ล็อกอินไม่ได้ log มี `IM002 Data source name not found` | เครื่องไม่มี ODBC Driver ชื่อตาม `DB_ODBC_DRIVER` ดูด้วย `Get-OdbcDriver` |
| ล็อกอินไม่ได้ log มี `certificate chain was issued by an authority that is not trusted` | ใช้ Driver 18 -- ตั้ง `DB_TRUST_SERVER_CERT=True` แล้วรีสตาร์ต service |
| ถอดรหัส DB_PASSWORD_ENC ไม่ได้ | `.env` คัดลอกมาจากเครื่องอื่น ให้รัน `encrypt_db_password.bat --ask` ใหม่ |
| `nssm` is not recognized | NSSM ไม่อยู่ใน PATH ใช้ path เต็ม `C:\Tools\NSSM\nssm.exe` (ดูขั้นที่ 0) |
| ลบ log ใน SQL Server แล้วค้าง | มี `BEGIN TRAN` ค้างในแท็บ SSMS อื่น -- `SELECT @@TRANCOUNT` แล้ว `ROLLBACK`/`COMMIT` ในแท็บนั้น |
| log ของแอป | `D:\webapps\cms\CMS\var\logs\cms.log` |
