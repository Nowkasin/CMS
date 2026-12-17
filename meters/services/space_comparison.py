"""เปรียบเทียบรายงานของสองรอบปิด อ่านอย่างเดียว ไม่ใช้ Input ปัจจุบัน"""
from .space_profile import SpaceProfileError, is_cancelled_row, load_space_period


COMPARE_FIELDS = (
    ('SubArea_name', 'พื้นที่ย่อย'), ('Location_id', 'รหัสสถานที่ตั้ง'),
    ('Area_id', 'รหัสพื้นที่'), ('SubArea_size_meters', 'ขนาดพื้นที่'),
    ('Memo_Location', 'สถานที่ตั้ง'), ('Status_Area', 'สถานะพื้นที่ย่อย'),
    ('CompanyName', 'ผู้เช่า'), ('Contract_id', 'รหัสสัญญาในระบบ'),
    ('Contract_code', 'รหัสสัญญา'), ('Contract_year', 'ปีสัญญา'),
    ('Type_contract_name', 'ประเภทสัญญา'), ('Status_contract_Desc', 'สถานะสัญญา'),
    ('Start_contract', 'วันเริ่มสัญญา'), ('End_contract', 'วันสิ้นสุดสัญญา'),
    ('Floor_BI', 'ชั้น'), ('Shop_Sell_BI', 'ขายอะไร'),
    ('Business_Types_BI', 'ประเภทธุรกิจ'), ('Shop_name_BI', 'ชื่อร้านค้า'),
    ('Objective_Desc_BI', 'วัตถุประสงค์'),
)


def compare_space_rows(current, previous, current_cancelled=()):
    """เทียบรายงานสองรอบ

    current_cancelled คือแถวที่รายงานรอบล่าสุดไม่แสดง (ยกเลิก และรายวัน/ชั่วคราว) ใช้แยกพื้นที่ที่เพิ่งยกเลิก
    ออกจาก "ไม่พบในรอบล่าสุด" และแสดงค่าเดิม → "ยกเลิก" ส่วนพื้นที่ที่เพิ่งเป็นรายวัน/ชั่วคราวนับเป็นเปลี่ยนแปลง
    """
    def index(rows):
        result = {}
        for row in rows:
            key = str(row.get('SubArea_id') or '').strip()
            if not key or key in result:
                raise SpaceProfileError('พบรหัสพื้นที่ว่างหรือซ้ำ ไม่สามารถเปรียบเทียบรอบข้อมูลได้')
            result[key] = row
        return result

    latest, before = index(current), index(previous)
    cancelled_now = {str(row.get('SubArea_id') or '').strip(): row for row in current_cancelled}
    counts = dict(added=0, changed=0, removed=0, cancelled=0, unchanged=0)
    changes, unchanged_rows = [], []
    for key in sorted(latest.keys() | before.keys()):
        old, new = before.get(key), latest.get(key)
        if new is None and old is not None and key in cancelled_now:
            new = cancelled_now[key]
            kind = 'cancelled' if is_cancelled_row(new) else 'changed'
        else:
            kind = 'added' if old is None else 'removed' if new is None else 'changed'
        fields = []
        for name, label in COMPARE_FIELDS:
            old_raw, new_raw = (old or {}).get(name), (new or {}).get(name)
            old_value = '' if old_raw is None else str(old_raw).strip()
            new_value = '' if new_raw is None else str(new_raw).strip()
            if old_value != new_value:
                fields.append({'label': label, 'old': old_value, 'new': new_value})
        if kind == 'changed' and not fields:
            counts['unchanged'] += 1
            unchanged_rows.append({'code': key, 'name': new.get('SubArea_name'), 'kind': 'unchanged', 'fields': []})
            continue
        counts[kind] += 1
        changes.append({'code': key, 'name': (new or old).get('SubArea_name'),
                        'kind': kind, 'fields': fields})
    return {'counts': counts, 'changes': changes, 'unchanged_rows': unchanged_rows}


def compare_closed_space_periods(latest, previous):
    if previous >= latest:
        raise SpaceProfileError('ลำดับรอบสำหรับเปรียบเทียบไม่ถูกต้อง')
    current = load_space_period(latest, report=True)
    before = load_space_period(previous, report=True)
    if not current['closed'] or not before['closed']:
        raise SpaceProfileError('เปรียบเทียบได้เฉพาะรอบที่ปิดแล้ว กรุณาโหลดหน้าใหม่')
    return compare_space_rows(current['rows'], before['rows'], current.get('cancelled_rows', ()))
