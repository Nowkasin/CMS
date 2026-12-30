# AGENTS.md

เอกสารนี้เป็นแนวทางสำหรับผู้ช่วยเขียนโค้ดและผู้พัฒนาที่ทำงานในโปรเจกต์ CMS นี้ ให้แก้ไขระบบอย่างสม่ำเสมอและไม่กระทบฐานข้อมูลเดิมโดยไม่ตั้งใจ

## เริ่มงานทุกครั้ง

- อ่าน [Worklog](docs/worklog.md) ก่อนเริ่มงาน: สรุประบบ สถานะ PR งานค้าง และบันทึกงานรายครั้ง
- จบงานแต่ละครั้งให้เพิ่มบันทึกใน Worklog (สิ่งที่ทำ การตัดสินใจของผู้ใช้ และสิ่งที่ค้าง) และแก้หัวข้อ "งานค้าง" ให้ตรง

## เอกสารออกแบบระบบ

- [System Design](docs/system-design.md): โครงสร้างระบบ เมนู สิทธิ์ แหล่งข้อมูล และ Workflow ที่ตรวจสอบจากโค้ด
- [UI Guidelines](docs/ui-guidelines.md): Theme รูปแบบหน้าจอ และการใช้ Component กลาง
- เมื่อเปลี่ยนโครงสร้าง สิทธิ์ แหล่งข้อมูล หรือ Workflow ให้ปรับ System Design และเมื่อเปลี่ยนมาตรฐานหน้าจอให้ปรับ UI Guidelines ให้ตรงกับโค้ด

## ภาพรวมระบบ

- ระบบเป็น Django 6 สำหรับจัดการมิเตอร์น้ำ–ไฟ ข้อมูลสัญญา การนำเข้า Excel และการยกเลิกสัญญา
- โค้ดหลักอยู่ในแอป `meters`
- URL อยู่ที่ `meters/urls.py`
- View แยกตามงานอยู่ใน `meters/views/`
- การเข้าถึงข้อมูลธุรกิจอยู่ใน `meters/services/`
- Template อยู่ใน `templates/meters/`
- Static files อยู่ใน `static/meters/`

## ฐานข้อมูล

- ข้อมูลธุรกิจจริง เช่น สัญญา มิเตอร์ พื้นที่ กลุ่มผู้ใช้ และประวัติการทำงาน อยู่ใน SQL Server เดิม
- การเชื่อมต่อ SQL Server ต้องทำผ่าน `meters/services/` และ `pyodbc`
- ห้ามสร้าง แก้ไข หรือลบ Table, View, Stored Procedure, Column, Index หรือข้อมูลใน SQL Server เว้นแต่ผู้ใช้สั่งอย่างชัดเจน
- ห้ามสร้าง Django migration สำหรับตารางธุรกิจเดิม
- ถ้าจำเป็นต้องเขียนข้อมูลธุรกิจ ให้ใช้ Service หรือ Stored Procedure เดิม และใช้ Transaction ตามรูปแบบที่มีอยู่
- ใช้ Query แบบ Parameterized เสมอ ห้ามประกอบ SQL ด้วยค่าจากผู้ใช้
- `db.sqlite3` ใช้สำหรับกลไกภายในของ Django เช่น `auth_user` และ `django_session` เท่านั้น ไม่ใช่ฐานข้อมูลธุรกิจ
- ห้ามลบหรือ Reset `db.sqlite3` โดยไม่ได้รับคำสั่งชัดเจน

## Authentication และสิทธิ์

- ตรวจรหัสผ่านด้วย Buasri LDAP ผ่าน `meters/auth_backend.py`
- ห้ามบันทึกหรือ Log รหัสผ่าน LDAP
- หลัง LDAP ผ่าน ระบบแปลง Buasri ID เป็น `PERSON_ID` ผ่าน `v_sarabun_ess_Person`
- สิทธิ์เข้า CMS อ่านจาก `SysUserGroupAssiciate` และ `SysGroup` ผ่าน `meters/services/access.py`
- การตรวจสิทธิ์จาก SQL Server เป็นการอ่านข้อมูล ห้ามสร้างหรือแก้ไขกลุ่มผู้ใช้จาก Django โดยไม่ได้รับคำสั่ง
- ข้อยกเว้นเดียว (ผู้ใช้สั่ง 2026-12-02): หน้าผู้ดูแลระบบ "สิทธิ์เมนูตามกลุ่ม" (`/admin/permissions/`) เขียน `SysMenuGroupAssociate` ผ่าน `meters/services/group_permissions.py` เท่านั้น จำกัดเฉพาะเมนูในต้นไม้ CMS ถอนสิทธิ์ด้วย `IsActive = 0` ไม่ลบแถว และไม่แก้ `SysGroup` / `SysUserGroupAssiciate` (การเพิ่มคนเข้ากลุ่มยังทำที่ K2) ห้ามเพิ่มจุดเขียนสิทธิ์อื่นนอกจาก service นี้
- ข้อมูลมิเตอร์แยกตามหน่วยงานเจ้าของ (`Contract_meter_ms.Owner_unit`: PHY กายภาพ / SUS ยั่งยืน ค่าว่างถือเป็น PHY) ผู้ใช้ที่ไม่ใช่ผู้ดูแลเห็น แก้ ส่งออก ดาวน์โหลด และนำเข้าได้เฉพาะหน่วยงานของตน ตาม `CUR_DEPT_CD` ที่จับคู่ใน `CMS_OWNER_DEPT_CODES` (5024 = PHY, 5025 = SUS) Query ใหม่ที่อ่านมิเตอร์ต้องรับ `owner_scope(request.session)` จาก `meters/permissions.py` และกรองด้วย `owner_filter_sql` ใน `meters/services/billing.py` (`None` = ผู้ดูแลเห็นทุกหน่วยงาน, set ว่าง = ไม่เห็นเลย) มิเตอร์กายภาพไม่มี CT และเมนูที่ซ่อนตามหน่วยงานอยู่ที่ `UNIT_HIDDEN_MENUS`
- หน้าเว็บทั้งหมดต้องผ่านการล็อกอิน ยกเว้น View ที่ตั้งใจใช้ `@login_not_required`
- อย่าแสดงรายละเอียด Connection String, Password, Secret Key หรือข้อมูลจาก `.env` ในหน้าเว็บหรือ Log

## โครงสร้างโค้ด

- View ทำหน้าที่รับ Request, ตรวจ Input, เรียก Service และส่ง Context ให้ Template
- SQL และกฎที่เกี่ยวข้องกับฐานข้อมูลต้องอยู่ใน `meters/services/` ไม่เขียน SQL ตรงใน View หรือ Template
- Validation ของ Form และไฟล์อัปโหลดให้อยู่ใน `meters/forms.py` หรือ Service ที่เกี่ยวข้อง
- หลีกเลี่ยงการสร้างไฟล์ขนาดใหญ่รวมหลายหน้าที่รับผิดชอบ ให้แยกตาม Feature ตามโครงสร้างปัจจุบัน
- รักษาชื่อ URL, Form field, Session key และ DOM ID ที่ JavaScript ใช้อยู่ เว้นแต่แก้ทุกจุดที่อ้างอิงพร้อมกัน
- เพิ่ม Comment เมื่ออธิบายข้อจำกัดของข้อมูลเดิมหรือเหตุผลที่มองจากโค้ดไม่ออก หลีกเลี่ยง Comment ที่เพียงทวนคำสั่งในโค้ด
- ตัวช่วยที่หลาย View ใช้ร่วมกัน (วันที่ไทย/พ.ศ., แปลงค่าจากฟอร์ม) อยู่ที่ `meters/utils.py` ห้าม import ฟังก์ชันที่ขึ้นต้นด้วย `_` ข้ามไฟล์ View
- `meters/models.py` ตั้งใจว่าง ระบบไม่ใช้ ORM กับตารางธุรกิจ
- หน้า "คำสั่ง SQL ของระบบ" (`/admin/sql/` เฉพาะผู้ดูแลหน่วยงาน `CMS_ANNOUNCE_DEPT_CODES` ไม่ต้องมีคู่มือหรือทัวร์ ผู้ใช้สั่ง 2026-12-25) อ่าน SQL จากโค้ดใน `meters/services/` เอง เมื่อเพิ่มหรือลบฟังก์ชันที่มี SQL ต้องแก้ `FLOWS` ใน `meters/services/sql_catalog.py` (มี Test ตรวจ) และให้ SQL อยู่ในฟังก์ชันระดับโมดูล ส่วนงานนอกเว็บ (F22 → SAP, K2) อยู่ใน `EXTERNAL_FLOWS` ซึ่งต้องแก้เองเมื่อ SP เปลี่ยน ห้ามเปิดให้ดูโค้ด SP ที่ไม่อยู่ในรายการ เพราะฐานเดียวกันมี SP ของระบบอื่นที่จัดการรหัสผ่าน
- Activity log มีช่องทางเท่านี้: `meters/log_middleware.py` (ทุกการกระทำผ่านหน้าเว็บ — เมนูใหม่ให้ลงทะเบียนที่ `REGISTRY`), ในทรานแซกชันเดียวกับงาน (นำเข้า Excel, SP ยกเลิกสัญญา และปลดล็อกเลขอ่านที่ตั้งหนี้แล้ว) และ `meters/signals.py` (เข้า/ออกระบบ, CAPTCHA ผิด, พักล็อกอิน, ล็อกอินจากเครือข่ายใหม่) กับ `meters/scan_guard.py` ที่บันทึกการบล็อกเครื่องมือสแกน การยิงรัว และการโจมตีจากหลายเครื่อง เหตุการณ์ที่ต้องเตือนผู้ดูแลอยู่ใน `SECURITY_ALERT_ACTIONS` View ส่ง id ที่เพิ่งบันทึกให้ middleware ผ่าน `request.activity_result` ไม่ต้องเรียก log เอง
- สิทธิ์เมนูถูกเก็บใน Session ด้วย `store_access_in_session()` ใน `meters/permissions.py` และถูกดึงใหม่จาก K2 ทุก `CMS_ACCESS_REFRESH_SECONDS`
- การกระทำที่เปลี่ยนข้อมูล (รวมถึงล้าง Session อย่าง `restart`) ต้องเป็น POST พร้อม CSRF ห้ามใช้ลิงก์ GET

## Template และรูปแบบหน้าจอ

- หน้าภายในระบบต้อง `{% extends "meters/base.html" %}`
- หน้าล็อกอินเป็นหน้า Standalone และไม่ต้องแสดง Top Nav หรือ Sidebar
- Top Nav อยู่ที่ `templates/meters/partials/top_nav.html`
- Sidebar อยู่ที่ `templates/meters/partials/sidebar.html`
- เมนูหลักอยู่ใน Sidebar ส่วนชื่อระบบ ชื่อผู้ใช้ และปุ่มออกจากระบบอยู่ใน Top Nav ยกเว้นมือถือ (< sm) ที่ Top Nav เหลือ ☰ โลโก้ และปุ่มพาชม ส่วนชื่อ ป้ายบทบาท เมนูผู้ดูแล โหมดสี และออกจากระบบอยู่ในลิ้นชักเมนู (`partials/drawer_user.html`, `partials/drawer_actions.html`)
- ลิงก์เมนูเปิดในแท็บเดิม ห้ามเพิ่ม `target="_blank"` โดยไม่มีเหตุผลจากผู้ใช้
- ใช้สี `brand` ที่กำหนดใน `tailwind.config.js` เป็นสีหลัก
- ใช้ฟอนต์ Prompt จาก `static/meters/webfonts/` และไม่เพิ่มบริการฟอนต์ภายนอก
- ทุกหน้าใช้ `h1` และคำอธิบายสั้นตามความเหมาะสม โดยไม่แสดง Breadcrumb
- Card ใช้พื้นหลังขาว เส้นขอบสีเทา มุมโค้ง และเงาอ่อนให้สม่ำเสมอ
- ตารางที่กว้างต้องมี `overflow-x-auto` และกำหนดความกว้างขั้นต่ำให้คอลัมน์อ่านได้
- คอลัมน์สำหรับงาน CRUD ทั่วไป เช่น แก้ไขมิเตอร์หรือแก้ไข Master ใช้หัวคอลัมน์ `จัดการ` และใช้ปุ่มไอคอนดินสอรูปแบบเดียวกับหน้า Dashboard
- คอลัมน์สำหรับ Workflow หรือการกระทำทางธุรกิจ เช่น บันทึกยกเลิกสัญญา ใช้หัวคอลัมน์ `ดำเนินการ` และใช้ไอคอนพร้อมข้อความที่บอกการกระทำชัดเจน ห้ามใช้ไอคอนดินสอแทน
- ปุ่มไอคอนอย่างเดียวต้องมี `title` และ `aria-label` เสมอ บนมือถือสามารถใช้ไอคอนพร้อมข้อความเพื่อให้เข้าใจง่าย
- Dropdown รายการสั้นต้องใช้ Component กลาง `static/meters/js/custom_select.js` โดยเพิ่ม `data-custom-select` และ `data-custom-select-label` ที่ `<select>` เดิม
- Custom Dropdown ต้องเก็บ `<select>` จริงไว้เป็น Form control และ fallback เมื่อ JavaScript ไม่ทำงาน ห้ามเปลี่ยนไปส่งค่าด้วย Element จำลองเพียงอย่างเดียว
- รายการยาวที่ต้องค้นหา เช่น SubArea ให้ใช้ Searchable Combobox เฉพาะงาน ไม่ใช้ Custom Dropdown รายการสั้น
- URL ที่ไม่มีอยู่และ URL ของเมนูที่ผู้ใช้ไม่มีสิทธิ์ต้องแสดงหน้า `templates/meters/404.html` แบบกลาง เพื่อไม่เปิดเผยว่าหน้านั้นมีอยู่จริง
- บัญชีที่ล็อกอินสำเร็จแต่ไม่ได้รับสิทธิ์เมนูใดเลยให้ใช้ `templates/meters/no_permission.html` แยกจากหน้า 404
- ปิดปรับปรุงระบบใช้หน้า `templates/meters/503.html` (แสดงจาก `meters/maintenance.py`) เป็นหน้า Standalone ห้าม extends `base.html` หรือใช้ session/user/`{% url %}` เพราะต้องแสดงได้ขณะฐานข้อมูลใช้งานไม่ได้ เปิด/ปิดด้วย `manage.py maintenance on|off` ผู้ดูแลดูหน้าเว็บจริงระหว่างปรับปรุงได้ผ่านลิงก์ผ่าน/localhost และหน้าภายในต้องแสดงแถบเตือน `partials/maintenance_banner.html` (รวมอยู่ใน `base.html` แล้ว) ประกาศล่วงหน้าใช้ `manage.py maintenance announce "เริ่ม" "สิ้นสุด" [--message]` (ไฟล์ `var/maintenance_announce.json` แสดงแถบ `partials/maintenance_announce.html` ใน `base.html` และหน้าล็อกอิน 3 วันก่อนเริ่ม) หรือหน้าเว็บ `/admin/announce/` ซึ่งเปิดได้เฉพาะผู้ดูแลระบบที่อยู่หน่วยงาน `CMS_ANNOUNCE_DEPT_CODES` (ค่าเริ่มต้น 5029 ฝ่ายบริหารข้อมูลทรัพยากร อ่านจาก `CUR_DEPT_CD` ตอนล็อกอิน เก็บใน session `cms_dept_code`) ถึงเวลาเริ่มของประกาศ ระบบปิดปรับปรุงให้อัตโนมัติจนถึงเวลาสิ้นสุด (`scheduled_closure` ใน `meters/maintenance.py` ใช้ลิงก์ผ่านจากรหัสในไฟล์ประกาศ) ยกเลิกประกาศ = เปิดระบบทันที
- Stepper ใช้ `templates/meters/stepper.html` และต้องแสดงครบโดยไม่มี Scrollbar
- คู่มือการใช้งานอยู่ที่ `/help/` (`meters/views/help.py` + `templates/meters/help.html`) เนื้อหาแสดงตามสิทธิ์เมนู ภาพสาธิตเป็น CSS animation ใน `partials/help_demo.html` เมื่อเพิ่มหรือเปลี่ยน Flow ของเมนูใด ให้แก้ขั้นตอนใน `HELP_SECTIONS` ด้วย และเมื่อเปลี่ยนสิ่งที่เมนูทำได้ให้แก้ `CAPABILITIES` (หัวข้อ "บัญชีของคุณทำอะไรได้บ้าง")
- ทัวร์พาคลิกอยู่ที่ `static/meters/js/tour.js` อ้าง element ด้วย `data-tour="..."` ใน Template และ ID เดิมของหน้า ห้ามลบหรือเปลี่ยนชื่อ `data-tour` โดยไม่แก้ `tour.js` (มี Test `test_help.py` ตรวจว่าทุก `data-tour` ที่ทัวร์อ้างมีอยู่จริง)
- ออกแบบ Responsive เสมอ บนจอเล็ก Form และปุ่มต้องเรียงลงมาโดยไม่ล้นหน้าจอ
- อย่าเปลี่ยนข้อความทางธุรกิจหรือความหมายของสถานะเพื่อความสวยงามเพียงอย่างเดียว

## Theme สีของระบบ

ใช้ชุดสีนี้เป็นมาตรฐาน และอ้างผ่าน Tailwind class ก่อนเขียนรหัสสีใหม่:

### สีหลักของแบรนด์

- `brand-50` — `#ECFBF5` ใช้เป็นพื้นหลังอ่อนของสถานะที่สำเร็จ พื้นที่ Hover และ Icon background
- `brand-100` — `#D1F5E6` ใช้เป็นเส้นขอบหรือ Focus ring สีอ่อน
- `brand-500` — `#006767` เป็นสีหลักของระบบ ใช้กับปุ่มหลัก เมนูที่ Active และองค์ประกอบสำคัญ
- `brand-600` — `#004F4F` ใช้กับสถานะ Hover ของปุ่มหลักและข้อความเน้น (เข้มกว่า 500 ตัวขาวบนพื้น 9.41:1)
- `brand-700` — `#0A7A4F` ใช้กับข้อความสีเขียวเข้มที่ต้องอ่านบนพื้นหลังอ่อน

### สีป้ายผู้ดูแลระบบ

- `tyrian-600` `#66023C` และ `tyrian-500` `#8F1457` (ม่วงไทเรียน) ใช้กับป้าย "ผู้ดูแลระบบ" เท่านั้น ตัวอักษรขาว มงกุฎทอง ไม่มีขอบ ผิวเงาใช้ `bg-tyrian-gloss shadow-tyrian-gloss`

### สีพื้นผิวและข้อความ

- พื้นหลังหลักใช้ `bg-slate-50` (`#F8FAFC`)
- Top Nav, Sidebar, Card, Form และ Table ใช้พื้นหลังขาว
- เส้นขอบทั่วไปใช้ `border-gray-200`
- หัวข้อหลักใช้ `text-gray-900`
- ข้อความปกติใช้ `text-gray-700` หรือ `text-gray-600`
- คำอธิบายและ Metadata ใช้ `text-gray-500` (4.83:1) ห้ามใช้ `text-gray-400` (2.54:1) หรืออ่อนกว่ากับข้อความ เว้นแต่ placeholder และปุ่มที่ปิดใช้งาน
- ตัวอักษรขั้นต่ำ `text-xs` (12px) ไม่ใช้ `text-[9px]`–`text-[11px]` ในงานใหม่ และไม่ลดความทึบของสีตัวอักษร (เช่น `text-sky-600/70`)
- ปุ่มที่กดได้ต้องมองเห็นตลอด ห้ามซ่อนด้วย `opacity-0` แล้วโผล่เมื่อ hover เพราะจอสัมผัสไม่มี hover
- อย่าใช้สีเทาอ่อนกับข้อความสำคัญจน Contrast ต่ำเกินไป

### สีสถานะ

- สำเร็จหรือเปิดใช้งาน ใช้ `brand-*` หรือ `emerald-*`
- คำเตือนและข้อมูลที่ต้องตรวจสอบ ใช้ `amber-*` หรือ `orange-*`
- ข้อผิดพลาด การปิดใช้งาน และการดำเนินการอันตราย ใช้ `red-*` หรือ `rose-*`
- ข้อมูลมิเตอร์น้ำใช้ `sky-*` ได้เมื่อจำเป็นต้องแยกประเภท
- ข้อมูลมิเตอร์ไฟฟ้าใช้ `amber-*` ได้เมื่อจำเป็นต้องแยกประเภท
- สีสถานะต้องมีข้อความกำกับ ห้ามใช้สีเพียงอย่างเดียวเพื่อสื่อความหมาย

### หน้าล็อกอิน

- พื้นหลังหน้าใช้ `#E5F1EF`
- พื้นหลังฝั่งรูปใช้ `#DFF1EF`
- สีปุ่มและจุดเน้นใช้ `#087F78`
- หน้าล็อกอินสามารถใช้เฉดเฉพาะนี้ได้ แต่ไม่ควรเพิ่มเฉดสีใหม่โดยไม่มีเหตุผล

### กฎการใช้สี

- ใช้สีเดียวกันสำหรับการกระทำชนิดเดียวกันทุกหน้า
- ปุ่มหลักหนึ่งกลุ่มควรมีปุ่มสีแบรนด์เพียงปุ่มเดียว ส่วนปุ่มรองใช้พื้นขาวและเส้นขอบสีเทา
- ห้ามใช้สีแดงกับการกระทำทั่วไป เพราะสีแดงสงวนไว้สำหรับ Error, Delete, Disable หรือคำเตือนสำคัญ
- ก่อนเพิ่มรหัสสีแบบ `#...` ให้ตรวจว่ามี Tailwind token ที่ตรงกับความหมายอยู่แล้วหรือไม่
- เมื่อเปลี่ยน Theme ให้แก้ค่ากลางใน `tailwind.config.js` แล้วรัน `.\tools\build_css.ps1` และปรับเอกสารส่วนนี้ให้ตรงกัน

## การอัปโหลด Excel

- รองรับเฉพาะนามสกุลที่กำหนดใน `meters/forms.py`
- ต้องตรวจนามสกุล ขนาด เนื้อหาไฟล์ และจำนวนแถวก่อน Parse
- ห้ามเชื่อถือชื่อไฟล์หรือนามสกุลเพียงอย่างเดียว
- ข้อมูลจาก Step 1–3 เก็บเป็น Staged data ใน Session และยังไม่ถือว่าบันทึกจริงจนกว่าผู้ใช้ยืนยัน
- ห้ามเปลี่ยน Flow ของ `step1`, `step2`, `step3`, `step4` หรือ `restart` โดยไม่ตรวจผลต่อ Session ทั้งกระบวนการ

## JavaScript และ Static files

- JavaScript เฉพาะหน้าอยู่ใน `static/meters/js/`
- ระบบเปิด Content-Security-Policy (`SECURE_CSP` ใน `config/settings.py`): ห้ามใช้ `onclick`/`onchange`/`javascript:` ในแท็ก ให้ใช้ `data-autosubmit`, `data-confirm-click`, `data-history-back` ฯลฯ ใน `ui.js` และ `<script>` ในหน้าต้องมี `nonce="{{ csp_nonce }}"` ไฟล์จากเว็บอื่นถูกบล็อก ยกเว้น `challenges.cloudflare.com` ของ Turnstile หน้าล็อกอินเมื่อตั้งคีย์แล้ว (`test_security.py` ตรวจ)
- หลีกเลี่ยง Inline JavaScript ใหม่ ถ้าพฤติกรรมมีหลายขั้นตอนหรือใช้ซ้ำได้
- ก่อนเปลี่ยน ID หรือ Class ให้ค้นหาการอ้างอิงใน JavaScript ก่อนเสมอ
- รูปภาพอยู่ใน `static/meters/images/`
- ฟอนต์ Prompt อยู่ใน `static/meters/webfonts/`
- Tailwind ไม่โหลดจาก CDN แล้ว: `static/meters/css/tailwind.css` สร้างจาก `tailwind.config.js` ด้วย `.\tools\build_css.ps1` (Tailwind v3.4.19 แบบไฟล์เดียวผ่าน `pytailwindcss` ใน `requirements.txt` ไม่ต้องมี Node.js) เมื่อเพิ่มหรือเปลี่ยน class ใน Template, JavaScript หรือ Python ต้องรันคำสั่งนี้แล้ว commit ไฟล์ CSS ด้วย ห้ามแก้ไฟล์ CSS ผลลัพธ์ตรง ๆ และห้ามประกอบชื่อ class จากชิ้นส่วน (เช่น `bg-{{ x }}-500`) ถ้าจำเป็นให้เพิ่มใน `safelist`
- เมื่อเพิ่มหรือแก้ JavaScript, CSS, รูปภาพ หรือ Static file ให้รัน `collectstatic` และตรวจว่า Web server ของ Production map ค่า `STATIC_URL` (เช่น `/cms/static/`) ไปยัง `STATIC_ROOT` ถูกต้อง

## การตรวจสอบก่อนส่งงาน

ใช้ Python จาก Virtual Environment ของโปรเจกต์:

```powershell
.\venv\Scripts\python.exe manage.py check
```

รัน Test อัตโนมัติ (mock SQL Server ทั้งหมด ไม่เขียนข้อมูลจริง):

```powershell
.\venv\Scripts\python.exe manage.py test meters
```

เมื่อแก้ Logic ให้เพิ่มหรือแก้ Test ใน `meters/tests/` ด้วย และห้ามเขียน Test ที่ต่อ SQL Server หรือ LDAP จริง

ตรวจปัญหา Whitespace:

```powershell
git diff --check
```

เมื่อเพิ่มหรือแก้ Static files ให้รวบรวมไฟล์ด้วยคำสั่ง:

```powershell
.\venv\Scripts\python.exe manage.py collectstatic --noinput
.\tools\build_css.ps1    
```

เมื่อแก้ Template ให้ตรวจว่า Template Compile ได้ และ Render หน้าที่เกี่ยวข้องเมื่อมี Context พร้อมใช้งาน

เมื่อแก้ Logic การนำเข้า การบันทึก หรือ Query ให้ทดสอบกรณีสำเร็จ ข้อมูลว่าง ข้อมูลผิดรูปแบบ และ Database error ที่เกี่ยวข้อง ห้ามใช้ Production data เพื่อทดลองเขียนข้อมูล

## ขอบเขตการแก้ไข

- รักษาการเปลี่ยนแปลงให้อยู่ในขอบเขตที่ผู้ใช้ขอ
- ห้ามเปลี่ยน `.env`, Secret, Credential หรือค่าการเชื่อมต่อจริงโดยไม่รับคำสั่ง
- ห้ามลบข้อมูล ล้างฐานข้อมูล หรือรันคำสั่งที่เปลี่ยน Schema โดยไม่รับคำสั่งชัดเจน
- ถ้างานเกี่ยวข้องกับฐานข้อมูลแต่ผู้ใช้ขอ “แก้เฉพาะโค้ด” ให้แก้ไฟล์โค้ดเท่านั้น และใช้การตรวจสอบที่ไม่เขียนข้อมูล
- ถ้าพบความไม่แน่นอนเกี่ยวกับชื่อ Table, Column, Stored Procedure หรือกฎธุรกิจ ให้ตรวจจากโค้ดและ Schema แบบอ่านอย่างเดียวก่อน ห้ามเดาแล้วเขียนข้อมูล
