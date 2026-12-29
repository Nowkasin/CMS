# meters/services/excel_import.py
"""
ทุกอย่างที่เกี่ยวกับการอ่าน/แปลงไฟล์ Excel ตอน step1_upload (parse_excel_staged)
รวมถึง lookup ที่ใช้ตรวจสอบข้อมูลระหว่าง parse (find_subarea, find_contract_by_code)
"""
from collections import Counter
from decimal import Decimal

from django.conf import settings
from openpyxl import load_workbook

from .db import get_db_connection
from .billing import (DEFAULT_LOSS_PCT, OWNER_DOC_TYPE, OWNER_LABELS, compute_reading, effective_loss_pct,
                      effective_unit_price, fetch_reading_history, meter_billing_info, owner_unit_of)
from .meter_import import billed_change_message, find_existing_meter

STATUS_MAP = {
    'สัญญา': '1', 'ต่อสัญญา': '3', 'ไม่ต่อสัญญา': '4',
    'ยกเลิกสัญญา': '5', 'รอปิดสัญญา': '8', 'ปิดสัญญา': '9',
}

# ยอดในไฟล์ต่างจากยอดที่ระบบคิดเกินนี้ (บาท) จึงเตือน -- กันเศษจากการปัดคนละจุด
AMOUNT_TOLERANCE = Decimal('1.00')

# ไฟล์จิ๋วประกาศชีทกว้าง/ยาวสุดของ Excel ได้ (68 KB ทำให้อ่านค้าง) -- จำกัดที่อ่านจริง รวมแถวว่าง
MAX_SCAN_COLUMNS = 200
MAX_SCAN_ROWS = 50_000

COL_KEYS = {
    'YEAR': ['ปีที่สร้างสัญญา'],
    'CUSTOMER_NAME': ['ชื่อลูกหนี้'],
    'TAX_ID': ['เลข13หลัก'],
    'CONTRACT_NO': ['เลขที่สัญญา'],
    'CONTRACT_CODE': ['รหัสสัญญา'],
    'LOCATION': ['Location_id'],       # อาจไม่มีในบางไฟล์ -- ต้องเช็ค None ก่อนใช้
    'LOCATION_NAME': ['สถานที่ตั้ง'],
    'AREA': ['Area_id'],
    'AREA_NAME': ['พื้นที่ตามที่ตั้งพื้นที่เช่า'],
    'SUBAREA': ['SubArea_id'],
    'SUBAREA_NAME': ['พื้นที่ย่อยตามที่ตั้งพื้นที่เช่า'],
    'STATUS': ['สถานะสัญญา'],
    'CONFIRM': ['ยืนยันพื้นที่ที่คิดค่า'],
    'METER_NO': ['เลขประจำเครื่องวัด'],
    'PHASE': ['ระบบไฟฟ้า'],
    # --- เลขอ่านมิเตอร์ (ใช้ทั้งชีทน้ำและไฟ) ---
    # header จริงในไฟล์คือ 'เลขที่อ่านครั้งหลัง ตย. พ.ค.69' -- ข้อความ ตย. ท้ายหัวเปลี่ยนทุกเดือน
    # แต่ build_column_map เทียบแบบ "มีคำนี้อยู่ในหัว" จึงไม่กระทบ ห้ามใส่ ตย./เดือนในคีย์
    # หมายเหตุ: ในไฟล์คอลัมน์ "หลัง" อยู่ก่อนคอลัมน์ "ก่อน" -- map ตามชื่อ ไม่ใช้ตำแหน่ง
    'READING_AFTER': ['เลขที่อ่านครั้งหลัง'],
    'READING_BEFORE': ['เลขที่อ่านครั้งก่อน'],
    'READ_DATE': ['วันที่อ่านเลขมิเตอร์'],
    # หน่วยงานเจ้าของมิเตอร์ของแถว: DR = กายภาพ, 61 = ยั่งยืน (อาจไม่มีในไฟล์เก่า)
    'DOC_TYPE': ['Document Type'],
    'AMOUNT': ['จำนวนเงินที่ต้องชำระ'],
}


def build_column_map(header_row):
    col_map = {}
    for field, keywords in COL_KEYS.items():
        for i, header in enumerate(header_row):
            if header and all(kw in str(header) for kw in keywords):
                col_map[field] = i
                break
    return col_map


def _cell(row, idx):
    """
    อ่านค่าจาก row ตาม index อย่างปลอดภัย -- โหมด read_only ของ openpyxl อาจคืนแถวที่สั้นกว่า
    header (ตัดเซลล์ว่างท้ายแถวทิ้ง) ถ้าเข้าถึง row[idx] ตรงๆ จะ IndexError
    """
    if idx is None or idx >= len(row):
        return None
    return row[idx]


def _parse_reading(raw):
    """
    แปลงเลขอ่านมิเตอร์จากเซลล์ Excel เป็นตัวเลข
    คืน (value, ok) -- ok=False แปลว่าเซลล์ไม่ว่างแต่แปลงเป็นตัวเลขไม่ได้ (ต้องเตือนผู้ใช้
    ไม่ใช่ข้ามเงียบๆ) ส่วนเซลล์ว่างจริงคืน (None, True)
    รองรับ int/float, ข้อความแบบ '1,234.50', และเลขที่เก็บเป็นข้อความ
    คืน int ถ้าเป็นจำนวนเต็ม เพื่อให้ JSON ใน session / การแสดงผลไม่เป็น 592.0
    """
    if raw is None or isinstance(raw, bool):
        return None, raw is None
    if isinstance(raw, (int, float)):
        val = float(raw)
    else:
        s = str(raw).replace(',', '').replace('\u00a0', '').strip()
        if s in ('', '-'):
            return None, True
        try:
            val = float(s)
        except ValueError:
            return None, False
    return (int(val) if val.is_integer() else val), True


def _json_safe(raw):
    """
    แปลงค่าจากเซลล์ให้เก็บลง session (JSONSerializer) ได้เสมอ

    ค่าที่เก็บดิบจาก Excel (ปีสัญญา ชื่อลูกหนี้ เลข 13 หลัก ฯลฯ) อาจเป็น datetime/time ถ้าเซลล์
    ถูกจัดรูปแบบเป็นวันที่ -- เดิมเก็บลง session ตรงๆ แล้วพังเป็นหน้า 500 ตอน Django บันทึก session
    ท้าย request (หลัง view ทำงานเสร็จแล้ว จึงไม่มี try/except ไหนรับได้)
    """
    if raw is None or isinstance(raw, (str, bool, int)):
        return raw
    if isinstance(raw, float):
        return int(raw) if raw.is_integer() else raw
    if hasattr(raw, 'year') and hasattr(raw, 'month'):
        return _parse_read_date(raw)
    return str(raw)


def _clean_text(raw):
    """
    ค่าข้อความจากเซลล์ -> str ที่ตัดช่องว่างแล้ว หรือ None
    ตัวเลขจำนวนเต็มที่ Excel เก็บเป็น float (12345.0) แปลงเป็น '12345' -- เดิมได้ '12345.0'
    ซึ่งไม่ตรงกับเลขมิเตอร์ในทะเบียน ทำให้นำเข้าแล้วได้มิเตอร์ซ้ำ
    """
    if raw is None:
        return None
    if isinstance(raw, float) and raw.is_integer():
        raw = int(raw)
    text = str(raw).strip()
    return text or None


def _is_confirmed(raw):
    """ช่อง 'ยืนยันพื้นที่ที่คิดค่า' = 1 -- รับทั้งตัวเลข 1/1.0 และข้อความ '1' (เซลล์ที่จัดรูปแบบเป็น Text)"""
    if isinstance(raw, bool):
        return False
    if isinstance(raw, (int, float)):
        return raw == 1
    return _clean_text(raw) == '1'


def _parse_read_date(raw):
    """
    วันที่อ่านมิเตอร์ -- ในไฟล์เป็นข้อความ '25/5/2569' แต่ถ้า Excel เก็บเป็นวันที่จริงจะได้
    datetime ซึ่ง JSON serialize ลง session ไม่ได้ จึงแปลงเป็นข้อความ d/m/พ.ศ. ให้เสมอ
    """
    if raw is None:
        return None
    if hasattr(raw, 'strftime'):
        year = raw.year + 543 if raw.year < 2400 else raw.year
        return f'{raw.day}/{raw.month}/{year}'
    s = str(raw).strip()
    return s or None


def _read_date_period(text):
    """'25/5/2569' -> (5, 2569) -- ค.ศ. แปลงเป็น พ.ศ. อ่านไม่ออก = None"""
    try:
        _day, month, year = (int(p) for p in str(text).split('/'))
    except (TypeError, ValueError):
        return None
    return (month, year + 543 if year < 2400 else year) if 1 <= month <= 12 else None


def period_warnings(rows, billing_year_be, billing_month, thai_months):
    """
    เตือนเมื่อไฟล์น่าจะเป็นของรอบบิลอื่นที่ไม่ใช่รอบที่เลือก (เลือกเดือนผิดในขั้นที่ 1) -- เตือนอย่างเดียว ไม่บล็อก
      1) วันที่อ่านเลขในไฟล์ส่วนใหญ่ไม่อยู่ในเดือนที่เลือกหรือเดือนถัดไป (บางที่จดต้นเดือนถัดไป)
      2) เลขก่อนในไฟล์ไม่ตรงกับเลขหลังของเดือนก่อนหน้าที่บันทึกไว้ เกินครึ่งของมิเตอร์ที่เทียบได้
         (ทีละแถวไม่ตรงอาจเกิดจริงได้ เช่น เปลี่ยนเครื่อง จึงดูทั้งไฟล์)
    """
    warnings = []
    label = lambda m, y: f'{thai_months[m - 1]} {y}'
    next_period = (1, billing_year_be + 1) if billing_month == 12 else (billing_month + 1, billing_year_be)
    prev_period = (12, billing_year_be - 1) if billing_month == 1 else (billing_month - 1, billing_year_be)
    usable = [r for r in rows if r.get('status') != 'skip']

    dated = [p for p in (_read_date_period(r.get('read_date')) for r in usable) if p]
    if dated:
        top, count = Counter(dated).most_common(1)[0]
        if top not in ((billing_month, billing_year_be), next_period) and count * 2 > len(dated):
            warnings.append(f'วันที่อ่านเลขในไฟล์ส่วนใหญ่เป็นเดือน {label(*top)} '
                            f'แต่เลือกรอบบิล {label(billing_month, billing_year_be)} -- ตรวจว่าเลือกเดือนถูกหรือไม่')

    pairs = {}   # มิเตอร์ที่มีสองสัญญาในไฟล์ (เปลี่ยนผู้เช่ากลางรอบ) เทียบเลขก่อนของคนแรก
    for r in usable:
        if r.get('existing_meter_id') and r.get('reading_before') is not None:
            meter_id = int(r['existing_meter_id'])
            pairs[meter_id] = min(pairs.get(meter_id, r['reading_before']), r['reading_before'])
    if pairs:
        history = fetch_reading_history(list(pairs), billing_year_be, billing_month, periods=1)
        checked = [(before, history[m]['last_after']) for m, before in pairs.items()
                   if m in history and history[m]['last_period'] == prev_period
                   and history[m]['last_after'] is not None]
        mismatched = sum(1 for before, last in checked if before != last)
        if checked and mismatched * 2 > len(checked):
            warnings.append(f'เลขอ่านครั้งก่อนในไฟล์ไม่ตรงกับเลขครั้งหลังของรอบ {label(*prev_period)} '
                            f'ที่บันทึกไว้ {mismatched:,} จาก {len(checked):,} มิเตอร์ -- ไฟล์อาจเป็นของเดือนอื่น')
    return warnings


def flag_readings_below_previous(parsed, billing_year_be, billing_month):
    """
    เลขหลังในไฟล์ต้องไม่น้อยกว่าเลขหลังรอบล่าสุดก่อนหน้าที่บันทึกไว้ (ผู้ใช้สั่ง 2026-12-22)
    -- จับได้แม้เลขก่อนในไฟล์จะพิมพ์ผิดจนผ่านกฎ หลัง >= ก่อน ในแถว; น้อยกว่า = error (บล็อกที่ Step 2)
    ตรวจเฉพาะมิเตอร์ที่มีในระบบแล้ว (duplicate) แก้ parsed['rows'] และ parsed['summary'] ในที่
    """
    targets = [r for r in parsed['rows'] if r.get('status') == 'duplicate'
               and r.get('existing_meter_id') and r.get('reading_after') is not None]
    if not targets:
        return
    history = fetch_reading_history([r['existing_meter_id'] for r in targets],
                                    billing_year_be, billing_month, periods=1)
    for r in targets:
        info = history.get(int(r['existing_meter_id'])) or {}
        last = info.get('last_after')
        if last is not None and r['reading_after'] < last:
            month, year = info['last_period']
            r['status'] = 'error'
            r['message'] = (f"เลขหลัง ({r['reading_after']:,}) น้อยกว่าเลขหลังรอบ {month}/{year} ที่บันทึกไว้ "
                            f"({int(last):,}) -- มิเตอร์เดินไปข้างหน้าเท่านั้น ตรวจสอบว่าพิมพ์ผิดหรือเลือกเดือนผิด "
                            f"(ถ้าเปลี่ยนเครื่อง/หมุนครบรอบให้แจ้งผู้ดูแลระบบ)")
            parsed['summary']['duplicate'] -= 1
            parsed['summary']['error'] += 1


def flag_billed_readings(parsed, billing_year_be, billing_month):
    """
    เลขอ่านรอบนี้ตั้งหนี้ SAP แล้วแต่ไฟล์ส่งเลขอื่นมา = error ตั้งแต่ Step 2 (เลขเท่าเดิมผ่านได้)
    ตัวกันจริงอยู่ที่ sp_meter_reading_save ตอนบันทึก แก้ parsed['rows'] และ parsed['summary'] ในที่
    """
    targets = [r for r in parsed['rows'] if r.get('status') == 'duplicate'
               and r.get('existing_meter_id') and r.get('reading_after') is not None]
    if not targets:
        return
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT Meter_id, Contract_id, Contract_fi_doc, Reading_before, Reading_after
            FROM dbo.Contract_meter_reading_tr
            WHERE Billing_year_be = ? AND Billing_month = ?
            """,
            billing_year_be, billing_month,
        )
        saved = {(meter, contract): rest for meter, contract, *rest in cursor.fetchall()}
    finally:
        conn.close()
    for r in targets:
        meter_id = int(r['existing_meter_id'])
        row = saved.get((meter_id, r.get('db_contract_id'))) or saved.get((meter_id, None))
        if not row or not row[0]:
            continue
        message = billed_change_message(row[0], row[1:], (r.get('reading_before'), r['reading_after']))
        if message:
            r['status'] = 'error'
            r['message'] = message
            parsed['summary']['duplicate'] -= 1
            parsed['summary']['error'] += 1


def find_subarea(area_id, subarea_id, location_id=None):
    """
    หาพื้นที่ในฐานข้อมูล คืนค่าเป็น row (Location_id, Area_id, SubArea_id, SubArea_name)
    หรือ None -- เวลาไม่มี location_id ส่งเข้ามา ต้องเอา Location_id จาก row ที่เจอนี้ไปใช้ต่อ
    ตอนบันทึกจริง (sp_Contract_Meter_Save ต้องการ @Location_id แบบ NOT NULL เสมอ)

    ใช้ LTRIM(RTRIM(...)) ทุกฝั่งเทียบ เพราะเจอมาแล้วว่า Contract_hrd_tr.Contract_code
    บางแถวมีอักขระแฝงต่อท้าย (ดู find_contract_by_code) เผื่อ Location_id/Area_id/
    SubArea_id มีปัญหาเดียวกันได้เหมือนกัน กันไว้ก่อนทั้งหมด
    """
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        if location_id:
            cursor.execute(
                """
                SELECT Location_id, Area_id, SubArea_id, SubArea_name
                FROM dbo.Contract_location_subarea_ms
                WHERE LTRIM(RTRIM(Location_id)) = LTRIM(RTRIM(?))
                  AND LTRIM(RTRIM(Area_id)) = LTRIM(RTRIM(?))
                  AND LTRIM(RTRIM(SubArea_id)) = LTRIM(RTRIM(?))
                """,
                location_id, area_id, subarea_id,
            )
        else:
            cursor.execute(
                """
                SELECT Location_id, Area_id, SubArea_id, SubArea_name
                FROM dbo.Contract_location_subarea_ms
                WHERE LTRIM(RTRIM(Area_id)) = LTRIM(RTRIM(?))
                  AND LTRIM(RTRIM(SubArea_id)) = LTRIM(RTRIM(?))
                """,
                area_id, subarea_id,
            )
        return cursor.fetchone()
    finally:
        conn.close()


def find_contract_by_code(contract_code):
    """
    เช็คว่ารหัสสัญญานี้มีอยู่จริงใน Contract_hrd_tr หรือไม่

    ใช้ TRIM ทั้ง 2 ฝั่งก่อนเทียบ เพราะเจอแล้วว่าบางแถวใน Contract_hrd_tr
    มีอักขระที่มองไม่เห็น (ช่องว่างเกิน/ขึ้นบรรทัดใหม่) ติดอยู่ท้ายค่า Contract_code
    (เช่น 'AI5-AI6/2569' จริงๆ เก็บเป็น 'AI5-AI6/2569 ' ในฐานข้อมูล) ทำให้เทียบแบบ
    exact match ตรงๆ ไม่เจอ ทั้งที่ข้อมูลมีอยู่จริง
    """
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT Contract_id, Contract_code FROM dbo.Contract_hrd_tr "
            "WHERE LTRIM(RTRIM(Contract_code)) = LTRIM(RTRIM(?))",
            contract_code,
        )
        return cursor.fetchone()
    finally:
        conn.close()


def find_registered_meter(subarea_id, meter_type_cd, meter_no):
    """
    เช็คตอน parse ว่ามิเตอร์แถวนี้ลงทะเบียนไว้ในระบบแล้วหรือยัง เพื่อบอกผู้ใช้ใน Step 2
    ว่าจะเป็นการอัปเดตตัวเดิม ไม่ใช่สร้างใหม่ (ใช้ logic จับคู่ชุดเดียวกับตอน commit จริง
    -- find_existing_meter ใน meters.py -- เพื่อให้ผลที่โชว์ตรงกับที่จะเกิดขึ้นจริง)
    คืนค่า (Meter_id เดิม, Owner_unit, ข้อมูลคิดเงินจาก meter_billing_info) หรือ None
    """
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        found = find_existing_meter(cursor, subarea_id, meter_type_cd, meter_no)
        if not found:
            return None
        cursor.execute(
            "SELECT Owner_unit, Meter_type_cd, Ct_flag, Ct_primary, Unit_price, Loss_pct, Ct_multiplier "
            "FROM dbo.Contract_meter_ms WHERE Meter_id = ?", found[0])
        row = cursor.fetchone()
        meter = dict(zip(('Owner_unit', 'Meter_type_cd', 'Ct_flag', 'Ct_primary', 'Unit_price', 'Loss_pct',
                          'Ct_multiplier'), row)) if row else None
        return found[0], owner_unit_of(row[0] if row else None), meter_billing_info(meter)
    finally:
        conn.close()


def _check_amount(entry, type_cd, meter_billing):
    """
    ใส่ entry['amount_calc'] (ยอดที่ระบบคิด) และ entry['amount_warning']
    เทียบ "จำนวนเงินที่ต้องชำระ" ในไฟล์กับยอดที่ระบบคิด (ผู้ใช้สั่ง 2026-12-15) -- เตือนอย่างเดียว
    ยอดที่บันทึกจริงมาจาก billing.py เสมอ ยอดต่างมักแปลว่าราคา/CT/ค่าสูญเสียในทะเบียนมิเตอร์ตั้งผิด
    มิเตอร์ใหม่คิดแบบที่ commit จะสร้าง: ไม่มี CT ราคาเริ่มต้น ค่าสูญเสียตามหน่วยงานของแถว
    """
    if meter_billing is None:
        loss = DEFAULT_LOSS_PCT[owner_unit_of(entry.get('owner_unit'))]
        meter_billing = {'multiplier': 1, 'unit_price': effective_unit_price(type_cd, None),
                         'loss_pct': effective_loss_pct(type_cd, loss)}
    calc = compute_reading(entry['reading_before'], entry['reading_after'], meter_billing['multiplier'],
                           meter_billing['unit_price'], meter_billing['loss_pct'])['amount']
    # float เพราะเก็บใน session (JSON) ใช้แสดงผลอย่างเดียว ยอดที่บันทึกคิดใหม่ตอน commit
    entry['amount_calc'] = None if calc is None else float(calc)
    entry['amount_warning'] = ''
    if entry['amount'] is None or calc is None:
        return
    file_amount = Decimal(str(entry['amount']))
    if abs(file_amount - calc) <= AMOUNT_TOLERANCE:
        return
    entry['amount_warning'] = (
        f'ยอดในไฟล์ {file_amount:,.2f} บาท ไม่ตรงกับที่ระบบคิด {calc:,.2f} บาท '
        f'-- ระบบบันทึกตามยอดที่คิด ตรวจราคา/CT/ค่าสูญเสียที่ทะเบียนมิเตอร์')


def find_contract_sheet(sheetnames, keyword):
    candidates = [n for n in sheetnames if n.startswith('สัญญาปี') and keyword in n]
    if len(candidates) > 1:
        raise ValueError(
            f"พบชีทสัญญาที่ขึ้นต้นด้วย 'สัญญาปี' และมีคำว่า {keyword!r} มากกว่า 1 ชีท: {candidates} "
            f"กรุณาตรวจสอบชื่อชีทในไฟล์ Excel"
        )
    return candidates[0] if candidates else None


def parse_excel_staged(uploaded_file, owner_units=None):
    """
    อ่านไฟล์ Excel ที่อัปโหลดมาแล้วแปลงเป็นรายการแถว staged (ยังไม่เขียน DB)

    read_only=True ลดหน่วยความจำตอนอ่าน -- openpyxl โหมดปกติโหลดทุกเซลล์เป็น object
    ไว้ในหน่วยความจำทั้งไฟล์ ไฟล์ใหญ่จะกินแรมมาก ส่วนโหมดนี้อ่านแบบ stream
    เราใช้แค่ iter_rows(values_only=True) จึงไม่ต้องการความสามารถของโหมดปกติ
    ต้อง wb.close() เองในโหมดนี้ (ปล่อย handle ของไฟล์ชั่วคราว)

    โยน ValueError พร้อมข้อความไทยสำหรับผู้ใช้ 2 กรณี -- ชีทชื่อซ้ำเกิน 1
    และหาคอลัมน์ header ไม่เจอ ผู้เรียก (step1_upload) รับไปแสดงบนฟอร์ม

    owner_units = หน่วยงานที่ผู้ใช้นำเข้าได้ (permissions.owner_scope, None = ทั้งหมด) -- แถวของมิเตอร์
    หน่วยงานอื่นเป็น skip พร้อมเหตุผล ส่วนมิเตอร์ใหม่ได้ owner_unit ของผู้ใช้ (ถ้ามีหน่วยงานเดียว)
    """
    wb = load_workbook(uploaded_file, data_only=True, read_only=True)
    try:
        return _parse_workbook(wb, owner_units)
    finally:
        wb.close()


def _parse_workbook(wb, owner_units=None):
    water_sheet = find_contract_sheet(wb.sheetnames, 'น้ำ')
    elec_sheet = find_contract_sheet(wb.sheetnames, 'ไฟ')
    if not water_sheet and not elec_sheet:
        # เดิมคืน 0 แถวเงียบๆ ผู้ใช้ไปถึงหน้ายืนยันแล้วไม่มีอะไรถูกนำเข้าโดยไม่รู้สาเหตุ
        raise ValueError(
            "ไม่พบชีทสัญญาในไฟล์ -- ต้องมีชีทที่ขึ้นต้นด้วย 'สัญญาปี' และมีคำว่า 'น้ำ' หรือ 'ไฟ' "
            "อย่างน้อย 1 ชีท กรุณาตรวจสอบชื่อชีท"
        )

    # ตรวจจำนวนแถวระหว่าง parse (ก่อน query ฐานข้อมูลของแถวนั้น) -- เดิมตรวจหลัง parse เสร็จ
    # ไฟล์ใหญ่จึงยิง query ทุกแถวก่อนถูกปฏิเสธ (3 connection ต่อแถว)
    max_rows = getattr(settings, 'EXCEL_UPLOAD_MAX_ROWS', 5000)

    # cache ผล lookup ภายในไฟล์เดียว -- พื้นที่/สัญญาเดียวกันมักซ้ำหลายแถว (น้ำ+ไฟ)
    subarea_cache = {}
    contract_cache = {}

    def cached_subarea(area_id, subarea_id, loc_id):
        key = (area_id, subarea_id, loc_id)
        if key not in subarea_cache:
            subarea_cache[key] = find_subarea(area_id, subarea_id, loc_id)
        return subarea_cache[key]

    def cached_contract(code):
        if code not in contract_cache:
            contract_cache[code] = find_contract_by_code(code)
        return contract_cache[code]

    rows_out = []
    counter = {'idx': 0}
    # จำ key ที่เจอแล้วในไฟล์นี้ -> ใช้ตรวจแถวซ้ำกันเองภายในไฟล์ (ข้ามทั้ง 2 ชีทน้ำ/ไฟ)
    seen_in_file = {}

    def handle_sheet(sheet_name, type_cd):
        if not sheet_name:
            return
        type_label = 'น้ำ' if type_cd == 9 else 'ไฟฟ้า'

        ws = wb[sheet_name]
        header_row = next(ws.iter_rows(min_row=1, max_row=1, max_col=MAX_SCAN_COLUMNS, values_only=True))
        col = build_column_map(header_row)

        # เลขอ่านมิเตอร์ก่อน/หลังเป็นคอลัมน์บังคับ -- ถ้า header ไม่ตรง ให้แจ้งผู้ใช้ทันที
        # ดีกว่าปล่อยให้นำเข้าโดยไม่มีเลขอ่าน แบบที่เคยเงียบหายมาก่อน
        # (ถ้าต้องการให้ไฟล์เก่าที่ไม่มีคอลัมน์นี้ยังนำเข้าได้ ให้ย้าย 2 ตัวนี้ออกจาก required)
        required = [
            'SUBAREA', 'AREA', 'CONTRACT_NO', 'CONTRACT_CODE', 'CONFIRM', 'METER_NO',
            'READING_AFTER', 'READING_BEFORE',
        ]
        missing = [f for f in required if f not in col]
        if missing:
            raise ValueError(
                f"ชีท '{sheet_name}' หาคอลัมน์ไม่เจอ: {missing} "
                f"กรุณาตรวจสอบชื่อ header แถวแรกของชีทนี้"
            )
        has_location = 'LOCATION' in col

        for scanned, row in enumerate(ws.iter_rows(min_row=2, max_col=MAX_SCAN_COLUMNS, values_only=True), 1):
            if scanned > MAX_SCAN_ROWS:
                raise ValueError(
                    f"ชีท '{sheet_name}' มีแถวเกิน {MAX_SCAN_ROWS:,} แถว (นับแถวว่างด้วย) "
                    f"กรุณาลบแถวว่างท้ายชีทแล้วลองใหม่"
                )
            if not row:
                continue

            subarea_id = _cell(row, col['SUBAREA'])
            area_id = _cell(row, col['AREA'])
            loc_id = _cell(row, col['LOCATION']) if has_location else None
            area_id, subarea_id = _clean_text(area_id), _clean_text(subarea_id)
            loc_id = _clean_text(loc_id)
            if not subarea_id or not area_id:
                continue

            if counter['idx'] >= max_rows:
                raise ValueError(
                    f'ไฟล์นี้มีเกิน {max_rows:,} แถว เกินที่ระบบรับได้ '
                    f'กรุณาแบ่งไฟล์ออกเป็นหลายไฟล์แล้วอัปโหลดทีละไฟล์'
                )

            contract_id = _json_safe(_cell(row, col['CONTRACT_NO']))
            contract_code = _clean_text(_cell(row, col['CONTRACT_CODE']))
            confirm_flag = _cell(row, col['CONFIRM'])
            meter_no_raw = _clean_text(_cell(row, col['METER_NO']))

            # เลขอ่านมิเตอร์ -- อ่านทุกแถวตั้งแต่ต้น แถว error ก็ยังเห็นค่าจริงในตาราง review
            reading_after, after_ok = _parse_reading(_cell(row, col['READING_AFTER']))
            reading_before, before_ok = _parse_reading(_cell(row, col['READING_BEFORE']))

            counter['idx'] += 1
            entry = {
                'idx': counter['idx'],
                'type_cd': type_cd, 'type_label': type_label,
                'contract_year': _json_safe(_cell(row, col['YEAR'])) if 'YEAR' in col else None,
                'customer_name': _json_safe(_cell(row, col['CUSTOMER_NAME'])) if 'CUSTOMER_NAME' in col else None,
                'tax_id': _json_safe(_cell(row, col['TAX_ID'])) if 'TAX_ID' in col else None,
                'location_id': loc_id, 'area_id': area_id,
                'subarea_id': subarea_id,
                'subarea_name': _json_safe(_cell(row, col['SUBAREA_NAME'])) if 'SUBAREA_NAME' in col else None,
                'contract_id': contract_id, 'contract_code': contract_code,
                'meter_no': None, 'meter_no_status': None, 'phase_type': None,
                'reading_before': reading_before,
                'reading_after': reading_after,
                'read_date': _parse_read_date(_cell(row, col['READ_DATE'])) if 'READ_DATE' in col else None,
                'amount': _parse_reading(_cell(row, col['AMOUNT']))[0] if 'AMOUNT' in col else None,
                'status': 'ok', 'message': '',
            }
            # หน่วยงานตาม Document Type (DR/61) -- ค่าอื่น/ว่าง = None แล้วใช้หน่วยงานผู้อัปโหลดแทน
            doc_raw = _cell(row, col['DOC_TYPE']) if 'DOC_TYPE' in col else None
            doc_type = (str(int(doc_raw)) if isinstance(doc_raw, (int, float)) and not isinstance(doc_raw, bool)
                        else str(doc_raw or '').strip().upper())   # 61 อาจมาเป็นตัวเลข 61.0
            row_unit = next((u for u, d in OWNER_DOC_TYPE.items() if d == doc_type), None)

            if not _is_confirmed(confirm_flag) or meter_no_raw == 'ไม่มีมิเตอร์':
                entry['status'] = 'skip'
                entry['message'] = f'ไม่มีการคิดค่า{type_label}ในพื้นที่นี้'
                rows_out.append(entry)
                continue

            # กฎเลขอ่านต้องตรงกับหน้าแก้ไขมิเตอร์ (edit_meter ใน views/dashboard.py) เพราะ commit
            # เรียก save_meter_reading ตัวเดียวกัน: จำนวนเต็ม >= 0 และเลขหลังต้องไม่น้อยกว่าเลขก่อน
            # -- ผิดกฎ = error (บล็อกที่ Step 2) ส่วนขาดไปข้างเดียว/ทั้งคู่ = แค่เตือน (ไม่มีเลขหลัง = ไม่บันทึกเลขอ่าน)
            reading_error = ''
            reading_warning = ''
            if not after_ok or not before_ok:
                reading_error = 'เลขอ่านมิเตอร์ก่อน/หลังไม่ใช่ตัวเลข -- ตรวจสอบเซลล์ในไฟล์'
            elif any(v is not None and (not isinstance(v, int) or v < 0)
                     for v in (reading_before, reading_after)):
                reading_error = 'เลขอ่านมิเตอร์ต้องเป็นจำนวนเต็มและไม่ติดลบ -- ตรวจสอบเซลล์ในไฟล์'
            elif (reading_before is not None and reading_after is not None
                  and reading_after < reading_before):
                reading_error = (
                    f'เลขหลัง ({reading_after:,}) น้อยกว่าเลขก่อน ({reading_before:,}) '
                    f'-- มิเตอร์เดินไปข้างหน้าเท่านั้น ตรวจสอบว่าพิมพ์สลับหรือผิด '
                    f'(ถ้าเปลี่ยนเครื่อง/หมุนครบรอบให้แจ้งผู้ดูแลระบบ)'
                )
            elif reading_before is None and reading_after is None:
                reading_warning = 'ไม่มีเลขอ่านมิเตอร์ก่อนและหลังในแถวนี้ -- จะไม่บันทึกเลขอ่านรอบนี้'
            elif reading_after is None:
                reading_warning = 'ยังไม่มีเลขหลังในแถวนี้ -- จะไม่บันทึกเลขอ่านรอบนี้'
            elif reading_before is None:
                reading_warning = 'ไม่มีเลขก่อนในแถวนี้ -- ระบบคิดหน่วยและยอดเงินไม่ได้'
            entry['reading_warning'] = reading_warning

            # --- เช็คพื้นที่ + แก้บั๊ก Location_id เป็น None ---
            subarea_match = cached_subarea(area_id, subarea_id, loc_id)
            if not subarea_match:
                where = f'{loc_id}/{area_id}/{subarea_id}' if loc_id else f'{area_id}/{subarea_id}'
                entry['status'] = 'error'
                entry['message'] = f'ไม่พบพื้นที่ {where} ในฐานข้อมูล'
                rows_out.append(entry)
                continue

            if not loc_id:
                loc_id = str(subarea_match[0])
                entry['location_id'] = loc_id

            # อ่านเลขมิเตอร์/เฟสจากไฟล์ก่อนเสมอ ไม่ว่าจะเช็ครหัสสัญญาผ่านหรือไม่
            # (แถวไหน error ก็ยังเห็นข้อมูลจริงจากไฟล์ในตาราง review ได้ ไม่ใช่ว่างเปล่า)
            meter_no = None if meter_no_raw in (None, 'มิเตอร์ไม่มีเลข (GEN เลข)') else meter_no_raw
            entry['meter_no'] = meter_no
            entry['meter_no_status'] = 'รอ Gen เลข' if meter_no is None else 'ปกติ'
            if type_cd == 8 and 'PHASE' in col and _cell(row, col['PHASE']):
                entry['phase_type'] = '3เฟส' if '3' in str(_cell(row, col['PHASE'])) else '1เฟส'

            if reading_error:
                entry['status'] = 'error'
                entry['message'] = reading_error
                rows_out.append(entry)
                continue

            # --- เช็ครหัสสัญญาต้องมีอยู่จริงในระบบ (ของเดิมเช็คแค่ไม่ว่างเปล่า) ---
            if not contract_code:
                entry['status'] = 'error'
                entry['message'] = 'ไม่พบรหัสสัญญาในแถวนี้'
                rows_out.append(entry)
                continue

            contract_match = cached_contract(contract_code)
            if not contract_match:
                entry['status'] = 'error'
                entry['message'] = f"ไม่พบรหัสสัญญา '{contract_code}' ในระบบ"
                rows_out.append(entry)
                continue

            # ใช้ Contract_id จริงจาก DB (ตัวเลข ไม่มีปัญหาเรื่องช่องว่าง/อักขระแฝงแบบข้อความ)
            # แทน contract_code ตอนผูกกับสัญญาจริงใน commit_staged_rows -- กันปัญหาเดิม
            # ซ้ำอีกรอบตอน SP เทียบ Contract_code แบบ exact match ภายใน
            entry['db_contract_id'] = contract_match[0]

            # --- เช็คซ้ำ 2 แบบ ให้ผู้ใช้เห็นก่อนกดยืนยันใน Step 3 ---
            # รวมสัญญาในคีย์: เปลี่ยนผู้เช่ากลางรอบ มิเตอร์เดียวกันมีได้สัญญาละแถว (ช่วงเลขทับกันตรวจตอนบันทึก)
            dup_key = (subarea_id, type_cd, entry['meter_no'], entry['db_contract_id'])

            # 1) ซ้ำกันเองในไฟล์ที่อัปโหลดมา -> ข้ามแถวหลัง (แถวแรกครอบคลุมอยู่แล้ว)
            if dup_key in seen_in_file:
                entry['status'] = 'skip'
                entry['message'] = (
                    f"ซ้ำกับแถวที่ {seen_in_file[dup_key]} ในไฟล์นี้ (พื้นที่/ประเภท/เลขเครื่องวัด/สัญญาเดียวกัน) -- ข้ามแถวนี้"
                )
                rows_out.append(entry)
                continue
            seen_in_file[dup_key] = entry['idx']

            # 2) มีอยู่ในทะเบียนมิเตอร์แล้ว -> ยังนำเข้าต่อได้ แต่จะเป็นการอัปเดตตัวเดิม
            #    (commit_staged_rows จะส่ง Meter_id เดิมเข้า SP ให้เข้า branch UPDATE)
            registered = find_registered_meter(subarea_id, type_cd, entry['meter_no'])
            existing_meter_id, owner, meter_billing = registered or (None, None, None)
            # แยกสิทธิ์ตามหน่วยงาน (ผู้ใช้สั่ง 2026-12-14): ข้ามแถวพร้อมแจ้ง บันทึกแถวอื่นตามปกติ
            skip_reason = ''
            if owner_units is not None and registered and owner not in owner_units:
                skip_reason = f'มิเตอร์นี้เป็นของ{OWNER_LABELS[owner]} -- นำเข้าได้เฉพาะมิเตอร์ของหน่วยงานคุณ ข้ามแถวนี้'
            elif owner_units is not None and not registered and not owner_units:
                skip_reason = 'บัญชีนี้ไม่ได้อยู่ในหน่วยงานเจ้าของมิเตอร์ -- สร้างมิเตอร์ใหม่ไม่ได้ ข้ามแถวนี้'
            elif owner_units is not None and not registered and row_unit and row_unit not in owner_units:
                skip_reason = (f'Document Type {doc_type} เป็นของ{OWNER_LABELS[row_unit]} '
                               f'-- นำเข้าได้เฉพาะมิเตอร์ของหน่วยงานคุณ ข้ามแถวนี้')
            if skip_reason:
                entry['status'] = 'skip'
                entry['message'] = skip_reason
                rows_out.append(entry)
                continue
            if not registered and row_unit:
                entry['owner_unit'] = row_unit
            elif not registered and owner_units is not None and len(owner_units) == 1:
                entry['owner_unit'] = next(iter(owner_units))
            if existing_meter_id:
                entry['status'] = 'duplicate'
                entry['existing_meter_id'] = existing_meter_id
                entry['message'] = f"มีมิเตอร์นี้ในระบบแล้ว (Meter_id #{existing_meter_id}) จะอัปเดตตัวเดิม ไม่สร้างใหม่"

            _check_amount(entry, type_cd, meter_billing)

            # แนบคำเตือนเลขอ่านท้าย message (แถว ok / duplicate เท่านั้น)
            if reading_warning:
                entry['message'] = f"{entry['message']} | {reading_warning}" if entry['message'] else reading_warning

            rows_out.append(entry)

    handle_sheet(water_sheet, 9)
    handle_sheet(elec_sheet, 8)

    summary = {
        'total': len(rows_out),
        'ok': sum(1 for r in rows_out if r['status'] == 'ok'),
        'duplicate': sum(1 for r in rows_out if r['status'] == 'duplicate'),
        'skip': sum(1 for r in rows_out if r['status'] == 'skip'),
        'error': sum(1 for r in rows_out if r['status'] == 'error'),
        'amount_mismatch': sum(1 for r in rows_out if r.get('amount_warning')),
    }

    return {
        'rows': rows_out,
        'summary': summary,
        'water_sheet_found': bool(water_sheet),
        'elec_sheet_found': bool(elec_sheet),
    }