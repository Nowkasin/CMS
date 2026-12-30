# meters/services/billing.py
"""
คิดหน่วยและยอดเงินค่าน้ำ/ค่าไฟจากเลขอ่านมิเตอร์ (สเปกผู้ใช้ 2026-12-01)

  ผลต่างหน้าปัด = เลขครั้งนี้ - เลขครั้งก่อน
  หน่วยสูญเสีย  = ผลต่างหน้าปัด x Loss_pct / 100   (ยั่งยืนเคยคิด 2% เลิกคิดตั้งแต่ ต.ค. 2569 -- ผู้ใช้สั่ง 2026-12-29)
  ตัวคูณ        = Ct_multiplier ที่ผู้ใช้กรอก ว่าง = 1 (อัตรา CT เก็บไว้อ้างอิง ไม่ใช้คิด -- ผู้ใช้สั่ง 2026-12-29)
  หน่วยจริง     = (ผลต่างหน้าปัด + หน่วยสูญเสีย) x ตัวคูณ
  ยอดเงิน       = หน่วยจริง x ราคาต่อหน่วย

ค่าสูญเสียผูกกับมิเตอร์ (Owner_unit / Loss_pct) ไม่ได้ดูจากสิทธิ์ของผู้ที่บันทึก -- ยอดบิลต้องไม่เปลี่ยน
ตามว่าใครเป็นคนกดบันทึก (deploy/2026-12-meter-loss)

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

# หน่วยงานเจ้าของมิเตอร์ -- ว่าง = กายภาพ (พฤติกรรมเดิมก่อนมีคอลัมน์นี้)
OWNER_PHYSICAL = 'PHY'
OWNER_SUSTAIN = 'SUS'
OWNER_LABELS = {OWNER_PHYSICAL: 'ส่วนพัฒนากายภาพ', OWNER_SUSTAIN: 'ส่วนพัฒนาความยั่งยืน'}
# Document Type ในไฟล์ตั้งหนี้ (หัวคอลัมน์ไฟล์ดาวน์โหลด: กายภาพ = DR, ยั่งยืน = 61)
OWNER_DOC_TYPE = {OWNER_PHYSICAL: 'DR', OWNER_SUSTAIN: '61'}
# ค่าสูญเสียเริ่มต้นเมื่อเลือกหน่วยงานแล้วไม่ได้กรอก (ยั่งยืนเลิกคิด 2% แล้ว) -- แก้รายมิเตอร์ได้
DEFAULT_LOSS_PCT = {OWNER_PHYSICAL: Decimal('0.00'), OWNER_SUSTAIN: Decimal('0.00')}
MAX_LOSS_PCT = Decimal('20')

CT_SECONDARY = 5   # ตัวหารเริ่มต้นของอัตรา CT
MAX_CT_PRIMARY = 100000
MAX_MULTIPLIER = Decimal('100000')
MAX_UNIT_PRICE = Decimal('100000')

# เกณฑ์เตือนหน่วยผิดปกติ: สูงกว่าค่าเฉลี่ยกี่เท่า และเฉลี่ยจากกี่รอบก่อนหน้า
UNUSUAL_FACTOR = 2
AVERAGE_PERIODS = 3

_CENT = Decimal('0.01')


def owner_unit_of(value):
    """Owner_unit จาก DB -> รหัสที่รู้จัก (ว่าง/ค่าแปลก = กายภาพ)"""
    value = (value or '').strip().upper()
    return value if value in OWNER_LABELS else OWNER_PHYSICAL


def owner_filter_sql(column, owner_units):
    """
    เงื่อนไข SQL กรองมิเตอร์ตามหน่วยงาน (permissions.owner_scope) คืน (ข้อความ ' AND ...', params)
    owner_units None = ไม่กรอง -- ค่าว่าง/ค่าแปลกใน DB นับเป็นกายภาพ ให้ตรงกับ owner_unit_of
    """
    if owner_units is None:
        return '', []
    expr, params = owner_in_sql(column, owner_units)
    return f' AND {expr}', params


def owner_in_sql(column, owner_units):
    """นิพจน์ SQL '<หน่วยงานของมิเตอร์> IN (...)' และ params -- set ว่างได้นิพจน์ที่เป็นเท็จเสมอ"""
    units = sorted(u for u in owner_units if u in OWNER_LABELS)
    if not units:
        return '1 = 0', []
    expr = (f"CASE WHEN UPPER(LTRIM(RTRIM(ISNULL({column}, '')))) = '{OWNER_SUSTAIN}' "
            f"THEN '{OWNER_SUSTAIN}' ELSE '{OWNER_PHYSICAL}' END")
    return f"{expr} IN ({', '.join('?' * len(units))})", units


def doc_type_of(owner_unit):
    return OWNER_DOC_TYPE[owner_unit_of(owner_unit)]


def ct_multiplier(ct_flag, ct_primary, multiplier=None):
    """ตัวคูณที่ใช้คิดเงิน -- ค่าที่กรอกไว้ ไม่มีใช้ ปฐมภูมิ / 5 (มิเตอร์เดิมก่อนมีช่องตัวคูณ) ไม่มีทั้งคู่ = 1"""
    if multiplier is not None:
        return Decimal(multiplier).quantize(_CENT)
    if ct_flag and ct_primary:
        return (Decimal(int(ct_primary)) / CT_SECONDARY).quantize(_CENT)
    return Decimal('1.00')


def ct_ratio(meter):
    """อัตรา CT ที่เก็บไว้อ้างอิง เช่น '800/5' (None = ไม่ได้ระบุ)"""
    if meter.get('Ct_flag') and meter.get('Ct_primary'):
        return f"{meter['Ct_primary']}/{meter.get('Ct_secondary') or CT_SECONDARY}"
    return None


def ct_text(meter):
    """ข้อความ CT สั้น ๆ เช่น '800/5 ×160', '×80' หรือ '' เมื่อตัวคูณเป็น 1 และไม่ได้ระบุอัตรา"""
    multiplier = ct_multiplier(meter.get('Ct_flag'), meter.get('Ct_primary'), meter.get('Ct_multiplier'))
    ratio = ct_ratio(meter)
    if multiplier == 1 and not ratio:
        return ''
    return f"{ratio or ''} ×{multiplier.normalize():f}".strip()


def ct_loss_columns(row):
    """
    คอลัมน์ CT / ตัวคูณ / ค่าสูญเสีย ในไฟล์ดาวน์โหลดค่าไฟ (แสดงให้ตรวจยอด ไม่ได้นำเข้ากลับ)
    ใช้ค่าที่บันทึกไว้กับเลขอ่านรอบนั้นก่อน (Ct_multiplier/Loss_pct ใน Contract_meter_reading_tr = ค่าที่คิดยอดจริง)
    ไม่มีค่อยใช้ค่าปัจจุบันของทะเบียนมิเตอร์ -- อัตราแสดงเฉพาะเมื่อตัวคูณรอบนั้นตรงกับทะเบียน ไม่อย่างนั้นอาจเป็นอัตราคนละชุด
    คืน (อัตรา เช่น '800/5', 'ไม่ระบุอัตรา' หรือ 'ไม่มี CT', ตัวคูณ, ค่าสูญเสีย %)
    """
    current = ct_multiplier(row.get('Ct_flag'), row.get('Ct_primary'), row.get('Ct_multiplier'))
    multiplier = row.get('Rd_ct_multiplier')
    multiplier = Decimal(multiplier).quantize(_CENT) if multiplier is not None else current
    loss = row.get('Rd_loss_pct')
    loss = Decimal(loss).quantize(_CENT) if loss is not None else effective_loss_pct(ELECTRIC_TYPE, row.get('Loss_pct'))
    ratio = ct_ratio(row) if multiplier == current else None
    return ratio or ('ไม่ระบุอัตรา' if multiplier > 1 else 'ไม่มี CT'), multiplier, loss


def effective_unit_price(meter_type_cd, unit_price):
    if unit_price is not None:
        return Decimal(unit_price).quantize(_CENT)
    return DEFAULT_UNIT_PRICE.get(int(meter_type_cd or 0))


def compute_reading(reading_before, reading_after, multiplier, unit_price, loss_pct=None):
    """
    คืน dict dial_diff / loss_units / units / amount -- ค่าเป็น None เมื่อคิดไม่ได้
    (เลขไม่ครบ หรือเลขครั้งนี้น้อยกว่าครั้งก่อน ซึ่งหน้าจอบล็อกไว้แล้ว แต่กันข้อมูลเก่าไว้อีกชั้น)
    ปัดหน่วยสูญเสียเป็น 2 ตำแหน่งก่อนคูณ CT ให้ตรงกับไฟล์ Excel ของยั่งยืน (114 x 2% = 2.28)
    """
    empty = {'dial_diff': None, 'loss_units': None, 'units': None, 'amount': None}
    if reading_before is None or reading_after is None:
        return empty
    dial = int(reading_after) - int(reading_before)
    if dial < 0:
        return dict(empty, dial_diff=dial)
    pct = Decimal(loss_pct or 0)
    loss_units = (Decimal(dial) * pct / 100).quantize(_CENT, rounding=ROUND_HALF_UP)
    units = ((Decimal(dial) + loss_units) * Decimal(multiplier)).quantize(_CENT, rounding=ROUND_HALF_UP)
    amount = None
    if unit_price is not None:
        amount = (units * Decimal(unit_price)).quantize(_CENT, rounding=ROUND_HALF_UP)
    return {'dial_diff': dial, 'loss_units': loss_units, 'units': units, 'amount': amount}


def effective_loss_pct(meter_type_cd, loss_pct):
    """ค่าสูญเสียที่ใช้คิดจริง -- คิดเฉพาะมิเตอร์ไฟ ว่าง = 0"""
    if int(meter_type_cd or 0) != ELECTRIC_TYPE or loss_pct is None:
        return Decimal('0.00')
    return Decimal(loss_pct).quantize(_CENT)


def meter_billing_info(meter):
    """
    ข้อมูลคิดเงินของมิเตอร์ 1 ตัว (dict จาก fetch_* ที่มี Meter_type_cd/Ct_*/Unit_price)
    ใช้แสดงบนหน้าจอและคิดตัวอย่างก่อนบันทึก
    """
    if not meter:
        return None
    owner = owner_unit_of(meter.get('Owner_unit'))
    return {
        'ct_ratio': ct_ratio(meter),
        'owner_unit': owner,
        'owner_label': OWNER_LABELS[owner],
        'loss_pct': effective_loss_pct(meter.get('Meter_type_cd'), meter.get('Loss_pct')),
        'multiplier': ct_multiplier(meter.get('Ct_flag'), meter.get('Ct_primary'), meter.get('Ct_multiplier')),
        'unit_price': effective_unit_price(meter.get('Meter_type_cd'), meter.get('Unit_price')),
        'unit_price_is_default': meter.get('Unit_price') is None,
    }


def _parse_int(raw):
    try:
        return int((raw or '').strip().replace(',', ''))
    except ValueError:
        return None


def parse_ct_settings(meter_type_cd, primary_raw, secondary_raw, multiplier_raw, price_raw, errors, allowed=None):
    """
    ตรวจค่าจากฟอร์มทะเบียนมิเตอร์ คืน ((ค่า CT, ตัวหาร, ตัวคูณ), unit_price) -- error ใส่ใน errors
    ตัวคูณเท่านั้นที่ใช้คิดเงิน ว่าง = 1 (เก็บ NULL) อัตรา CT เป็นข้อมูลอ้างอิง ไม่ตรงกับตัวคูณก็บันทึกได้ (หน้าฟอร์มเตือน)
    แต่ระบุอัตราแล้วลืมตัวคูณ = error ไม่อย่างนั้นยอดจะน้อยกว่าจริงเป็นร้อยเท่าโดยไม่มีใครรู้
    มิเตอร์น้ำไม่มี CT เสมอ ไม่ว่าฟอร์มจะส่งอะไรมา
    allowed = ค่า CT ที่เลือกได้ (master อัตรา CT + ค่าเดิมของมิเตอร์) -- ค่าอื่นต้องเพิ่มที่เมนูอัตรา CT ก่อน
    price ว่าง = ใช้ราคาเริ่มต้นตามประเภท (เก็บ NULL)
    """
    primary = secondary = multiplier = None
    if int(meter_type_cd or 0) == ELECTRIC_TYPE:
        multiplier_raw = (multiplier_raw or '').strip().replace(',', '')
        if multiplier_raw:
            try:
                multiplier = Decimal(multiplier_raw)
            except InvalidOperation:
                multiplier = None
            if multiplier is None or not multiplier.is_finite():
                errors.append('ตัวคูณต้องเป็นตัวเลข เช่น 20 (สำหรับ CT 100/5)')
                multiplier = None
            elif not 1 <= multiplier <= MAX_MULTIPLIER:
                errors.append(f'ตัวคูณต้องอยู่ระหว่าง 1 ถึง {MAX_MULTIPLIER:,}')
                multiplier = None
            elif multiplier.as_tuple().exponent < -2:
                errors.append('ตัวคูณมีทศนิยมได้ไม่เกิน 2 ตำแหน่ง')
                multiplier = None
            else:
                multiplier = multiplier.quantize(_CENT)
        if (primary_raw or '').strip():
            primary = _parse_int(primary_raw)
            secondary = _parse_int(secondary_raw) if (secondary_raw or '').strip() else CT_SECONDARY
            if primary is None or not CT_SECONDARY < primary <= MAX_CT_PRIMARY:
                errors.append(f'ค่า CT ต้องเป็นจำนวนเต็มมากกว่า {CT_SECONDARY} และไม่เกิน {MAX_CT_PRIMARY:,}')
            elif allowed is not None and primary not in allowed:
                errors.append(f'ค่า CT {primary} ไม่อยู่ในรายการ -- เพิ่มอัตรานี้ที่เมนูอัตรา CT ก่อน')
            if secondary is None or secondary < 1 or (primary and secondary >= primary):
                errors.append('ตัวหารของ CT ต้องเป็นจำนวนเต็มตั้งแต่ 1 และน้อยกว่าค่า CT (ตรวจว่ากรอกสลับกันหรือไม่)')
            if not multiplier_raw:
                errors.append('ระบุอัตรา CT แล้วต้องกรอกตัวคูณด้วย เพราะระบบคิดเงินจากตัวคูณ')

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
    return (primary, secondary, multiplier), unit_price


def parse_loss_settings(meter_type_cd, owner_raw, loss_raw, errors):
    """
    ตรวจหน่วยงาน/ค่าสูญเสียจากฟอร์มทะเบียนมิเตอร์ คืน (owner_unit, loss_pct) -- error ใส่ใน errors
    ค่าสูญเสียว่าง = ค่าเริ่มต้นของหน่วยงาน (ปัจจุบัน 0 ทั้งสองหน่วยงาน) -- มิเตอร์น้ำไม่คิดค่าสูญเสียเสมอ
    """
    owner_raw = (owner_raw or '').strip().upper()
    if owner_raw and owner_raw not in OWNER_LABELS:
        errors.append('หน่วยงานเจ้าของมิเตอร์ไม่ถูกต้อง')
    owner = owner_raw if owner_raw in OWNER_LABELS else OWNER_PHYSICAL
    if int(meter_type_cd or 0) != ELECTRIC_TYPE:
        return owner, Decimal('0.00')
    loss_raw = (loss_raw or '').strip().replace('%', '').replace(',', '')
    if not loss_raw:
        return owner, DEFAULT_LOSS_PCT[owner]
    try:
        loss = Decimal(loss_raw)
    except InvalidOperation:
        errors.append('ค่าสูญเสียต้องเป็นตัวเลข เช่น 2 (หมายถึง 2%)')
        return owner, None
    if not loss.is_finite() or loss < 0:
        errors.append('ค่าสูญเสียต้องไม่ติดลบ')
        return owner, None
    if loss.as_tuple().exponent < -2:
        errors.append('ค่าสูญเสียมีทศนิยมได้ไม่เกิน 2 ตำแหน่ง')
        return owner, None
    if loss > MAX_LOSS_PCT:
        errors.append(f'ค่าสูญเสียสูงเกินไป (ไม่เกิน {MAX_LOSS_PCT}%) -- กรอกเป็นเปอร์เซ็นต์ เช่น 2 ไม่ใช่ 0.02')
        return owner, None
    return owner, loss.quantize(_CENT)


def save_meter_billing_settings(cursor, meter_id, ct, unit_price, user_id, loss=None):
    """
    เขียน CT/ราคาของมิเตอร์บน cursor ที่ส่งมา (ไม่ commit) -- ใช้หลัง sp_Contract_Meter_Save
    ct = (ค่า CT, ตัวหาร, ตัวคูณ) จาก parse_ct_settings
    loss = (owner_unit, loss_pct) จาก parse_loss_settings -- None = ไม่แตะค่าเดิม
    """
    cursor.execute(
        """
        UPDATE dbo.Contract_meter_ms
        SET Ct_flag = ?, Ct_primary = ?, Ct_secondary = ?, Ct_multiplier = ?, Unit_price = ?, UserUpdate = ?, DateUpdate = GETDATE()
        WHERE Meter_id = ?
        """,
        1 if ct[0] else 0, *ct, unit_price, user_id, int(meter_id),
    )
    if loss is not None:
        owner, loss_pct = loss
        cursor.execute(
            "UPDATE dbo.Contract_meter_ms SET Owner_unit = ?, Loss_pct = ? WHERE Meter_id = ?",
            owner_unit_of(owner), loss_pct, int(meter_id),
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
               ms.Meter_type_cd, ms.Ct_flag, ms.Ct_primary, ms.Unit_price, ms.Loss_pct, ms.Owner_unit,
               ms.Ct_multiplier
        FROM dbo.Contract_meter_reading_tr rd
        INNER JOIN dbo.Contract_meter_ms ms ON ms.Meter_id = rd.Meter_id
        WHERE rd.Reading_id = ?
        """,
        int(reading_id),
    )
    row = cursor.fetchone()
    if not row:
        return None
    before, after, fi_doc, type_cd, ct_flag, ct_primary, unit_price, loss_raw, owner, multiplier_raw = row
    if fi_doc:
        return None
    multiplier = ct_multiplier(ct_flag, ct_primary, multiplier_raw)
    price = effective_unit_price(type_cd, unit_price)
    loss_pct = effective_loss_pct(type_cd, loss_raw)
    # Document Type ที่ SP F22 ส่ง SAP (deploy/2026-12-reading-doc-type) -- เก็บ ณ ตอนบันทึกเหมือน CT
    doc_type = doc_type_of(owner)
    result = compute_reading(before, after, multiplier, price, loss_pct)
    cursor.execute(
        """
        UPDATE dbo.Contract_meter_reading_tr
        SET Dial_diff = ?, Ct_multiplier = ?, Units_used = ?, Unit_price = ?, Amount = ?,
            Loss_pct = ?, Loss_units = ?, Document_type = ?
        WHERE Reading_id = ? AND Contract_fi_doc IS NULL
        """,
        result['dial_diff'], multiplier, result['units'], price, result['amount'],
        loss_pct, result['loss_units'], doc_type, int(reading_id),
    )
    return dict(result, multiplier=multiplier, unit_price=price, loss_pct=loss_pct, doc_type=doc_type)


def fetch_reading_history(meter_ids, billing_year_be, billing_month, periods=AVERAGE_PERIODS, contract_id=None):
    """
    ข้อมูลรอบก่อนหน้าของมิเตอร์แต่ละตัว (ก่อนรอบบิลที่ระบุ):
      last_after  เลขครั้งนี้ของรอบล่าสุดก่อนหน้า -- ใช้เติมเลขครั้งก่อนให้อัตโนมัติ
      last_label  รอบที่ดึงมา (เดือน, ปี พ.ศ.)
      avg_units   ค่าเฉลี่ยหน่วยจริงของ `periods` รอบก่อนหน้าที่คิดหน่วยแล้ว (None = ยังไม่มีข้อมูล)
    รอบที่มีหลายสัญญา (เปลี่ยนผู้เช่ากลางรอบ) รวมเป็นรอบเดียว: เลขหลัง = ของคนสุดท้าย หน่วย = ผลรวม
    contract_id: นับเลขของสัญญาก่อนหน้าในรอบเดียวกันด้วย -- ผู้เช่าใหม่เริ่มต่อจากเลขหลังของผู้เช่าเก่า
    คืน {meter_id: {...}}
    """
    meter_ids = [int(m) for m in meter_ids if m]
    if not meter_ids:
        return {}
    period_key = int(billing_year_be) * 100 + int(billing_month)
    placeholders = ','.join('?' for _ in meter_ids)
    same_period_sql, same_period_params = '', []
    if contract_id:
        same_period_sql = ('OR (r.Billing_year_be * 100 + r.Billing_month = ? AND r.Contract_id < ? '
                           'AND r.Reading_after IS NOT NULL)')
        same_period_params = [period_key, int(contract_id)]
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            f"""
            SELECT x.Meter_id, x.Billing_year_be, x.Billing_month, x.Reading_after, x.Units_used, x.rn
            FROM (
                SELECT r.Meter_id, r.Billing_year_be, r.Billing_month,
                       MAX(r.Reading_after) AS Reading_after, SUM(r.Units_used) AS Units_used,
                       ROW_NUMBER() OVER (PARTITION BY r.Meter_id
                                          ORDER BY r.Billing_year_be DESC, r.Billing_month DESC) AS rn
                FROM dbo.Contract_meter_reading_tr r
                WHERE r.Meter_id IN ({placeholders})
                  AND (r.Billing_year_be * 100 + r.Billing_month < ? {same_period_sql})
                GROUP BY r.Meter_id, r.Billing_year_be, r.Billing_month
            ) x
            WHERE x.rn <= ?
            ORDER BY x.Meter_id, x.rn
            """,
            *meter_ids, period_key, *same_period_params, int(periods),
        )
        result = {}
        for meter_id, year_be, month, after, units, rn in cursor.fetchall():
            info = result.setdefault(int(meter_id), {'last_after': None, 'last_period': None,
                                                     'units': [], 'avg_units': None})
            if rn == 1:
                info['last_after'] = after
                info['last_period'] = (int(month), int(year_be))
            # รอบเดียวกัน = ผู้เช่าเก่าใช้ไม่เต็มเดือน ไม่เอามาเฉลี่ย
            if units is not None and int(year_be) * 100 + int(month) < period_key:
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
