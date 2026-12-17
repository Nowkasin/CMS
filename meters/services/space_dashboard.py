"""สรุปพื้นที่จากรอบข้อมูลเดิม โดยไม่เขียนฐานข้อมูล"""
from collections import defaultdict
from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from .db import get_db_connection
from .space_profile import SpaceProfileError, visible_space_rows

OCCUPANCY_TARGET = 95


def occupancy_performance(summary):
    total, occupied = summary['total'], summary['occupied']
    if not total:
        return {'status': 'empty', 'label': 'ยังไม่มีข้อมูล', 'gap': None, 'target': OCCUPANCY_TARGET}
    # เปรียบเทียบจำนวนเต็มก่อนปัดเปอร์เซ็นต์ เพื่อไม่ให้ 94.999% กลายเป็นถึงเป้า
    numerator = occupied * 100
    if numerator < total * 80:
        status, label = 'urgent', 'เร่งหาผู้เช่า'
    elif numerator < total * OCCUPANCY_TARGET:
        status, label = 'watch', 'ติดตามใกล้ชิด'
    elif numerator == total * OCCUPANCY_TARGET:
        status, label = 'target', 'ตามเป้าหมาย'
    else:
        status, label = 'above', 'สูงกว่าเป้าหมาย'
    gap = (Decimal(numerator) / Decimal(total) - OCCUPANCY_TARGET).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
    if gap == 0:
        gap = abs(gap)
    return {'status': status, 'label': label, 'gap': gap, 'target': OCCUPANCY_TARGET}


def summarize_spaces(rows):
    unique = {}
    for row in visible_space_rows(rows):
        key = str(row.get('SubArea_id') or '').strip()
        if not key or key in unique:
            raise SpaceProfileError('พบรหัสพื้นที่ว่างหรือซ้ำ ไม่สามารถสรุปยอดพื้นที่ได้')
        unique[key] = row
    counts = {'total': len(unique), 'occupied': 0, 'vacant': 0, 'other': 0}
    for row in unique.values():
        status = str(row.get('Status_Area') or '').strip()
        key = {'เช่าอยู่': 'occupied', 'ว่าง': 'vacant'}.get(status, 'other')
        counts[key] += 1
    counts['rate'] = round(counts['occupied'] * 100 / counts['total'], 2) if counts['total'] else None
    return counts


def grouped_spaces(rows, fields, names=None):
    groups = defaultdict(list)
    for row in visible_space_rows(rows):
        key = tuple(str(row.get(field) or '').strip() for field in fields)
        groups[key].append(row)
    result = []
    for key, members in groups.items():
        label = (names or {}).get(key) or ' / '.join(value or 'ไม่ระบุ' for value in key)
        result.append({'label': label, **summarize_spaces(members)})
    return sorted(result, key=lambda item: item['label'])


def fiscal_year_start(day):
    return day.year if day.month >= 10 else day.year - 1


def fiscal_months(day):
    start = fiscal_year_start(day)
    return [(start if month >= 10 else start + 1, month)
            for month in (10, 11, 12, 1, 2, 3, 4, 5, 6, 7, 8, 9)]


def dashboard_reference_data(year):
    """year คือปี ค.ศ. ที่เริ่มรอบงบประมาณ ตุลาคม–กันยายน"""
    conn = get_db_connection()
    try:
        conn.timeout = 30
        cursor = conn.cursor()
        cursor.execute('SELECT Location_id, Location_name FROM dbo.Contract_location_ms')
        locations = {(str(key).strip(),): str(name or key).strip() for key, name in cursor.fetchall()}
        cursor.execute('SELECT Location_id, Area_id, Area_name FROM dbo.Contract_location_area_ms')
        areas = {(str(location).strip(), str(area).strip()): str(name or area).strip()
                 for location, area, name in cursor.fetchall()}
        cursor.execute("""SELECT p.Period_date, s.SubArea_id, s.Status_Area,
                   s.Shop_Sell_BI, s.Business_Types_BI, s.Shop_name_BI, s.Objective_Desc_BI
            FROM dbo.Contract_Location_Period p
            LEFT JOIN dbo.v_Contract_Location_forBI_history s ON s.Snapshot_date = p.Period_date
            WHERE p.Period_status = 'CLOSED' AND p.Period_date >= ? AND p.Period_date < ?""",
            date(year, 10, 1), date(year + 1, 10, 1))
        months = defaultdict(list)
        for day, subarea, status, products, business, shop, purpose in cursor.fetchall():
            months.setdefault((day.year, day.month), [])
            if subarea is None:
                continue
            months[(day.year, day.month)].append({
                'SubArea_id': subarea, 'Status_Area': status, 'Shop_Sell_BI': products,
                'Business_Types_BI': business, 'Shop_name_BI': shop, 'Objective_Desc_BI': purpose,
            })
        return locations, areas, months
    finally:
        conn.close()
