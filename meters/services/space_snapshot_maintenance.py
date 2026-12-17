"""งานแก้รายละเอียด Snapshot แบบระบุรายการ ใช้โดยผู้ดูแลผ่านคำสั่งเท่านั้น ไม่มี URL"""
import json
from pathlib import Path

from .db import get_db_connection
from .space_profile import DETAIL_FIELDS, SpaceProfileError, _lock


def cancellation_plan(cursor, period, requested):
    ids = list(dict.fromkeys(value.strip() for value in requested if value.strip()))
    if not ids:
        raise SpaceProfileError('ไม่มีรหัสพื้นที่ที่ระบุ')
    cursor.execute('SELECT Period_status FROM dbo.Contract_Location_Period WHERE Period_date = ?', period)
    status = cursor.fetchone()
    if status is None:
        raise SpaceProfileError('ไม่พบรอบข้อมูล')
    fields = ', '.join(DETAIL_FIELDS)
    cursor.execute(f'SELECT SubArea_id, {fields} FROM dbo.Contract_Location_Snapshot WITH (UPDLOCK, HOLDLOCK) WHERE Snapshot_date = ?', period)
    requested_keys = {value.casefold() for value in ids}
    selected = {}
    for values in cursor.fetchall():
        key = str(values[0]).strip().casefold()
        if key not in requested_keys:
            continue
        if key in selected:
            raise SpaceProfileError('พบรหัสพื้นที่ซ้ำใน Snapshot หยุดก่อนแก้ไข')
        selected[key] = dict(zip(('SubArea_id', *DETAIL_FIELDS), values))
    missing = [value for value in ids if value.casefold() not in selected]
    return {
        'period': period.isoformat(), 'status': status[0], 'requested_count': len(ids),
        'duplicate_count': len([v for v in requested if v.strip()]) - len(ids),
        'missing': missing, 'rows': sorted(selected.values(), key=lambda row: str(row['SubArea_id']).casefold()),
    }


def cancel_snapshot_details(period, requested, backup_path, expected_rows):
    """สำรองค่าเดิมก่อน UPDATE เฉพาะวัน/พื้นที่ที่ระบุ และตรวจค่าตั้งต้นว่าไม่เปลี่ยน"""
    conn = get_db_connection()
    try:
        conn.timeout = 30
        cursor = conn.cursor()
        _lock(cursor)
        plan = cancellation_plan(cursor, period, requested)
        if plan['missing']:
            raise SpaceProfileError('มีรหัสที่ไม่พบในรอบข้อมูล ต้องตรวจสอบก่อน')
        if plan['rows'] != expected_rows:
            raise SpaceProfileError('ข้อมูลเปลี่ยนหลังตรวจสอบ กรุณาตรวจใหม่')
        path = Path(backup_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open('x', encoding='utf-8') as file:
            json.dump(plan, file, ensure_ascii=False, indent=2, default=str)
        fields = ', '.join(f'{name} = ?' for name in DETAIL_FIELDS)
        for row in plan['rows']:
            cursor.execute(
                f'UPDATE dbo.Contract_Location_Snapshot SET {fields} WHERE Snapshot_date = ? AND SubArea_id = ?; SELECT @@ROWCOUNT;',
                *(['ยกเลิก'] * 5), period, row['SubArea_id'],
            )
            if cursor.fetchone()[0] != 1:
                raise SpaceProfileError('จำนวนแถวที่แก้ไขไม่ถูกต้อง')
        verified = cancellation_plan(cursor, period, requested)
        if any(row[field] != 'ยกเลิก' for row in verified['rows'] for field in DETAIL_FIELDS):
            raise SpaceProfileError('ตรวจผลการแก้ไขไม่ผ่าน')
        conn.commit()
        return len(verified['rows'])
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
