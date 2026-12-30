# meters/services/activity_log.py
"""
log เหตุการณ์รวมของระบบ (dbo.Contract_activity_log)

ทำไมต้องมี: ทุกตารางที่ระบบนี้เขียนเก็บแค่สถานะล่าสุด -- UserUpdate/DateUpdate
ถูกเขียนทับทุกครั้งที่แก้ จึงไม่มีประวัติว่าเกิดอะไรขึ้นบ้าง และไม่มีตารางไหน
บันทึกเหตุการณ์การอัปโหลดไฟล์เลย

เจ้าของรายการชื่อ Action_type อยู่ที่ไฟล์นี้ (ฝั่ง DB เก็บเป็น varchar เฉยๆ)

ใครเขียน log ที่ไหน
  - เหตุการณ์ยกเลิกสัญญา 3 อย่าง เขียนใน SP เอง (ทรานแซกชันเดียวกับข้อมูลหลัก)
    ดู sql/Contract_activity_log_Hook_Termination.sql
  - นำเข้าไฟล์ Excel เขียนบน cursor เดียวกับการนำเข้า (services/meter_import.py)
  - เหตุการณ์จากหน้าเว็บอื่นทั้งหมด เขียนที่ meters/log_middleware.py หลังงานหลักสำเร็จแล้ว
    และเข้า/ออกระบบเขียนที่ meters/signals.py -- ทั้งสองทางใช้ log_activity_safe()
    ถ้าเขียน log พลาดจะไม่ทำให้งานหลักที่สำเร็จไปแล้วดูเหมือนล้ม

ไม่บันทึก (ตั้งใจ):
  - การติ๊กงวดทีละงวดในหน้ายกเลิกสัญญา -- เกิดบ่อย เป็นแค่ข้อมูลอ้างอิง
    ถ้าลงทุกครั้ง หน้า log จะถูกกลบด้วยรายการเล็กๆ จนหาเหตุการณ์สำคัญไม่เจอ
  - การเปิดดูหน้าต่างๆ (GET) -- log นี้เก็บเฉพาะการเปลี่ยนแปลงข้อมูลและการนำข้อมูลออก
"""
import datetime
import logging
import re

from django.urls import NoReverseMatch, reverse

from .db import get_db_connection
from .sql_utils import _to_sql_like_pattern

logger = logging.getLogger(__name__)

# ประเภทเหตุการณ์ -- key คือค่าที่เก็บใน Contract_activity_log.Action_type
# (ยาวสุดที่ใช้อยู่คือ termination_close_meters 24 ตัวอักษร -- ชื่อใหม่ให้ไม่ยาวกว่านี้
#  เพราะยังไม่ได้เช็คขนาดคอลัมน์ Action_type จริง)

# --- เดิม ---
ACTION_UPLOAD_COMMIT = 'upload_commit'
ACTION_TERMINATION_SAVE = 'termination_save'
ACTION_TERMINATION_DELETE = 'termination_delete'
ACTION_TERMINATION_CLOSE_METERS = 'termination_close_meters'

# --- ใหม่: ทะเบียนมิเตอร์ ---
ACTION_METER_CREATE = 'meter_create'          # เพิ่มมิเตอร์ใหม่ (หน้าจัดการมิเตอร์)
ACTION_METER_UPDATE = 'meter_update'          # แก้ไขมิเตอร์ (หน้าจัดการมิเตอร์)
ACTION_METER_TOGGLE = 'meter_toggle'          # เปิด/ปิดใช้งานมิเตอร์
ACTION_READING_UNLOCK = 'reading_unlock'      # ผู้ดูแลระบบปลดล็อกเลขอ่านที่ตั้งหนี้ SAP แล้ว (services/reading_unlock.py)
ACTION_READING_SAVE = 'reading_save'          # แก้เลขมิเตอร์/เลขอ่านรายรอบ (หน้าแดชบอร์ด > แก้ไข)

# --- ใหม่: Master ระบบไฟฟ้า ---
ACTION_PHASE_CREATE = 'phase_create'
ACTION_PHASE_UPDATE = 'phase_update'
ACTION_PHASE_TOGGLE = 'phase_toggle'          # เปิด/ปิดใช้งานอย่างเดียว ไม่ได้แก้ชื่อ

# --- ใหม่: นำข้อมูลออก ---
ACTION_DOWNLOAD_EXCEL = 'download_excel'      # ดาวน์โหลด Excel (เดือน-ปี + จำนวนรายการ)
ACTION_EXPORT_METERS = 'export_meters'        # ส่งออก Excel จากแดชบอร์ด
ACTION_INVOICE_PRINT = 'invoice_print'        # เปิดหน้าพิมพ์ใบแจ้งหนี้ (เลขตั้งหนี้ SAP ที่พิมพ์)
ACTION_DISHWASH_SAVE = 'dishwash_save'        # บันทึกค่าล้างจานรายเดือน (เพิ่ม/แก้/ลบยอด)

# --- ใหม่: ผู้ดูแลระบบดูในมุมมองกลุ่ม (จำลองสิทธิ์เมนู อ่านอย่างเดียว) ---
ACTION_VIEW_AS_START = 'view_as_start'
ACTION_VIEW_AS_STOP = 'view_as_stop'
ACTION_CT_MASTER_SAVE = 'ct_master_save'     # เพิ่ม/เปิด/ปิดอัตรา CT
ACTION_PERMISSION_SAVE = 'permission_save'   # ผู้ดูแลระบบแก้สิทธิ์เมนูตามกลุ่ม (เขียน K2)
ACTION_ANNOUNCE_SAVE = 'announce_save'       # ตั้ง/ยกเลิกประกาศปิดปรับปรุงล่วงหน้า (ไฟล์ใน var/)

# --- ใหม่: POST ที่ยังไม่ได้ลงทะเบียนใน middleware ---
ACTION_OTHER = 'other_action'

# --- ใหม่: การเข้า/ออกระบบ (เขียนจาก meters/signals.py ไม่ผ่าน middleware) ---
ACTION_LOGIN = 'login'
ACTION_LOGOUT = 'logout'
ACTION_LOGIN_FAILED = 'login_failed'
ACTION_LOGIN_CAPTCHA_FAILED = 'login_captcha_failed'   # ตอบ CAPTCHA ผิด (รหัสผ่านยังไม่ถูกส่งไปตรวจ)
ACTION_LOGIN_LOCKED = 'login_locked'         # พักการล็อกอินหลังผิดครบจำนวน -- แถวเดียวตอนเริ่มพัก
ACTION_SCAN_BLOCKED = 'scan_blocked'         # บล็อกเครื่องมือสแกนช่องโหว่ (meters/scan_guard.py)
ACTION_REQUEST_FLOOD = 'request_flood'       # เรียกหน้าเว็บถี่ผิดปกติ (meters/scan_guard.py)
ACTION_ATTACK_MODE = 'attack_mode'           # หลาย IP โจมตีพร้อมกัน ระบบยกระดับป้องกันชั่วคราว
ACTION_LOGIN_UNUSUAL = 'login_unusual'       # ล็อกอินผ่านจากเครือข่ายที่บัญชีนี้ไม่เคยใช้ -- รหัสผ่านอาจหลุด
ACTION_DOWNLOAD_BLOCKED = 'download_blocked' # นำไฟล์ออกถี่ผิดปกติ หยุดดาวน์โหลดชั่วคราว (meters/scan_guard.py)
ACTION_TWO_PLACES = 'two_places'             # บัญชีเดียวใช้พร้อมกันจาก 2 IP (meters/scan_guard.py)

# เหตุการณ์ที่ต้องเตือนผู้ดูแลระบบบนทุกหน้า (partials/security_alerts.html)
SECURITY_ALERT_ACTIONS = (ACTION_SCAN_BLOCKED, ACTION_LOGIN_LOCKED, ACTION_REQUEST_FLOOD,
                          ACTION_ATTACK_MODE, ACTION_LOGIN_UNUSUAL, ACTION_DOWNLOAD_BLOCKED, ACTION_TWO_PLACES)
LOGIN_HISTORY_DAYS = 90

IP_LOOKUP_DAYS = 30   # ย้อนหาผู้ใช้จาก IP -- IP เปลี่ยนเจ้าของได้ ยิ่งนานยิ่งไม่น่าเชื่อ

# ชื่อที่แสดงบนหน้า log และใช้ค้นหาได้
ACTIVITY_ACTIONS = [
    (ACTION_UPLOAD_COMMIT, 'นำเข้าไฟล์ Excel'),
    (ACTION_DOWNLOAD_EXCEL, 'ดาวน์โหลด Excel'),
    (ACTION_EXPORT_METERS, 'ส่งออกมิเตอร์'),
    (ACTION_INVOICE_PRINT, 'พิมพ์ใบแจ้งหนี้'),
    (ACTION_DISHWASH_SAVE, 'บันทึกค่าล้างจาน'),
    (ACTION_METER_CREATE, 'เพิ่มมิเตอร์'),
    (ACTION_METER_UPDATE, 'แก้ไขมิเตอร์'),
    (ACTION_METER_TOGGLE, 'เปิด/ปิดมิเตอร์'),
    (ACTION_READING_SAVE, 'แก้เลขมิเตอร์/เลขอ่าน'),
    (ACTION_READING_UNLOCK, 'ปลดล็อกเลขที่ตั้งหนี้แล้ว'),
    (ACTION_PHASE_CREATE, 'เพิ่มระบบไฟฟ้า'),
    (ACTION_PHASE_UPDATE, 'แก้ไขระบบไฟฟ้า'),
    (ACTION_PHASE_TOGGLE, 'เปิด/ปิดระบบไฟฟ้า'),
    (ACTION_CT_MASTER_SAVE, 'แก้อัตรา CT'),
    (ACTION_TERMINATION_SAVE, 'บันทึกยกเลิกสัญญา'),
    (ACTION_TERMINATION_DELETE, 'ลบรายการยกเลิก'),
    (ACTION_TERMINATION_CLOSE_METERS, 'ปิดการตั้งหนี้มิเตอร์'),
    (ACTION_VIEW_AS_START, 'เริ่มดูในมุมมองกลุ่ม'),
    (ACTION_VIEW_AS_STOP, 'เลิกดูในมุมมองกลุ่ม'),
    (ACTION_PERMISSION_SAVE, 'แก้สิทธิ์เมนูตามกลุ่ม'),
    (ACTION_ANNOUNCE_SAVE, 'ประกาศปิดปรับปรุง'),
    (ACTION_LOGIN, 'เข้าสู่ระบบ'),
    (ACTION_LOGOUT, 'ออกจากระบบ'),
    (ACTION_LOGIN_FAILED, 'เข้าสู่ระบบไม่สำเร็จ'),
    (ACTION_LOGIN_CAPTCHA_FAILED, 'ตอบ CAPTCHA ผิด'),
    (ACTION_LOGIN_LOCKED, 'พักการเข้าสู่ระบบ'),
    (ACTION_SCAN_BLOCKED, 'พบการสแกนระบบ'),
    (ACTION_REQUEST_FLOOD, 'เรียกใช้งานถี่ผิดปกติ'),
    (ACTION_ATTACK_MODE, 'ถูกโจมตีจากหลายเครื่อง'),
    (ACTION_LOGIN_UNUSUAL, 'เข้าสู่ระบบจากเครือข่ายใหม่'),
    (ACTION_DOWNLOAD_BLOCKED, 'ดาวน์โหลดถี่ผิดปกติ'),
    (ACTION_TWO_PLACES, 'ใช้งานพร้อมกัน 2 ที่'),
    (ACTION_OTHER, 'การดำเนินการอื่น'),
]

# เหตุการณ์แต่ละชนิดเป็นของเมนูไหน (key สิทธิ์เมนู K2) -- คนที่ไม่ใช่ผู้ดูแลระบบเห็น log
# เฉพาะเหตุการณ์ของเมนูที่กลุ่มตัวเองมีสิทธิ์ ส่วนที่ไม่อยู่ในนี้ (เข้า/ออกระบบ ดูในมุมมองกลุ่ม
# การดำเนินการอื่น และ Action_type ที่ไม่รู้จัก) ผู้ดูแลระบบเห็นคนเดียว
ACTION_PERMISSIONS = {
    ACTION_UPLOAD_COMMIT: 'excel_upload',
    ACTION_DOWNLOAD_EXCEL: 'excel_download',
    ACTION_EXPORT_METERS: 'dashboard_view',
    ACTION_READING_SAVE: 'dashboard_view',
    ACTION_READING_UNLOCK: 'dashboard_view',
    ACTION_INVOICE_PRINT: 'invoice_print',
    ACTION_DISHWASH_SAVE: 'dishwash_fee',
    ACTION_METER_CREATE: 'meter_management',
    ACTION_METER_UPDATE: 'meter_management',
    ACTION_METER_TOGGLE: 'meter_management',
    ACTION_PHASE_CREATE: 'phase_management',
    ACTION_PHASE_UPDATE: 'phase_management',
    ACTION_PHASE_TOGGLE: 'phase_management',
    ACTION_CT_MASTER_SAVE: 'ct_management',
    ACTION_TERMINATION_SAVE: 'contract_termination',
    ACTION_TERMINATION_DELETE: 'contract_termination',
    ACTION_TERMINATION_CLOSE_METERS: 'contract_termination',
}


def allowed_actions_for(permissions):
    """รายการ Action_type ที่ผู้ใช้ที่มีสิทธิ์เมนู permissions เห็นได้ """
    permissions = permissions or {}
    return [key for key, _ in ACTIVITY_ACTIONS if permissions.get(ACTION_PERMISSIONS.get(key))]


# ชื่อเหตุการณ์ที่ไม่รู้จัก (เผื่อมี Action_type ในฐานข้อมูลที่ยังไม่ได้ลงทะเบียนที่นี่
# เช่นถูกเขียนจาก SP ที่เพิ่มภายหลัง) -- แสดงค่าดิบดีกว่าซ่อนแถวนั้นไป
ACTION_LABELS = dict(ACTIVITY_ACTIONS)

# ตัดข้อความก่อนส่งเข้า SP กันล้นคอลัมน์ -- ยังไม่ได้เช็คขนาด Ref_text/Detail จริง
# ถ้าคอลัมน์จริงสั้นกว่านี้ให้ลดค่าลงให้ตรง
MAX_REF_TEXT_LEN = 200
MAX_DETAIL_LEN = 500


def add_activity_log(action_type, user_id, contract_id=None, meter_id=None,
                     subarea_id=None, ref_text=None, detail=None, cursor=None):
    """
    เขียน log 1 เหตุการณ์ผ่าน sp_Contract_Activity_Log_Add

    cursor -- ถ้าส่ง cursor ที่กำลังทำงานอยู่เข้ามา จะเขียนบน connection เดิม
    (อยู่ในทรานแซกชันเดียวกับงานหลัก ผู้เรียกเป็นคน commit เอง)
    ถ้าไม่ส่ง จะเปิด connection ใหม่และ commit ให้เลย

    การเขียน log ไม่ควรทำให้งานหลักล้ม -- ผู้เรียกที่ส่ง cursor มาเองต้องเป็นคน
    ตัดสินใจเรื่อง error handling เพราะอยู่ในทรานแซกชันเดียวกัน
    """
    sql = """
        EXEC dbo.sp_Contract_Activity_Log_Add
            @Action_type = ?,
            @UserId      = ?,
            @Contract_id = ?,
            @Meter_id    = ?,
            @SubArea_id  = ?,
            @Ref_text    = ?,
            @Detail      = ?
    """
    params = (action_type, user_id, contract_id, meter_id, subarea_id, ref_text, detail)

    if cursor is not None:
        cursor.execute(sql, *params)
        return

    conn = get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute(sql, *params)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def log_activity_safe(action_type, user_id, **kwargs):
    """
    เขียน log แบบ "พลาดได้โดยไม่กระทบงานหลัก" -- ใช้จาก view หลังงานหลัก commit แล้ว

    ทำไมต้องมี: view ส่วนใหญ่ครอบงานหลักด้วย try/except Exception แล้วแสดง
    "บันทึกไม่สำเร็จ" ถ้าเรียก add_activity_log ตรงๆ ในบล็อกเดียวกัน แล้ว log พลาด
    ผู้ใช้จะเห็นว่าบันทึกไม่สำเร็จทั้งที่ข้อมูลหลักถูกบันทึกไปแล้ว และกดซ้ำจนซ้ำซ้อน

    ฟังก์ชันนี้เปิด connection ของตัวเอง (ไม่รับ cursor) และกลืน error ลง logger
    -- ผลเสียคือ log อาจหายเงียบๆ ได้ ให้ดู error ในล็อกของเซิร์ฟเวอร์ (logger 'meters.services.activity_log')

    ห้ามใช้ในโค้ดที่อยู่ในทรานแซกชันเดียวกับงานหลัก (ที่ส่ง cursor เข้า add_activity_log)
    เพราะต้องการให้ล้มพร้อมกัน

    คืน True ถ้าเขียนสำเร็จ
    """
    for key, limit in (('ref_text', MAX_REF_TEXT_LEN), ('detail', MAX_DETAIL_LEN)):
        value = kwargs.get(key)
        if value is not None:
            value = str(value)
            kwargs[key] = value if len(value) <= limit else value[:limit - 1] + '…'
    try:
        add_activity_log(action_type, user_id, **kwargs)
        return True
    except Exception:
        logger.exception('เขียน activity log ไม่สำเร็จ (action=%s, user=%s)', action_type, user_id)
        return False


def _row_link(row):
    """
    ปุ่มลัดของคอลัมน์ "ดำเนินการ" -- คืน (url, ข้อความปุ่ม) หรือ (None, None) ถ้าไม่มีหน้าที่เกี่ยวข้อง

    เลือกตามประเภทเหตุการณ์ ไม่ใช่ดูว่ามี id อะไรบ้าง เพราะเหตุการณ์ต่างชนิดเก็บ id ปนกันได้
    (เช่นเลขอ่านเก็บทั้ง Contract_id และ SubArea_id แต่ปุ่มที่ควรเป็นคือไปหน้าพื้นที่นั้น)
    ระบบไฟฟ้าไม่มีคอลัมน์เก็บ id ของรายการใน log จึงพาไปหน้ารายการ ไม่ใช่หน้าแก้ไขตรงตัว
    """
    action = row.get('Action_type')
    try:
        if action in (ACTION_METER_UPDATE, ACTION_METER_TOGGLE) and row.get('Meter_id'):
            return reverse('meter_edit', args=[row['Meter_id']]), 'ดูมิเตอร์ ›'
        if action in (ACTION_READING_SAVE, ACTION_READING_UNLOCK) and row.get('SubArea_id'):
            return reverse('edit_meter', args=[row['SubArea_id']]), 'ดูพื้นที่ ›'
        if action in (ACTION_PHASE_CREATE, ACTION_PHASE_UPDATE, ACTION_PHASE_TOGGLE):
            return reverse('phase_list'), 'ดูระบบไฟฟ้า ›'
        if row.get('Contract_id'):
            return reverse('termination_detail', args=[row['Contract_id']]), 'ดูสัญญา ›'
    except NoReverseMatch:
        pass
    return None, None


_LOG_FROM = """
    FROM dbo.Contract_activity_log g
    LEFT JOIN dbo.Contract_hrd_tr c ON c.Contract_id = g.Contract_id
    OUTER APPLY (
        SELECT TOP 1 x.CompanyName
        FROM dbo.Contract_customer_tr x
        WHERE TRY_CONVERT(int, x.Contract_id) = g.Contract_id
    ) cu
"""


def _actions_in(allowed_actions, column='g.Action_type'):
    """
    เงื่อนไขจำกัดชนิดเหตุการณ์ -- None = ไม่จำกัด (ผู้ดูแลระบบ), [] = ไม่เห็นอะไรเลย
    ค่าใน allowed_actions มาจาก ACTION_PERMISSIONS เท่านั้น แต่ก็ยังส่งเป็นพารามิเตอร์
    """
    if allowed_actions is None:
        return '', []
    allowed_actions = list(allowed_actions)
    if not allowed_actions:
        return ' AND 1 = 0', []
    return f" AND {column} IN ({', '.join('?' * len(allowed_actions))})", allowed_actions


def _log_where(search='', contract_id=None, user=None,
               date_from=None, date_to=None, allowed_actions=None):
    """
    ประกอบ WHERE ของหน้า log -- ทุกตัวกรองทำใน SQL

    เดิมดึง log ทั้งตารางมากรอง/แบ่งหน้าใน Python ซึ่งช้าลงเรื่อยๆ เพราะทุกการเข้า/ออกระบบ
    ก็ถูกบันทึกด้วย (ตารางโตไม่หยุด)

    date_to รวมทั้งวัน -- เทียบ DateEntry < วันถัดไป แทน <= date_to (ไม่งั้นตัดเวลาหลังเที่ยงคืนทิ้ง)
    """
    sql, params = _actions_in(allowed_actions)
    sql = ' WHERE 1 = 1' + sql
    search = (search or '').strip()
    if search:
        like = _to_sql_like_pattern(search)
        sql += """ AND (LTRIM(RTRIM(c.Contract_code)) LIKE ?
                        OR cu.CompanyName LIKE ?
                        OR g.UserEntry LIKE ?
                        OR g.Ref_text LIKE ?"""
        params += [like, like, like, like]
        # ฐานข้อมูลเก็บเหตุการณ์เป็นรหัส จึงหาจากชื่อไทยที่แสดงบนหน้าจอให้
        actions = [key for key, label in ACTIVITY_ACTIONS if search.lower() in label.lower()]
        if actions:
            sql += f" OR g.Action_type IN ({', '.join('?' * len(actions))})"
            params += actions
        sql += ')'
    if contract_id is not None:
        sql += ' AND g.Contract_id = ?'
        params.append(int(contract_id))
    if user:
        sql += ' AND g.UserEntry = ?'
        params.append(user)
    if date_from:
        sql += ' AND g.DateEntry >= ?'
        params.append(date_from)
    if date_to:
        sql += ' AND g.DateEntry < ?'
        params.append(date_to + datetime.timedelta(days=1))
    return sql, params


def count_activity_log(**filters):
    """จำนวนรายการ log ที่ตรงตัวกรอง (ใช้กับตัวแบ่งหน้า)"""
    where, params = _log_where(**filters)
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute('SELECT COUNT(*)' + _LOG_FROM + where, params)
        return int(cursor.fetchone()[0])
    finally:
        conn.close()


def fetch_activity_log(offset=0, limit=None, **filters):
    """
    ดึง log เหตุการณ์ เรียงเวลาล่าสุดก่อน เฉพาะช่วง offset/limit (แบ่งหน้าใน SQL)

    ตัวกรอง (ดู _log_where): search, contract_id, user, date_from, date_to, allowed_actions
      search -- รหัสสัญญา / ชื่อลูกค้า / ชื่อผู้ทำรายการ / ข้อความอ้างอิง / ชื่อเหตุการณ์

    join Contract_hrd_tr เพื่อเอารหัสสัญญามาแสดง (log เก็บแค่ Contract_id)
    และ OUTER APPLY หาชื่อลูกค้า -- Contract_customer_tr.Contract_id เป็น nvarchar
    ส่วน Contract_hrd_tr.Contract_id เป็น int จึงต้องใช้ TRY_CONVERT ไม่ใช่ join ตรงๆ
    """
    where, params = _log_where(**filters)
    sql = """
        SELECT g.Log_id, g.Action_type, g.Contract_id, g.Meter_id, g.SubArea_id,
               g.Ref_text, g.Detail, g.UserEntry, g.DateEntry,
               c.Contract_code, cu.CompanyName
    """ + _LOG_FROM + where + ' ORDER BY g.DateEntry DESC, g.Log_id DESC'
    if limit is not None:
        sql += ' OFFSET ? ROWS FETCH NEXT ? ROWS ONLY'
        params = params + [int(offset), int(limit)]

    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(sql, params)
        columns = [c[0] for c in cursor.description]
        rows = [dict(zip(columns, row)) for row in cursor.fetchall()]
        for r in rows:
            r['action_url'], r['action_text'] = _row_link(r)
        return rows
    finally:
        conn.close()


def fetch_activity_users(search='', contract_id=None, allowed_actions=None):
    """
    รายชื่อผู้ทำรายการสำหรับ dropdown -- กรองด้วยตัวกรองอื่นยกเว้นผู้ใช้/วันที่
    (เหมือนพฤติกรรมเดิม: เปลี่ยนผู้ใช้ได้ต่อเนื่องโดยรายชื่อไม่หดตามตัวที่เลือกอยู่)
    """
    where, params = _log_where(search=search, contract_id=contract_id,
                               allowed_actions=allowed_actions)
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            'SELECT DISTINCT g.UserEntry' + _LOG_FROM + where
            + ' AND g.UserEntry IS NOT NULL ORDER BY g.UserEntry',
            params,
        )
        return [row[0] for row in cursor.fetchall() if row[0]]
    finally:
        conn.close()


def _with_names(cursor, users):
    """['somchai'] -> {'somchai': 'สมชาย ใจดี (somchai)'} -- ไม่พบบุคลากรได้ชื่อบัญชีเดิม"""
    if not users:
        return {}
    cursor.execute(
        f"""
        SELECT person.BUASRI_ID, person.PERSON_FNAME_TH, person.PERSON_LNAME_TH
        FROM [EMPLOYEE].[SAP_FI].[dbo].[v_sarabun_ess_Person] AS person
        WHERE person.BUASRI_ID COLLATE SQL_Latin1_General_CP1_CI_AS IN ({', '.join('?' * len(users))})
        """,
        *users,
    )
    names = {row[0].strip().lower(): f'{row[1] or ""} {row[2] or ""}'.strip() for row in cursor.fetchall()}
    return {u: f'{names[u.lower()]} ({u})' if names.get(u.lower()) else u for u in users}


# เหตุการณ์ที่ยังไม่รู้ว่าใครทำ (ชื่อที่บันทึกเป็นแค่ข้อความที่พิมพ์มา) -- หน้า log ช่วยเดาชื่อจาก IP ให้
_UNKNOWN_PERSON_ACTIONS = {ACTION_LOGIN_FAILED, ACTION_LOGIN_CAPTCHA_FAILED, ACTION_LOGIN_LOCKED, ACTION_SCAN_BLOCKED}


def add_likely_users(rows):
    """
    ใส่ r['likely_users'] = คนที่ล็อกอินสำเร็จจาก IP เดียวกันภายใน IP_LOOKUP_DAYS วันก่อนหรือหลังเหตุการณ์
    ใกล้เวลานั้นที่สุดก่อน ไม่เกิน 3 คน -- เป็นเบาะแส IP เดียวอาจใช้กันหลายคน
    """
    wanted = []
    for row in rows:
        found = re.search(r'\bIP ([0-9A-Fa-f.:]+)', row.get('Detail') or '')
        # การพัก/บล็อกทั้ง IP มีชื่อผู้ใช้อยู่ในข้อความแล้ว (scan_guard.describe_ip)
        if found and row['Action_type'] in _UNKNOWN_PERSON_ACTIONS and 'ผู้ที่เคยเข้าสู่ระบบ' not in row['Detail']:
            wanted.append((row, found[1]))
    if not wanted:
        return
    window = datetime.timedelta(days=IP_LOOKUP_DAYS)
    ips = sorted({ip for _, ip in wanted})
    # signals.py เขียนแถวล็อกอินให้ IP เป็นคำสุดท้ายเสมอ
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            f"""
            SELECT login.ip, login.UserEntry, MAX(login.DateEntry)
            FROM (
                SELECT RIGHT(Detail, CHARINDEX(' ', REVERSE(Detail) + ' ') - 1) AS ip, UserEntry, DateEntry
                FROM dbo.Contract_activity_log
                WHERE Action_type = ? AND DateEntry BETWEEN ? AND ?
            ) AS login
            WHERE login.ip IN ({', '.join('?' * len(ips))})
            GROUP BY login.ip, login.UserEntry, CONVERT(date, login.DateEntry)
            """,
            ACTION_LOGIN, min(row['DateEntry'] for row, _ in wanted) - window,
            max(row['DateEntry'] for row, _ in wanted) + window, *ips,
        )
        logins = [(ip, user.strip(), at) for ip, user, at in cursor.fetchall() if user]
        chosen = []
        for row, ip in wanted:
            near = sorted((abs(at - row['DateEntry']), user) for d, user, at in logins
                          if d == ip and abs(at - row['DateEntry']) <= window)
            chosen.append((row, list(dict.fromkeys(user for _, user in near))[:3]))
        names = _with_names(cursor, sorted({user for _, users in chosen for user in users}))
    finally:
        conn.close()
    for row, users in chosen:
        row['likely_users'] = [names[user] for user in users]


def fetch_login_history(username):
    """การล็อกอินสำเร็จของบัญชีนี้ [(IP, เวลา)] ล่าสุดก่อน ใน LOGIN_HISTORY_DAYS วัน"""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT TOP 500 Detail, DateEntry
            FROM dbo.Contract_activity_log
            WHERE Action_type = ? AND UserEntry = ? AND DateEntry >= DATEADD(day, ?, GETDATE())
            ORDER BY DateEntry DESC
            """,
            ACTION_LOGIN, username, -LOGIN_HISTORY_DAYS,
        )
        return [(detail.rpartition('IP ')[2].strip(), at) for detail, at in cursor.fetchall() if detail]
    finally:
        conn.close()


def fetch_security_alerts():
    """เหตุการณ์ที่ต้องเตือนผู้ดูแลใน 24 ชั่วโมง ล่าสุดก่อน ไม่เกิน 50 แถว"""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            f"""
            SELECT TOP 50 Log_id, Action_type, UserEntry, Detail, DateEntry
            FROM dbo.Contract_activity_log
            WHERE Action_type IN ({', '.join('?' * len(SECURITY_ALERT_ACTIONS))})
              AND DateEntry >= DATEADD(hour, -24, GETDATE())
            ORDER BY Log_id DESC
            """,
            *SECURITY_ALERT_ACTIONS,
        )
        return [{'id': row[0], 'label': ACTION_LABELS[row[1]], 'user': row[2], 'detail': row[3], 'at': row[4]}
                for row in cursor.fetchall()]
    finally:
        conn.close()


def fetch_users_by_ip(ip):
    """คนที่ล็อกอินสำเร็จจาก IP นี้ล่าสุดไม่เกิน 5 คน เป็นข้อความ 'ชื่อ สกุล (buasri)' -- เป็นเบาะแส ไม่ใช่หลักฐานว่าเป็นคนทำ"""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        # signals.py เขียน Detail ลงท้ายด้วย 'IP <ip>' เสมอ จึงไม่ปนกับ IP ที่ขึ้นต้นเหมือนกัน
        cursor.execute(
            """
            SELECT TOP 5 UserEntry
            FROM dbo.Contract_activity_log
            WHERE Action_type = ? AND Detail LIKE ? AND DateEntry >= DATEADD(day, ?, GETDATE())
            GROUP BY UserEntry
            ORDER BY MAX(DateEntry) DESC
            """,
            ACTION_LOGIN, f'%IP {ip}', -IP_LOOKUP_DAYS,
        )
        users = [row[0].strip() for row in cursor.fetchall() if row[0]]
        return list(_with_names(cursor, users).values())
    finally:
        conn.close()


def fetch_log_head(after_id=0, allowed_actions=None):
    """
    ใช้กับการเช็ครายการใหม่ของหน้า log (polling) -- query เบา ไม่ join ไม่ดึงแถว
    คืน (Log_id ล่าสุด, จำนวนรายการที่ Log_id > after_id)
    allowed_actions จำกัดชนิดเหตุการณ์เหมือนหน้ารายการ (ไม่งั้นแถบ "รายการใหม่" นับของเมนูอื่นด้วย)
    """
    limit_sql, limit_params = _actions_in(allowed_actions, column='Action_type')
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT ISNULL(MAX(Log_id), 0),
                   ISNULL(SUM(CASE WHEN Log_id > ? THEN 1 ELSE 0 END), 0)
            FROM dbo.Contract_activity_log
            WHERE 1 = 1""" + limit_sql,
            int(after_id or 0), *limit_params,
        )
        latest, new = cursor.fetchone()
        return int(latest), int(new)
    finally:
        conn.close()


def count_activity_by_action():
    """นับจำนวน log แยกตามประเภทเหตุการณ์ -- ตัวเลขต่อประเภท"""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT Action_type, COUNT(*) AS n
            FROM dbo.Contract_activity_log
            GROUP BY Action_type
            """
        )
        return {row[0]: row[1] for row in cursor.fetchall()}
    finally:
        conn.close()
