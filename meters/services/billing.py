# meters/services/billing.py
"""
คิดหน่วยและยอดเงินค่าน้ำ/ค่าไฟจากเลขอ่านมิเตอร์ (สเปกผู้ใช้ 2026-12-01)

  ผลต่างหน้าปัด = เลขครั้งนี้ - เลขครั้งก่อน
  ตัวคูณ        = Ct_primary / 5 ถ้ามี CT (ทุติยภูมิ 5 A เสมอ) ไม่มี CT = 1
  หน่วยจริง     = ผลต่างหน้าปัด x ตัวคูณ
  ยอดเงิน       = หน่วยจริง x ราคาต่อหน่วย

ค่าที่ใช้คิด (ตัวคูณ/ราคา) ถูกเก็บลงแถวเลขอ่าน ณ ตอนบันทึก (deploy/2026-12-meter-ct)
แก้ CT หรือราคาที่ทะเบียนมิเตอร์ภายหลัง ยอดรอบที่บันทึกไปแล้วจึงไม่เปลี่ยน จนกว่าจะบันทึกรอบนั้นซ้ำ
แถวที่ตั้งหนี้ SAP แล้ว (Contract_fi_doc มีค่า) ไม่ถูกคิดใหม่เด็ดขาด

ไม่แก้ sp_Contract_Meter_Reading_Save -- เรียก SP ตามเดิมแล้ว UPDATE คอลัมน์คิดเงินบน cursor เดียวกัน
จึงอยู่ในทรานแซกชันเดียวกับ SP (commit/rollback พร้อมกัน)
"""
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation

from .db import get_db_connection

WATER_TYPE = 9
ELECTRIC_TYPE = 8

# ราคาเริ่มต้นเมื่อมิเตอร์ยังไม่ได้กำหนด Unit_price (สเปก: น้ำ 20, ไฟ 6 บาท/หน่วย)
DEFAULT_UNIT_PRICE = {WATER_TYPE: Decimal('20.00'), ELECTRIC_TYPE: Decimal('6.00')}

CT_SECONDARY = 5
CT_PRIMARY_OPTIONS = (500, 600, 800, 1600)
MAX_CT_PRIMARY = 100000
MAX_UNIT_PRICE = Decimal('100000')

# เกณฑ์เตือนหน่วยผิดปกติ: สูงกว่าค่าเฉลี่ยกี่เท่า และเฉลี่ยจากกี่รอบก่อนหน้า
UNUSUAL_FACTOR = 2
AVERAGE_PERIODS = 3

_CENT = Decimal('0.01')


def ct_multiplier(ct_flag, ct_primary):
    """ตัวคูณ CT -- ไม่มี CT หรือข้อมูลไม่ครบ = 1"""
    if ct_flag and ct_primary:
        return (Decimal(int(ct_primary)) / CT_SECONDARY).quantize(_CENT)
    return Decimal('1.00')


def effective_unit_price(meter_type_cd, unit_price):
    if unit_price is not None:
        return Decimal(unit_price).quantize(_CENT)
    return DEFAULT_UNIT_PRICE.get(int(meter_type_cd or 0))


def compute_reading(reading_before, reading_after, multiplier, unit_price):
    """
    คืน dict dial_diff / units / amount -- ค่าเป็น None เมื่อคิดไม่ได้
    (เลขไม่ครบ หรือเลขครั้งนี้น้อยกว่าครั้งก่อน ซึ่งหน้าจอบล็อกไว้แล้ว แต่กันข้อมูลเก่าไว้อีกชั้น)
    """
    empty = {'dial_diff': None, 'units': None, 'amount': None}
    if reading_before is None or reading_after is None:
        return empty
    dial = int(reading_after) - int(reading_before)
    if dial < 0:
        return dict(empty, dial_diff=dial)
    units = (Decimal(dial) * Decimal(multiplier)).quantize(_CENT)
    amount = None
    if unit_price is not None:
        amount = (units * Decimal(unit_price)).quantize(_CENT, rounding=ROUND_HALF_UP)
    return {'dial_diff': dial, 'units': units, 'amount': amount}


def meter_billing_info(meter):
    """
    ข้อมูลคิดเงินของมิเตอร์ 1 ตัว (dict จาก fetch_* ที่มี Meter_type_cd/Ct_flag/Ct_primary/Unit_price)
    ใช้แสดงบนหน้าจอและคิดตัวอย่างก่อนบันทึก
    """
    if not meter:
        return None
    flag = bool(meter.get('Ct_flag'))
    primary = meter.get('Ct_primary') if flag else None
    return {
        'ct_flag': flag,
        'ct_primary': primary,
        'multiplier': ct_multiplier(flag, primary),
        'unit_price': effective_unit_price(meter.get('Meter_type_cd'), meter.get('Unit_price')),
        'unit_price_is_default': meter.get('Unit_price') is None,
    }


def parse_ct_settings(meter_type_cd, ct_raw, primary_raw, other_raw, price_raw, errors):
    """
    ตรวจค่าจากฟอร์มทะเบียนมิเตอร์ คืน (ct_flag, ct_primary, unit_price) -- error ใส่ใน errors
    มิเตอร์น้ำไม่มี CT เสมอ ไม่ว่าฟอร์มจะส่งอะไรมา
    price ว่าง = ใช้ราคาเริ่มต้นตามประเภท (เก็บ NULL)
    """
    ct_flag = 0
    ct_primary = None
    if int(meter_type_cd or 0) == ELECTRIC_TYPE and ct_raw == '1':
        ct_flag = 1
        raw = (other_raw if primary_raw == 'other' else primary_raw) or ''
        raw = raw.strip().replace(',', '')
        try:
            ct_primary = int(raw)
        except ValueError:
            errors.append('อัตรา CT ด้านปฐมภูมิต้องเป็นจำนวนเต็ม เช่น 800 (สำหรับ 800/5)')
            ct_primary = None
        else:
            if ct_primary <= CT_SECONDARY:
                errors.append(f'อัตรา CT ด้านปฐมภูมิต้องมากกว่า {CT_SECONDARY} '
                              f'(ถ้ากรอก {ct_primary}/{CT_SECONDARY} ตัวคูณจะไม่เกิน 1 -- ตรวจว่ากรอกสลับกันหรือไม่)')
                ct_primary = None
            elif ct_primary > MAX_CT_PRIMARY:
                errors.append(f'อัตรา CT ด้านปฐมภูมิสูงเกินไป (ไม่เกิน {MAX_CT_PRIMARY:,})')
                ct_primary = None

    unit_price = None
    price_raw = (price_raw or '').strip().replace(',', '')
    if price_raw:
        try:
            unit_price = Decimal(price_raw)
        except InvalidOperation:
            errors.append('ราคาต่อหน่วยต้องเป็นตัวเลข')
        else:
            if not unit_price.is_finite() or unit_price < 0:
                errors.append('ราคาต่อหน่วยต้องไม่ติดลบ')
                unit_price = None
            elif unit_price.as_tuple().exponent < -2:
                errors.append('ราคาต่อหน่วยมีทศนิยมได้ไม่เกิน 2 ตำแหน่ง')
                unit_price = None
            elif unit_price > MAX_UNIT_PRICE:
                errors.append(f'ราคาต่อหน่วยสูงเกินไป (ไม่เกิน {MAX_UNIT_PRICE:,})')
                unit_price = None
            else:
                unit_price = unit_price.quantize(_CENT)
    return ct_flag, ct_primary, unit_price


def save_meter_billing_settings(cursor, meter_id, ct_flag, ct_primary, unit_price, user_id):
    """เขียน CT/ราคาของมิเตอร์บน cursor ที่ส่งมา (ไม่ commit) -- ใช้หลัง sp_Contract_Meter_Save"""
    cursor.execute(
        """
        UPDATE dbo.Contract_meter_ms
        SET Ct_flag = ?, Ct_primary = ?, Unit_price = ?, UserUpdate = ?, DateUpdate = GETDATE()
        WHERE Meter_id = ?
        """,
        1 if ct_flag else 0, ct_primary if ct_flag else None, unit_price, user_id, int(meter_id),
    )


def apply_reading_billing(cursor, reading_id):
    """
    คิดหน่วย/ยอดเงินของแถวเลขอ่านจากค่า CT/ราคาปัจจุบันของมิเตอร์ แล้วเขียนลงแถวนั้น
    (cursor เดียวกับที่เรียก SP บันทึกเลขอ่าน ไม่ commit) คืน dict ผลคำนวณ หรือ None ถ้าไม่ได้คิด
    แถวที่ตั้งหนี้ SAP แล้วข้ามเสมอ -- ยอดที่ส่ง SAP ไปแล้วห้ามเปลี่ยน
    """
    if not reading_id:
        return None
    cursor.execute(
        """
        SELECT rd.Reading_before, rd.Reading_after, rd.Contract_fi_doc,
               ms.Meter_type_cd, ms.Ct_flag, ms.Ct_primary, ms.Unit_price
        FROM dbo.Contract_meter_reading_tr rd
        INNER JOIN dbo.Contract_meter_ms ms ON ms.Meter_id = rd.Meter_id
        WHERE rd.Reading_id = ?
        """,
        int(reading_id),
    )
    row = cursor.fetchone()
    if not row:
        return None
    before, after, fi_doc, type_cd, ct_flag, ct_primary, unit_price = row
    if fi_doc:
        return None
    multiplier = ct_multiplier(ct_flag, ct_primary)
    price = effective_unit_price(type_cd, unit_price)
    result = compute_reading(before, after, multiplier, price)
    cursor.execute(
        """
        UPDATE dbo.Contract_meter_reading_tr
        SET Dial_diff = ?, Ct_multiplier = ?, Units_used = ?, Unit_price = ?, Amount = ?
        WHERE Reading_id = ? AND Contract_fi_doc IS NULL
        """,
        result['dial_diff'], multiplier, result['units'], price, result['amount'], int(reading_id),
    )
    return dict(result, multiplier=multiplier, unit_price=price)


def fetch_reading_history(meter_ids, billing_year_be, billing_month, periods=AVERAGE_PERIODS):
    """
    ข้อมูลรอบก่อนหน้าของมิเตอร์แต่ละตัว (ก่อนรอบบิลที่ระบุ):
      last_after  เลขครั้งนี้ของรอบล่าสุดก่อนหน้า -- ใช้เติมเลขครั้งก่อนให้อัตโนมัติ
      last_label  รอบที่ดึงมา (เดือน, ปี พ.ศ.)
      avg_units   ค่าเฉลี่ยหน่วยจริงของ `periods` รอบก่อนหน้าที่คิดหน่วยแล้ว (None = ยังไม่มีข้อมูล)
    คืน {meter_id: {...}}
    """
    meter_ids = [int(m) for m in meter_ids if m]
    if not meter_ids:
        return {}
    period_key = int(billing_year_be) * 100 + int(billing_month)
    placeholders = ','.join('?' for _ in meter_ids)
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            f"""
            SELECT x.Meter_id, x.Billing_year_be, x.Billing_month, x.Reading_after, x.Units_used, x.rn
            FROM (
                SELECT r.Meter_id, r.Billing_year_be, r.Billing_month, r.Reading_after, r.Units_used,
                       ROW_NUMBER() OVER (PARTITION BY r.Meter_id
                                          ORDER BY r.Billing_year_be DESC, r.Billing_month DESC) AS rn
                FROM dbo.Contract_meter_reading_tr r
                WHERE r.Meter_id IN ({placeholders})
                  AND r.Billing_year_be * 100 + r.Billing_month < ?
            ) x
            WHERE x.rn <= ?
            ORDER BY x.Meter_id, x.rn
            """,
            *meter_ids, period_key, int(periods),
        )
        result = {}
        for meter_id, year_be, month, after, units, rn in cursor.fetchall():
            info = result.setdefault(int(meter_id), {'last_after': None, 'last_period': None,
                                                     'units': [], 'avg_units': None})
            if rn == 1:
                info['last_after'] = after
                info['last_period'] = (int(month), int(year_be))
            if units is not None:
                info['units'].append(Decimal(units))
        for info in result.values():
            if info['units']:
                info['avg_units'] = (sum(info['units']) / len(info['units'])).quantize(_CENT)
        return result
    finally:
        conn.close()


def unusual_reason(units, avg_units):
    """ข้อความเตือนเมื่อหน่วยดูผิดปกติ (None = ปกติ) -- เตือนเท่านั้น ผู้ใช้ยืนยันแล้วบันทึกได้"""
    if units is None:
        return None
    if units == 0:
        return 'หน่วยที่ใช้เป็น 0 -- ร้านปิด หรืออ่านเลขเดิมซ้ำ?'
    if avg_units and avg_units > 0 and units > avg_units * UNUSUAL_FACTOR:
        times = (units / avg_units).quantize(Decimal('0.1'))
        return f'หน่วยที่ใช้ {units:,.2f} สูงกว่าค่าเฉลี่ย {AVERAGE_PERIODS} รอบก่อน ({avg_units:,.2f}) {times} เท่า'
    return None
