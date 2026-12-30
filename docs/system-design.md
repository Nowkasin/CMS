# การออกแบบระบบ CMS

ตรวจสอบจากโค้ดใน working tree วันที่ 27 พฤศจิกายน 2569

เอกสารนี้อธิบายการทำงานที่พบในโค้ด ไม่ได้ยืนยันว่าตารางหรือ Stored Procedure ทุกตัวติดตั้งแล้วในทุกสภาพแวดล้อม การจัดทำเอกสารครั้งนี้ไม่ได้เชื่อมต่อ SQL Server หรือ LDAP และไม่ได้เปลี่ยนข้อมูลหรือ Schema

อ่านร่วมกับ [มาตรฐานหน้าจอ](ui-guidelines.md) และ [กฎการพัฒนา](../AGENTS.md)

## 1. ขอบเขตและโครงสร้าง

ระบบ Django 6 ให้บริการทะเบียนมิเตอร์น้ำ–ไฟ เลขอ่านรายเดือน นำเข้า/ส่งออก Excel ยกเลิกสัญญา ใบแจ้งหนี้ ค่าล้างจาน ข้อมูลพื้นที่และร้านค้า และรายงานพื้นที่เช่า

| ส่วน | หน้าที่ | แหล่งอ้างอิง |
| --- | --- | --- |
| URL และ prefix | ผูกเส้นทางตาม URL_PREFIX ที่ได้จาก DJANGO_SCRIPT_NAME ถ้า IIS ตัด prefix ออก (DJANGO_PROXY_STRIPS_PREFIX=True) ใช้ FORCE_SCRIPT_NAME แทน | [config/url_prefix.py](../config/url_prefix.py), [config/urls.py](../config/urls.py), [meters/urls.py](../meters/urls.py) |
| Authentication | ตรวจ Buasri LDAP และเชื่อมตัวตนกับ K2 | [auth_backend.py](../meters/auth_backend.py) |
| สิทธิ์ | ตรวจเมนูและดึงสิทธิ์ใหม่เป็นระยะ | [permissions.py](../meters/permissions.py), [permission_middleware.py](../meters/permission_middleware.py) |
| Views | รับ Request ตรวจ Input เรียก Service ส่ง Context | [views](../meters/views) |
| Services | Query และ Transaction ของข้อมูลธุรกิจผ่าน pyodbc | [services](../meters/services) |
| Forms | ตรวจไฟล์และข้อมูลจากฟอร์ม | [forms.py](../meters/forms.py) |
| Templates / Static | หน้าจอและพฤติกรรมฝั่งเบราว์เซอร์ | [templates](../templates/meters), [static](../static/meters) |
| กลไกภายใน Django | ผู้ใช้ภายในและ Session ใช้ฐาน default SQLite | [settings.py](../config/settings.py) |

ลำดับงานทั่วไป: เบราว์เซอร์ → Middleware ตรวจ Login/สิทธิ์ → View/Form → Service → SQL Server → Template

SQL Server เป็นแหล่งข้อมูลธุรกิจ ส่วน auth_user ของ Django เป็นตัวแทนบัญชีสำหรับกลไก Login ไม่ใช่ทะเบียนบุคลากรหรือแหล่งสิทธิ์ธุรกิจ รหัสผ่านบัญชีที่สร้างจาก LDAP ถูกตั้งเป็น unusable password

## 2. เมนู URL และสิทธิ์

เส้นทางด้านล่างไม่รวม prefix เช่น ถ้าเครื่องใช้ /cms ให้เติม /cms ด้านหน้า ใช้ URL name และ reverse ในโค้ดเพื่อไม่ผูกกับ prefix

| หน้าจอ | เส้นทางหลัก | URL name | เงื่อนไขสิทธิ์ |
| --- | --- | --- | --- |
| จัดการมิเตอร์ | /meters/ | meter_list | meter_management |
| นำเข้า Excel | /upload/ → /review/ → /confirm/ → /done/ | step1–step4 | excel_upload |
| ดาวน์โหลด Excel | /download/ | download_form | excel_download |
| ระบบไฟฟ้า | /phases/ | phase_list | phase_management |
| แดชบอร์ด (แม่สำหรับจัดกลุ่ม) | # | ไม่มีหน้าข้อมูล | dashboard_group |
| แดชบอร์ด › ข้อมูลมิเตอร์ | /dashboard/meters/ | dashboard | dashboard_group + dashboard_view |
| แดชบอร์ด › ภาพรวมพื้นที่เช่า | /dashboard/spaces/ | space_dashboard | dashboard_group + space_dashboard_view |
| ข้อมูลพื้นที่และร้านค้า | /spaces/form-preview/ | space_profile_preview | space_profile_view |
| รายละเอียดพื้นที่ | /spaces/details/<subarea_id>/ | space_profile_detail | space_profile_view |
| ยกเลิกสัญญา | /termination/ | termination_search | contract_termination |
| ใบแจ้งหนี้ | /invoice/ | invoice_search | invoice_print |
| ค่าล้างจาน | /dishwash/ | dishwash | dishwash_fee |
| ประวัติการใช้งาน | /log/ | activity_log | activity_log_view |
| ตั้งค่าระบบ › จัดการรอบข้อมูล | /settings/ | system_settings | กลุ่ม Admin + system_settings |
| คู่มือ | /help/ | help | มีสิทธิ์อย่างน้อยหนึ่งเมนู เนื้อหากรองตามสิทธิ์ |
| ดูในมุมมองกลุ่ม | /admin/view-as/ | view_as | กลุ่ม Admin จริง |
| สิทธิ์เมนูตามกลุ่ม | /admin/permissions/ | group_permissions | กลุ่ม Admin จริง (เปิดจากเมนูบัญชี (กดชื่อ) บนแถบบน ไม่อยู่ใน Sidebar) |
| ประกาศปิดปรับปรุง | /admin/announce/ | maintenance_announce | กลุ่ม Admin จริง + หน่วยงาน CMS_ANNOUNCE_DEPT_CODES (5029 ฝ่ายบริหารข้อมูลทรัพยากร จาก CUR_DEPT_CD ใน v_sarabun_ess_Person) เขียนแค่ไฟล์ใน var/ ลงประวัติเป็น announce_save; ช่วงเริ่ม–สิ้นสุดระบบปิดปรับปรุงให้อัตโนมัติ (503) ผู้ดูแลเข้าได้ด้วยลิงก์ผ่านที่แสดงในหน้านี้ |
| คำสั่ง SQL ของระบบ | `/admin/sql/` | `sql_flows` | กลุ่ม Admin จริง + หน่วยงาน `CMS_ANNOUNCE_DEPT_CODES` เช่นเดียวกับประกาศ ดูอย่างเดียว อ่าน SQL จากซอร์สโค้ดผ่าน `services/sql_catalog.py` โค้ดใน SP/View อ่านสดจาก `sys.objects` เมื่อกดดู (`/admin/sql/code/<ชื่อ>/` เฉพาะชื่อที่อยู่ในหน้านี้) |

- /dashboard/ เดิมส่งต่อไป URL name dashboard พร้อม query string
- หน้า / ส่งต่อไปเมนูแรกตาม PERMISSION_HOME_ROUTES ไม่มีหน้า Home สำหรับเลือกเมนูซ้ำ
- เมนูย่อยใน Sidebar เป็นการจัดกลุ่มหน้าจอ ไม่ได้สร้าง ParentMenu ใน K2 อัตโนมัติ
- สิทธิ์ภาพรวมพื้นที่เช่าแยกจากทั้งข้อมูลมิเตอร์และหน้ากรอกพื้นที่
- เมนูลูกทั้งสองต้องมี dashboard_group ด้วย ใช้ has_menu_permission เป็นกฎร่วมใน Middleware, Sidebar, หน้าแรก, next หลัง Login และคู่มือ ไม่อนุมานสิทธิ์แม่จากสิทธิ์ลูก
- หน้า Dashboard พื้นที่เลือกรอบผ่าน month และ year (พ.ศ.) ที่มีจริง เปลี่ยนตัวเลือกแล้วโหลดอัตโนมัติ ลิงก์ period=YYYY-MM-DD เดิมยังใช้ได้ และกราฟคำนวณปีงบประมาณจากเดือน/ปีที่เลือก
- สคริปต์ติดตั้งเมนูแม่อยู่ที่ deploy/space-dashboard/03_dashboard_parent.sql ยังต้องรันและกำหนดกลุ่มในแต่ละ environment ก่อนใช้งานโค้ดเงื่อนไขใหม่นี้ ไม่มีการให้สิทธิ์อัตโนมัติจาก Django
- ชื่อฟังก์ชัน is_cms_admin มีสองบริบท: ใน permissions.py ตรวจกลุ่มจริงสำหรับการจำลองสิทธิ์ ส่วน access_control.py ตรวจ Login + กลุ่ม + เมนู system_settings สำหรับการจัดการรอบ ต้องไม่ใช้แทนกันโดยไม่ตรวจเงื่อนไข

## 3. Login และ Session

1. AuthenticationForm ส่งบัญชีให้ BuasriLDAPBackend ตรวจรูปแบบชื่อและ bind กับ LDAP
2. อ่าน PERSON_ID จาก v_sarabun_ess_Person ผ่าน Service จากนั้นอ่านกลุ่มและเมนู K2
3. ไม่พบบุคลากรหรือไม่มีกลุ่มที่เปิดใช้งานจะไม่ผ่าน backend
4. store_access_in_session เก็บตัวตน กลุ่ม เมนู และ permissions แล้วส่งไปหน้าที่ได้รับสิทธิ์
5. Middleware ตรวจ URL ทุกครั้ง และ refresh สิทธิ์ตาม CMS_ACCESS_REFRESH_SECONDS (ค่าเริ่มต้น 600 วินาที)
6. หากอ่านสิทธิ์ใหม่ไม่ได้ ใช้ Session เดิมชั่วคราว; หากตรวจพบว่าถูกถอนกลุ่ม จะ Logout

แหล่งสิทธิ์: SysUserGroupAssiciate → SysGroup / SysMenuGroupAssociate → Sysmenu โดยหาเมนูหลักจาก key water_electric_new การอ่านสิทธิ์ใช้ CTE ร่วมกันทั้งบัญชีจริงและโหมดจำลอง รองรับ CMS ลูก และหลาน (รวมสามชั้น) โดยแต่ละเมนูยังต้องมีสิทธิ์ของตัวเอง ไม่ได้รับสิทธิ์อัตโนมัติจากเมนูแม่

Session หลัก: cms_person_id, cms_display_name, cms_groups, cms_has_access, cms_menus, cms_menu_ids, cms_permissions, cms_home_url, cms_access_checked_at

หน้าสิทธิ์เมนูตามกลุ่มเป็นจุดเดียวที่เขียนสิทธิ์ K2 (SysMenuGroupAssociate) ผ่าน services/group_permissions.py: แก้ได้เฉพาะเมนูในต้นไม้ CMS ถอนสิทธิ์ = IsActive 0 ให้สิทธิ์เมนูใดก็เปิดเมนูหลัก water_electric_new ให้กลุ่มนั้นด้วย ถอนจนไม่เหลือเมนู CMS ก็ปิดเมนูหลักด้วย บันทึกเฉพาะช่องที่ผู้ใช้เปลี่ยนจากตอนเปิดหน้า (ไม่เขียนทับสิ่งที่ผู้ดูแลคนอื่นแก้ระหว่างนั้น) ไม่เติมสิทธิ์กลุ่มเมนูแม่ (dashboard_group) ให้อัตโนมัติ แค่ขึ้นเตือนในตาราง ลงประวัติการใช้งานเป็น permission_save (เห็นเฉพาะผู้ดูแลระบบ) และบันทึกไม่ได้ระหว่างโหมดจำลอง

โหมดดูในมุมมองกลุ่มใช้ cms_view_as และ cms_view_as_real เก็บสิทธิ์จำลอง/สิทธิ์จริง แยกจากกลุ่มจริง และ Middleware ปฏิเสธการเขียนระหว่างจำลอง ยกเว้นเส้นทางควบคุมโหมดที่อนุญาตไว้

## 4. แหล่งข้อมูลที่พบใน Service

| งาน | ตาราง / View / Stored Procedure สำคัญที่โค้ดอ้างถึง | ลักษณะการใช้ |
| --- | --- | --- |
| ตัวตนและสิทธิ์ | v_sarabun_ess_Person, SysUserGroupAssiciate, SysGroup, SysMenuGroupAssociate, Sysmenu | อ่าน |
| พื้นที่อ้างอิง | Contract_location_ms, Contract_location_area_ms, Contract_location_subarea_ms | อ่านสถานที่ อาคาร และพื้นที่ย่อย |
| ทะเบียนและเลขอ่านมิเตอร์ | Contract_meter_ms, Contract_meter_tr, Contract_meter_reading_tr, Contract_meter_phase_ms | อ่านและบันทึกตาม Service |
| บันทึกมิเตอร์ | sp_Contract_Meter_Save, sp_Contract_Meter_BindToContract, sp_Contract_Meter_Reading_Save | เรียกจาก meter_import.py |
| สัญญาและงวด | Contract_hrd_tr, Contract_tr, Contract_customer_tr, Contract_Installment_tr, Contract_Installment_tr_dt, Contract_termination_tr | ใช้กับมิเตอร์ ดาวน์โหลด ใบแจ้งหนี้ และยกเลิกสัญญา |
| ใบแจ้งหนี้ | Contract_type_price_ms, Contract_debt_ms, sp_6000_Contact_Doc_invoice, v_contact_for_pdf รวมกับงวด เลขอ่าน และค่าล้างจาน | อ่าน/จัดพิมพ์ ไม่ได้ตั้งหนี้ SAP จากหน้าพิมพ์ เลขมิเตอร์กำกับ W/E มีหมายเหตุจากทะเบียนมิเตอร์ใต้เลข และซ่อนแถวรายมิเตอร์ได้จากช่องติ๊กบนหน้าพิมพ์ (ไม่บันทึกค่า) |
| ค่าล้างจาน | Contract_dishwash_tr | เพิ่ม/แก้/ลบยอดที่ยังไม่ตั้งหนี้ตามเงื่อนไข |
| พื้นที่รายเดือน | SP_Contract_Location_SubArea_Test, Contract_Location_Input, Contract_Location_Snapshot, Contract_Location_Period | อ่านและบันทึกรอบตามหัวข้อ 6 |
| ประวัติ | Contract_activity_log, sp_Contract_Activity_Log_Add | อ่านและบันทึกเหตุการณ์ |

รายการนี้เป็นแผนที่ dependency สำคัญ ไม่ใช่ Schema ครบทั้งฐาน และไม่อนุมานเนื้อหาภายใน Stored Procedure ที่ไม่มี source ใน repository

## 5. Flow มิเตอร์และ Excel

- Step 1 ตรวจนามสกุล .xlsx/.xlsm ขนาดและโครงสร้างไฟล์ก่อน Parse และตรวจจำนวนแถวตามค่าจำกัด
- Step 1–3 เก็บข้อมูล staged ใน Session ยังไม่บันทึกข้อมูลธุรกิจ
- Step 2 ตรวจรายการและปัญหา Step 3 ยืนยันก่อนเรียก commit_staged_rows (ช่องติ๊กระบุรอบบิล)
- กันเลือกเดือนผิด: Step 1 เรียก excel_import.period_warnings (วันที่อ่านส่วนใหญ่ไม่อยู่ในเดือนที่เลือก/เดือนถัดไป หรือเลขก่อนไม่ตรงเลขหลังเดือนก่อนหน้าเกินครึ่ง) เก็บใน staged['period_warnings'] แสดงที่ Step 2 เตือนอย่างเดียว ดึงประวัติไม่ได้ = ไม่เตือน
- เลขหลังต่ำกว่ารอบก่อน: Step 1 เรียก excel_import.flag_readings_below_previous เทียบเลขหลังในไฟล์กับเลขหลังรอบล่าสุดก่อนหน้าที่บันทึกไว้ (เฉพาะมิเตอร์ที่มีในระบบ) น้อยกว่า = error บล็อกที่ Step 2 ดึงประวัติไม่ได้ = ข้าม (กฎในแถว หลัง >= ก่อน ยังบล็อก)
- เลขอ่านที่ตั้งหนี้ SAP แล้ว (Contract_fi_doc มีค่า) แก้ไม่ได้: `sp_meter_reading_save` ตรวจก่อนเรียก SP ทุกทางเขียนบนเว็บ เลขต่าง = ReadingBilledError และ rollback ทั้งงาน เลขเท่าเดิม = ข้ามการเขียน; Step 1 เรียก excel_import.flag_billed_readings ให้แถวเป็น error ก่อน และหน้าแก้ไขทำช่องเป็น readonly ตัว SP เองไม่ตรวจ ระบบอื่นที่เรียก SP ตรงจึงยังแก้ได้
- ปลดล็อก (`/dashboard/unlock/<reading_id>/` เฉพาะผู้ดูแลระบบ, services/reading_unlock.py): ล้าง Contract_fi_doc/fi_date/debt_to_SAP ของทุกเลขอ่านในเอกสาร+สัญญาเดียวกัน (F22 รวมหลายมิเตอร์เป็นใบเดียว) พร้อม log ใน transaction เดียว ต้องยืนยันว่าบัญชียกเลิกใน SAP แล้วและใส่เหตุผล รับเงิน/ออกใบเสร็จแล้วปลดไม่ได้ และเตือนถ้าชุดเดิมยังค้างใน Contract_F22_tr เพราะ SP load จะใส่เลขเดิมกลับ
- Service บันทึกเป็น Transaction หากผิดพลาด rollback และหน้าจอคง staged ไว้ให้แก้/ลองใหม่
- เมื่อสำเร็จย้ายผลลัพธ์ไป committed ล้าง staged และเปิด Step 4
- restart เป็น POST พร้อม CSRF เพื่อเริ่มกระบวนการใหม่
- โหมดสาธิต: POST `/upload/demo/` (upload_demo, สิทธิ์ excel_upload, ไม่ลง activity log) ใส่ข้อมูลตัวอย่างใน session คีย์แยก `demo_staged` / `demo_committed` ไม่ทับ `staged` ของไฟล์จริง Step 3 ในโหมดนี้ไม่เรียก commit_staged_rows สร้างผลจำลองแทน ออกจากโหมดเมื่อเปิด Step 1 หรือ restart (restart ในโหมดนี้ไม่ล้างไฟล์จริง) ทัวร์เปิดเองทุกหน้าเมื่อเห็นแถบ `[data-upload-demo]`
- หน้า Dashboard มิเตอร์ใช้ทะเบียน/ความสัมพันธ์สัญญาและเลขอ่าน แยกจาก Dashboard พื้นที่เช่า
- หน้าแก้ไขพื้นที่ในแดชบอร์ดบันทึกทะเบียนมิเตอร์ + เลขอ่าน + ยอดเงินใน transaction เดียว (services.save_subarea_meters) มิเตอร์ที่สร้างใหม่ได้ Owner_unit ของผู้บันทึก (ผู้ใช้หน่วยงานเดียว) พร้อมค่าสูญเสียเริ่มต้น ยอดที่บันทึกแล้วแสดงใต้ช่องเลขอ่าน และตารางแดชบอร์ดมีคอลัมน์เลขอ่าน (ก่อน → หลัง) และยอดรอบล่าสุด (services.fetch_latest_amounts) ให้ตรวจก่อนตั้งหนี้ ชื่อเดือนเป็นลิงก์เปิดหน้าแก้ไขของรอบนั้น หน้าแก้ไขที่ไม่ระบุรอบเปิดที่รอบล่าสุดที่มีเลขอ่าน และแสดงเฉพาะเดือนที่มีเลข (services.fetch_reading_periods) เดือนถัดไปเปิดจากปุ่ม "กรอกรอบ …" เดือนอื่นจาก "เลือกเดือนอื่น"
- เลขอ่านเก็บ 1 แถวต่อ มิเตอร์ + รอบบิล + สัญญา (deploy/2026-12-reading-per-contract) เปลี่ยนผู้เช่ากลางรอบจึงมีได้สองสัญญา ช่วงเลขทับกันไม่ได้ (meter_import.check_reading_overlap ตรวจก่อน commit ทุกทางที่เว็บบันทึก) หน้าแก้ไขเลือกสัญญาด้วย ?contract= และ query ใหม่ที่อ่านเลขของสัญญาต้องจับคู่ Contract_id ด้วย
- ดาวน์โหลด Excel รอบที่ยังไม่มีเลขอ่าน เติมเลขก่อนจากเลขหลังรอบล่าสุด (views/download._fill_before_from_previous) ตอนนำเข้า แถวที่ไม่มีเลขหลังไม่ถูกบันทึกเลขอ่าน ชีท "คำนวณค่าไฟ+น้ำ" ท้ายไฟล์เป็นสูตรดึงเลขจากชีทน้ำ/ไฟ (_write_calc_sheet) สูตรต้องตรงกับ billing.compute_reading และหน้านำเข้าไม่อ่านชีทนี้
- นำเข้า Excel ไม่บันทึกยอดเงินจากไฟล์: คอลัมน์ "จำนวนเงินที่ต้องชำระ" (ถ้ามี) ใช้เทียบกับยอดที่ billing.py คิดเท่านั้น ต่างเกิน 1 บาท (excel_import.AMOUNT_TOLERANCE) ขึ้นเตือนและแท็บ "ยอดไม่ตรง" ในหน้าตรวจสอบ ไม่บล็อกการนำเข้า หน้าตรวจสอบแสดงยอดในไฟล์คู่กับยอดที่ระบบคิด (amount / amount_calc) ทุกแถว ยอดในไฟล์ไม่ได้เก็บลงฐานข้อมูล มิเตอร์เดิมคิดด้วยราคา/CT/ค่าสูญเสียในทะเบียน มิเตอร์ใหม่คิดแบบที่จะถูกสร้าง (ไม่มี CT ราคาเริ่มต้น ค่าสูญเสียตามหน่วยงานของแถว)
- การคิดหน่วยและยอดเงินอยู่ที่ billing.py ที่เดียว: หน่วยจริง = (ผลต่างหน้าปัด + ค่าสูญเสีย) × ตัวคูณ CT ตัวคูณมาจาก Ct_multiplier ที่ผู้ใช้กรอก (ว่าง = 1) อัตรา CT (Ct_primary/Ct_secondary) เก็บไว้อ้างอิงและใช้เตือนเมื่อไม่ตรงกับตัวคูณเท่านั้น (deploy/2026-12-meter-ct-multiplier) มิเตอร์ไฟใหม่ที่ไม่กรอกเลขได้เลข E001, E002, ... จาก meter_import.next_electric_meter_no (น้ำได้ W001 จาก SP) ค่าสูญเสียเริ่มต้นเป็น 0% ทุกหน่วยงาน (ยั่งยืนเลิกคิด 2% ตั้งแต่ ต.ค. 2569) มิเตอร์ที่เก็บค่าไว้แล้วยังคิดตามค่านั้น ค่าสูญเสียและ CT ตั้งที่ทะเบียนมิเตอร์ (Owner_unit, Loss_pct, Ct_multiplier) ไม่ได้ดูจากสิทธิ์ของผู้บันทึก และเก็บสำเนาค่าที่ใช้ลงแถวเลขอ่านทุกครั้ง ผู้ที่แก้ค่าการคิดเงิน (หน่วยงาน/CT/ค่าสูญเสีย/ราคา) ในฟอร์มมิเตอร์ได้ คือผู้ใช้หน่วยงานเจ้าของมิเตอร์ตาม CMS_OWNER_DEPT_CODES (CUR_DEPT_CD 5024 กายภาพ = PHY, 5025 ยั่งยืน = SUS) หรือผู้ดูแลระบบ ผู้ใช้ที่ไม่ใช่ผู้ดูแลเห็นและจัดการได้เฉพาะมิเตอร์ของหน่วยงานตัวเอง (permissions.owner_scope + billing.owner_filter_sql, Owner_unit ว่าง = PHY): หน้าจัดการมิเตอร์ แดชบอร์ด (พื้นที่ที่มีมิเตอร์สองหน่วยงานปนกันเห็นเฉพาะผู้ดูแล) ส่งออก/ดาวน์โหลด Excel และนำเข้า Excel (แถวของมิเตอร์หน่วยงานอื่นเป็น skip พร้อมเหตุผล มิเตอร์ใหม่ได้ Owner_unit ตามคอลัมน์ Document Type ของแถว (DR = PHY, 61 = SUS; ว่าง = หน่วยงานผู้นำเข้า) แถวที่ Document Type เป็นของฝ่ายอื่นถูกข้าม มิเตอร์เดิมยึด Owner_unit ในฐานข้อมูล) เปิดมิเตอร์ของหน่วยงานอื่นด้วย URL ตรงได้ 404 (พื้นที่กลับไปหน้าแดชบอร์ด) ผู้ที่ไม่มีหน่วยงานใน CMS_OWNER_DEPT_CODES ไม่เห็นมิเตอร์เลย มิเตอร์กายภาพไม่มี CT (ฟอร์มมิเตอร์ซ่อนช่อง CT และ view บันทึก Ct_flag = 0 เสมอ) เมนูบางเมนูซ่อนตามฝ่ายด้วย (permissions.UNIT_HIDDEN_MENUS: กายภาพไม่เห็นอัตรา CT ตัดจากสิทธิ์ K2 ตอนเก็บลง session ผู้ดูแลไม่ถูกตัด) ผู้ดูแลจำลองหน่วยงาน (กายภาพ/ยั่งยืน/ไม่มีหน่วยงาน) ได้พร้อมกลุ่มในหน้า "ดูในมุมมองกลุ่ม" (permissions.VIEW_AS_UNITS) (permissions.editable_owner_units) แถวที่ตั้งหนี้ SAP แล้วไม่ถูกคิดใหม่ (deploy/2026-12-meter-ct, deploy/2026-12-meter-loss)
- หน่วยงานเจ้าของมิเตอร์กำหนด Document Type: กายภาพ = DR ยั่งยืน = 61 เก็บลงแถวเลขอ่าน (Contract_meter_reading_tr.Document_type) ทุกครั้งที่บันทึก ให้ SP F22 อ่านได้ตรง ไฟล์ดาวน์โหลดใช้ค่าในแถวก่อน ไม่มีค่อยใช้หน่วยงานปัจจุบันของมิเตอร์ (deploy/2026-12-reading-doc-type ต้องรันก่อน deploy โค้ด)

อ้างอิง [steppage.py](../meters/views/steppage.py), [meter_import.py](../meters/services/meter_import.py), [download.py](../meters/services/download.py)

## 6. Flow ข้อมูลพื้นที่รายเดือน

รายละเอียดเชิงลึกอยู่ใน [space_profile.py](../meters/services/space_profile.py)

| กรณี | อ่าน | บันทึก |
| --- | --- | --- |
| รอบใหม่ไม่มี Snapshot | SP_Contract_Location_SubArea_Test ด้วยวันสิ้นเดือน YYYYMMDD + รายละเอียดจาก Input | 5 ช่องลง Input ของ SubArea_id และ Contract_id = 0 |
| รอบ CLOSED | Snapshot ของวันที่เลือก | อ่านอย่างเดียว |
| รอบย้อนหลังที่เปิดแก้ | Snapshot เดิมของวันที่เลือก | UPDATE 5 ช่องเฉพาะวันและพื้นที่นั้น ไม่เขียน Input ปัจจุบัน |

ห้าช่องคือ Floor_BI, Shop_Sell_BI, Business_Types_BI, Shop_name_BI, Objective_Desc_BI

เปิดรอบย้อนหลังได้เฉพาะเดือนปฏิทินก่อน MAX(Contract_Location_Period.Period_date) หนึ่งเดือน เช่น ล่าสุดธันวาคม เปิดได้เฉพาะพฤศจิกายน ไม่ใช่เดือนล่าสุดที่ CLOSED และไม่อิงเดือนที่ผู้ใช้กำลังแก้ไข View ตั้ง can_reopen ด้วย helper เดียวกับ Service รอบเก่ามีปุ่ม disabled และไม่มี Form เปิดรอบ ส่วน reopen_space_period ตรวจ MAX ใหม่ภายใต้ application lock/transaction พร้อม UPDLOCK,HOLDLOCK ก่อนอ่าน Snapshot และ UPDATE เพื่อกันส่ง POST ตรงหรือข้อมูลหน้าจอเก่า รองรับข้ามปีและกุมภาพันธ์ ไม่เปลี่ยน Schema หรือเขียนข้อมูลขณะทดสอบ

หน้าเปรียบเทียบรองรับ GET kind=all|added|changed|removed|unchanged และ q ไม่เกิน 200 ตัวอักษร ตรวจด้วย SpaceComparisonFilterForm ก่อนอ่านฐานข้อมูล การค้นหาหลายคำต้องพบครบในรหัส/ชื่อพื้นที่ (ไม่แยกตัวพิมพ์) ใช้ผลเทียบเดิมทั้งรอบแล้วกรองและแบ่งหน้าในหน่วยความจำ การ์ดแสดงจำนวนทั้งรอบเสมอ ส่วน unchanged_rows เก็บแถวที่ไม่เปลี่ยนเพื่อแสดงเมื่อเลือกการ์ดนั้น ลิงก์แบ่งหน้าคงชนิดและคำค้น ไม่เขียนข้อมูลหรือเปลี่ยนสิทธิ์

รายละเอียดผลเปรียบเทียบแต่ละพื้นที่แสดงใน native dialog ผ่าน `space_comparison.js` โดย clone ตารางที่ Django escape แล้วจาก details fallback ของแถวนั้น ไม่ส่ง request เพิ่ม ไม่เปลี่ยนข้อมูล ปิดแล้วคืน focus และตำแหน่งเลื่อนเดิม กรณีไม่มี JS/dialog ยังใช้ details ในแถวได้

แท็บเปรียบเทียบรอบเปิดหน้า GET `/spaces/comparison/` ชื่อ URL `space_period_comparison` แยกจากหน้าจัดทำและประวัติ ใช้สิทธิ์ `space_profile_view` เดิมทั้งใน Middleware และ View ไม่เพิ่มสิทธิ์ K2 เมนู Sidebar เดิมยัง Active และแท็บใช้ partial กลาง `space_profile_tabs.html` หน้านี้อ่านรายงานของรอบ CLOSED ล่าสุดกับรอบปิดก่อนหน้าเพียงคู่เดียวทันทีผ่าน `load_space_period(report=True)` ไม่อ่าน Input/SP จับคู่ SubArea_id ตรวจรหัสซ้ำ/ว่าง เทียบพื้นที่ ผู้เช่า สัญญา และ 5 ช่องหลัง trim (null เทียบเท่าค่าว่าง ไม่รวมเวลา/audit) สรุปเพิ่ม/เปลี่ยน/ไม่พบ/ไม่เปลี่ยน พร้อมค่าเดิมและใหม่ แบ่งหน้า 20 รายการด้วย diff_page ใช้ข้อมูลทั้งรอบที่ View กรองยกเลิกครบ 4 ช่องแล้ว จึงไม่ตีความรายการที่ไม่พบว่าเป็นการลบจริง ไม่เขียนฐานข้อมูลและไม่แสดงผลเทียบซ้ำในหน้าประวัติ

Dashboard ใช้ GET `fiscal_year` เป็นปีงบประมาณ พ.ศ. ตัวกรองเดียว เลือกเดือนล่าสุดที่ CLOSED ในปีนั้นเป็นยอดและตาราง ไม่อ่าน OPEN แม้มี Snapshot เดิม ส่วนกราฟแสดงครบ ต.ค.–ก.ย. 12 เดือน รอบที่เปิดอยู่แสดงสถานะแทนตัวเลข หากปีนั้นยังไม่มี CLOSED ให้แสดงข้อความไม่มีรอบปิดโดยไม่อ่านข้อมูลทำงาน ค่าเริ่มต้นใช้ปีของเดือนล่าสุดที่ปิดแล้ว พารามิเตอร์ month/year/period เดิมยังรองรับเฉพาะรอบปิด เมื่อเลือก OPEN ผ่าน URL ให้ปฏิเสธ ไม่ใช้สิทธิ์รายงานอ่านข้อมูลระหว่างแก้ไข

แหล่งรายงานกลางคือ `dbo.v_Contract_Location_forBI_history`: อ่าน Snapshot เฉพาะวันที่มี Period_status=CLOSED (EXISTS ไม่เพิ่มจำนวนแถว) และตัดรายการยกเลิกครบ 4 ช่องหลัง trim whitespace ตรง Python (รายวัน/ชั่วคราวครบ 4 ช่องตัดเช่นกันเมื่อติดตั้ง `deploy/2026-12-space-temporary` และ Django กรองซ้ำด้วย `is_hidden_report_row()`) เก็บชื่อไทย 19 คอลัมน์เดิม เพิ่มชื่ออังกฤษสำหรับ CMS และธงสถานะอื่น หน้าประวัติและ Dashboard รอบปิดเรียก `load_space_period(..., report=True)`; แนวโน้มรายเดือน LEFT JOIN Period กับ View เพื่อไม่ทำเดือนที่รายงานเป็นศูนย์หายไป หน้าจัดทำยังอ่านครบจาก Snapshot/SP+Input ไม่ใช้ View ที่กรองแล้ว Dashboard ไม่อ่านรอบเปิด report=True ปฏิเสธ OPEN ใน Service ก่อนอ่าน Snapshot เพื่อป้องกันรอบถูกเปิดแก้ระหว่างโหลด ก่อนใช้ View กับ Power BI ให้ตรวจ Query ต้นทางและ Refresh

วัตถุประสงค์ (และประเภทธุรกิจ) เลือกผ่าน Searchable Combobox เฉพาะงาน `space_purpose.js` โดยยังมี select จริงเป็น Form control/fallback ตัวเลือกคือค่าที่ใช้อยู่ใน `Contract_Location_Input` และ Snapshot ของรอบปิดล่าสุด ผ่าน `meters/services/space_detail_options.py` (อ่านอย่างเดียว ตัดชื่อซ้ำและช่องว่าง) ผู้ใช้พิมพ์ค่าใหม่ได้ (`data-space-combobox-allow-new`) เก็บค่าเดิม “รายวัน/ชั่วคราว” และ “ยกเลิก” ไว้ บันทึกข้อความใน `Objective_Desc_BI` เดิม ไม่เปลี่ยน Schema ไม่ใช้ `Contract_objective_ms` ของสัญญา หน้าประวัติไม่โหลดตัวเลือก และเมื่อโหลดไม่ได้ยังพิมพ์ค่าใหม่หรือเลือกค่าเดิมได้พร้อมคำเตือน

ฟอร์มประเภทธุรกิจใช้ Combobox และแหล่งตัวเลือกเดียวกับวัตถุประสงค์ (ค่าที่เคยกรอก พิมพ์ค่าใหม่ได้) เก็บชื่อเป็นข้อความใน `Business_Types_BI` ตามเดิม ไม่เพิ่ม Foreign Key Master BI (`Contract_type_contract_bi_ms`, `Contract_objective_bi_ms`) เลิกใช้แล้ว

Input เลือกค่ากลาง Contract_id = 0 ก่อน หากไม่มีจึงใช้รายละเอียดล่าสุดของพื้นที่เป็น fallback
หากไม่มี Input ของพื้นที่เลย จะใช้รายละเอียด Snapshot ของรอบ CLOSED ล่าสุดก่อนวันที่เลือกเป็น fallback เพื่อให้รายละเอียดและค่า “ยกเลิก” จากเดือนก่อนยังแสดงในรอบใหม่ ไม่เขียนสำเนาเข้า Input อัตโนมัติและไม่ทับ Input ที่มีอยู่

- Period มีสถานะ OPEN/CLOSED และผู้เปิด/ปิด เวลา เหตุผล และ Revision_no
- เมื่อมีหลายรอบ OPEN ให้รอบเก่าที่สุดเป็นรอบทำงาน รอบใหม่รอก่อน
- ปิดรอบใหม่เมื่อถึงวันสิ้นเดือนและมีข้อมูล โดยสร้าง Snapshot แล้วเพิ่มเดือนถัดไปถ้ายังไม่มี
- ผู้ดูแลที่มี system_settings ใช้ close_early ได้เฉพาะเดือนที่เริ่มแล้วและยังไม่ถึงสิ้นเดือน บังคับเหตุผล 1–500 ตัวอักษรและยืนยัน มี log เหตุผลผ่าน request.activity_result → ActivityLogMiddleware; วันปิดจริงเก็บ Closed_at ตามเดิม ไม่เพิ่มคอลัมน์ใหม่
- หลังปิดก่อนกำหนด รอบถัดไปถูกสร้างเป็น OPEN แต่ load_space_period ให้ pending_start/อ่านอย่างเดียวจนถึงวันที่ 1 และ _check_open ปฏิเสธการเขียนก่อนวันเริ่ม ฝั่งหน้าจอไม่ดึงข้อมูลสดหรือแสดงกราฟศูนย์ของรอบที่ยังไม่เริ่ม
- ปิดได้แม้กรอกไม่ครบ หลังผู้ใช้ยืนยัน ไม่เติมค่าแทนช่องว่าง
- ผู้มี space_profile_view ปิดรอบที่กำลังทำได้จากแท็บจัดทำข้อมูล มี Modal ยืนยันผลต่อทั้งเดือนและใช้ Service/Transaction เดิม เปิดย้อนหลังได้เฉพาะ Admin ที่มี system_settings
- เปิดย้อนหลังไม่ลบ Snapshot; ปิดซ้ำไม่เพิ่ม Snapshot ซ้ำ
- ทุกการเขียนส่วนนี้ใช้ Transaction และ application lock ร่วมกัน
- Revision_no เป็นจำนวนเปิดย้อนหลัง ไม่ใช่สำเนารายงานทุกเวอร์ชัน เมื่อแก้ Snapshot ค่าของเดือนนั้นเปลี่ยนจริง
- หน้านี้ไม่ได้เขียน Contract_Location_forBI

ตัวกรองรายการใช้ Business_Types_BI, Memo_Location, Status_Area ร่วมกับคำค้น q ในรหัส/ชื่อพื้นที่ สัญญา ผู้เช่า สถานที่ตั้ง และรายละเอียด 5 ช่อง จากข้อมูลรอบนั้นก่อนแบ่งหน้า 20 แถว และคงค่าขณะเปลี่ยนหน้า/กลับจากรายละเอียด คำค้นไม่เกิน 200 ตัวอักษรและหลายคำต้องพบครบในรายการเดียวกัน
แท็บจัดทำข้อมูลแสดงรายการยกเลิกพร้อมป้ายสีแดงเพื่อให้แก้ไขเมื่อกลับมาใช้งานในรอบที่เปิด ส่วนแท็บประวัติซ่อนและ Dashboard ไม่นับแถวที่ขายอะไร ประเภทธุรกิจ ชื่อร้านค้า และวัตถุประสงค์เป็น “ยกเลิก” ครบ 4 ช่อง โดยใช้ค่าของรอบที่เลือก การปิดรอบยังเก็บทุกพื้นที่ตามจริง ทั้งสองแท็บมีตัวกรองสถานะการกรอก (กรอกครบ/ยังไม่ครบ/ยกเลิก) และยอดแต่ละสถานะที่กดกรองได้ แท็บประวัติดูรายชื่อที่ยกเลิกได้จากแถว Snapshot ที่ View ตัดออก และหน้าเปรียบเทียบรอบแยกพื้นที่ที่เพิ่งยกเลิกเป็น “ยกเลิกในรอบล่าสุด” (รายละเอียดใน [space-profile.md](space-profile.md))

## 7. Dashboard พื้นที่เช่า

อ้างอิง [space_dashboard.py ของ Service](../meters/services/space_dashboard.py) และ [View](../meters/views/space_dashboard.py)

- รวมตาม SubArea_id หากรหัสว่างหรือซ้ำจะปฏิเสธการสรุป ไม่เลือกแถวทิ้งโดยเงียบ
- แยก Status_Area เป็น “เช่าอยู่”, “ว่าง” และ “อื่น / ไม่ระบุ”
- อัตราการเช่า = เช่าอยู่ ÷ พื้นที่ทั้งหมด × 100 โดยพื้นที่ทั้งหมดรวมสถานะอื่นด้วย
- ไม่นับรายการที่ทั้ง 4 ช่องเป็น “ยกเลิก” หรือ “รายวัน/ชั่วคราว” ก่อนรวมยอดและจัดกลุ่ม แนวโน้มอ่านค่า 4 ช่องจาก Snapshot ของแต่ละเดือน รายการที่กรอกไม่ครบยังนับตามปกติ
- ไม่มีพื้นที่ให้อัตราเป็น None; เดือนที่ไม่มีข้อมูลไม่แสดงเป็น 0%
- ตารางสรุปแยก Location_id, Business_Types_BI และคู่ Location_id + Area_id
- แนวโน้มใช้ปีงบประมาณ ตุลาคม–กันยายน เช่น ต.ค. 2569–ก.ย. 2570 คือปีงบประมาณ 2570 Query ใช้ช่วงรวมวันเริ่มและไม่รวม 1 ตุลาคมปีถัดไป จัดข้อมูลด้วยคู่ปี/เดือน ใช้ View เฉพาะ CLOSED ไม่เติมยอด OPEN
- ชื่อสถานที่ตั้ง/อาคารอ่าน Master ปัจจุบัน ยอดและสถานะใช้ข้อมูลของรอบ ดังนั้นชื่อในรายงานเก่าอาจเปลี่ยนได้ และหากไม่พบชื่อจะแสดงรหัสแทน
- เป้าหมาย Occupancy 95% อยู่ใน OCCUPANCY_TARGET; Gap = อัตราการเช่า − เป้าหมาย หน่วยจุดเปอร์เซ็นต์ ไม่มีข้อมูลให้ Gap เป็น None
- สถานะ: ต่ำกว่า 80% เร่งหาผู้เช่า (แดง), 80% ถึงต่ำกว่า 95% ติดตามใกล้ชิด (ส้ม รวมช่วง 90–95 ตามที่ผู้ใช้ยืนยัน), เท่ากับ 95% ตามเป้าหมาย (ฟ้า), มากกว่า 95% สูงกว่าเป้าหมาย (เขียว)
- เปรียบเทียบสถานะจากจำนวนเต็มก่อนปัดอัตราที่แสดงสองตำแหน่ง ทดสอบขอบ 80%, 90%, 95% และค่าใกล้ 95% เพื่อไม่ให้การปัดเปลี่ยนสถานะ

## 8. ข้อผิดพลาดและการดูแลระบบ

- URL ที่ไม่มีหรือไม่มีสิทธิ์ใช้หน้า 404 กลาง ส่วนบัญชีไม่มีเมนูใช้ no_permission และ HTTP 403
- โหมดจำลองสิทธิ์ปฏิเสธการเขียนด้วยหน้า view_as_readonly และ HTTP 403
- Session หมดอายุเมื่อไม่ใช้งานครบ `SESSION_COOKIE_AGE` (2 ชม.) ต่ออายุทุก request (`SESSION_SAVE_EVERY_REQUEST`) หน้าภายในนับถอยหลังและเตือนเมื่อเหลือ 5 นาที ปุ่มใช้งานต่อ POST ไป `/session/keepalive/` (session_keepalive ตอบ 204)
- ความปลอดภัยระดับเว็บ: CSP แบบ nonce, ห้ามเว็บอื่นฝังหน้า, จำกัดล็อกอินผิด (ต่อบัญชี 5 / ต่อ IP 30 ครั้งใน 15 นาที นับก่อนตรวจรหัสผ่าน), CAPTCHA หลังผิด 3 ครั้งต่อบัญชีหรือ 10 ครั้งต่อ IP (`meters/captcha.py`: ตั้ง `TURNSTILE_SITE_KEY`/`TURNSTILE_SECRET_KEY` แล้วใช้ Cloudflare Turnstile โดยไม่ส่งชื่อผู้ใช้หรือ IP จากเซิร์ฟเวอร์ และรับเฉพาะ token ที่ hostname ตรง `TURNSTILE_EXPECTED_HOSTNAME` กับ action `cms_login` เพราะ widget ใช้ร่วมกับระบบอื่นบน erpcore ยังไม่ตั้งคีย์หรือเซิร์ฟเวอร์ติดต่อ Cloudflare ไม่ได้ใช้ภาพที่สร้างเองแทน 5 นาที ฟอร์มมีช่องล่อ `contact_note` และเวลาที่เซ็นกำกับ `form_stamp` กรอกช่องล่อ ส่งเร็วกว่า 1 วินาที หรือไม่มีเวลากำกับต้องยืนยันตั้งแต่ครั้งแรก ไม่บล็อก; ภาพที่สร้างเองต้องส่งผลโจทย์ SHA-256 18 บิตจาก `captcha_work.js` มาด้วย จึงต้องเปิด JavaScript; ภาพตัวเลขปนอังกฤษ ไม่แยกพิมพ์เล็กใหญ่ ไม่มีคำใบ้ ตอบไม่ถูกไม่ส่งรหัสผ่านไป LDAP) การตอบผิดและการพักล็อกอินบันทึกในประวัติการใช้งาน (การพักบันทึกแถวเดียวตอนเริ่ม) หน้าประวัติเทียบ IP กับคนที่เคยล็อกอินสำเร็จภายใน 30 วันแล้วแสดงเป็น "อาจเป็น" ไม่บันทึกลงฐาน โดย localhost ที่ `DEBUG=True` ไม่ถูกพักล็อกอิน, บล็อก IP ที่ยิงแบบเครื่องมือสแกน 15 นาที (`meters/scan_guard.py`: ชื่อผู้ใช้เป็น path/โค้ด 5 ครั้ง หรือเปิด URL ที่ไม่มีอยู่ 20 หน้าไม่ซ้ำกัน ผู้ที่ล็อกอินแล้วนับและบล็อกต่อบัญชี ไม่ใช่ต่อ IP ไม่บล็อก localhost เขียนประวัติ `scan_blocked` แถวเดียวต่อการบล็อก พร้อมชื่อเครื่องจาก DNS และชื่อผู้ที่เคยล็อกอินจาก IP นั้นใน 30 วัน ซึ่งเป็นเบาะแส ไม่ใช่หลักฐาน), หน้าหลังล็อกอินเป็น `no-store`, จำกัดแถว/คอลัมน์ที่อ่านจาก Excel, จำกัดขนาดไฟล์ Excel ทั้งก่อนและหลังแตก และ log `django.security` ลง `var/logs/cms.log`
- ป้องกันเพิ่ม (`meters/scan_guard.py`, `meters/signals.py`): ยิงรัวเกิน 300 หน้า/นาที (ไฟล์ static 3,000) ต่อบัญชีหรือ IP ได้ 429 จนหมดนาที; สแกนช้านับสะสมทั้งวัน 40 หน้าบล็อก; หลาย IP รวมกัน 40 แต้มใน 15 นาทีจากอย่างน้อย 3 IP ยกระดับ 15 นาที (ทุกคนต้องตอบ CAPTCHA และบล็อกเครื่องที่ยังไม่ล็อกอินที่ 5 แต้ม); ล็อกอินผ่านจากวง /24 ที่บัญชีไม่เคยใช้ใน 90 วันบันทึก `login_unusual`; ดาวน์โหลด Excel และส่งออกมิเตอร์รวมกันเกิน 10 ครั้งใน 5 นาทีต่อบัญชี หยุดดาวน์โหลด 15 นาที (`limit_downloads`, `download_blocked` ไม่ใช้กับ localhost ที่ `DEBUG=True`); บัญชีเดียวสลับไปมาระหว่าง 2 IP ใน 5 นาที (ภายนอกเทียบวง /24) เตือน `two_places` วันละครั้งต่อคู่ ไม่บล็อก; แถวเข้าระบบ ดาวน์โหลด และส่งออกเก็บเครือข่ายภายใน/ภายนอก (IP วงส่วนตัว = ภายใน) โปรแกรม และ IP ซึ่งต้องอยู่ท้ายข้อความ (`client_text`) ในแถวดาวน์โหลด/ส่งออกผู้ที่ไม่ใช่ผู้ดูแลไม่เห็นส่วนนี้; ผู้ดูแลเห็นแถบเตือน (`partials/security_alerts.html`) ภายใน 1 นาทีเมื่อเปิดหน้าใดก็ได้ หายเมื่อเปิดหน้าประวัติ; เจ้าของบัญชีเห็นเวลาและ IP ที่เข้าครั้งก่อนในเมนูบัญชี DDoS ขนาดใหญ่ยังต้องกันที่ไฟร์วอลล์/IIS
- Maintenance ใช้หน้า 503 แบบ Standalone และสถานะจาก meters/maintenance.py ควบคุมผ่านคำสั่ง maintenance on/off; แจ้งล่วงหน้าด้วย maintenance announce "เริ่ม" "สิ้นสุด" [--message] (ไฟล์ข้างไฟล์ธง แถบเหลืองใน 3 วันก่อนเริ่ม แถบส้มปิดไม่ได้ใน 2 ชั่วโมงสุดท้าย หายเองเมื่อถึงเวลา)
- Activity log มี Middleware, เหตุการณ์ใน Transaction ของงาน และสัญญาณ Login/Logout ห้ามถือว่าเพิ่ม View แล้วจะได้ log เฉพาะงานครบอัตโนมัติ
- ติดตั้งบนเซิร์ฟเวอร์ตาม DEPLOY.md (IIS → waitress `serve.py` → NSSM แบบ royal_web) Static ต้อง collectstatic แล้ว Django ส่งจาก STATIC_ROOT เอง (route `static_files` ใน config/urls.py) การรวม Git ไม่ได้ติดตั้ง SQL หรือกำหนดสิทธิ์ K2 ให้อัตโนมัติ

## 9. ช่องว่างที่ตรวจพบ

รายการต่อไปนี้เป็นข้อสังเกตจากโค้ด ยังไม่ได้แก้ในงานเอกสาร:

1. HELP_SECTIONS มีหัวข้อข้อมูลพื้นที่ ภาพรวมพื้นที่เช่า และการปิดรอบของผู้กรอกแล้ว แต่ยังไม่มีหัวข้อเฉพาะหน้าจัดการรอบของ Admin
2. REGISTRY มี handler เปิด/ปิดรอบของ space_profile_preview และ system_settings โดยอ่านผลสำเร็จจาก request.activity_result แล้ว ส่วน space_profile_detail ยังไม่มี handler เฉพาะรายละเอียดการเปลี่ยน 5 ช่อง
3. รายงานย้อนหลังยังไม่ได้เก็บชื่อ Master เป็นประวัติ และยังไม่ได้เก็บข้อมูลแยกทุก Revision
4. เอกสาร space-profile.md เดิมมีรายละเอียดบางส่วนที่ต้องทบทวน เช่น path สคริปต์ติดตั้ง และการอ้าง View ประวัติ ไม่ใช้เป็นหลักฐานว่ามี object นั้นจริง

## 10. การดูแลเอกสาร

เมื่อเปลี่ยน URL สิทธิ์ แหล่งข้อมูล สูตรสรุป หรือ Workflow ให้ปรับเอกสารนี้ เมื่อเปลี่ยน Component/หน้าจอให้ปรับ ui-guidelines.md ด้วย เก็บ Secret และค่าการเชื่อมต่อจริงไว้นอกเอกสาร

การตรวจโค้ดใช้ manage.py check, manage.py test meters และ git diff --check ตาม AGENTS.md ชุดทดสอบเดิมหลายชุดใช้ URL ที่ root; เมื่อทดสอบบนเครื่องที่ตั้ง prefix ต้องแยกค่าทดสอบออกจาก .env จริงหรือใช้ URLconf ของชุดทดสอบให้ตรงกัน
