# meters/services/ct_master.py
"""
Master อัตรา CT (dbo.Contract_meter_ct_ms, deploy/2026-12-ct-master) -- ตัวเลือกอัตรา CT ในหน้าจัดการมิเตอร์
ทุติยภูมิ 5 A เสมอ เก็บเฉพาะปฐมภูมิ ปิดใช้งาน = ไม่ขึ้นให้เลือกใหม่ มิเตอร์ที่ใช้อยู่ไม่เปลี่ยน
(Contract_meter_ms.Ct_primary เก็บตัวเลขเอง ไม่ผูก FK) จึงไม่มีการแก้ตัวเลขของอัตราที่มีอยู่
"""
from .billing import CT_SECONDARY, MAX_CT_PRIMARY
from .db import get_db_connection


def fetch_ct_ratios(active_only=False):
    """[{'Ct_id', 'Ct_primary', 'UseOrNot', 'meters_using'}] เรียงตามอัตรา"""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT c.Ct_id, c.Ct_primary, c.UseOrNot,
                   (SELECT COUNT(*) FROM dbo.Contract_meter_ms m
                    WHERE m.Ct_flag = 1 AND m.UseOrNot = 1 AND m.Ct_primary = c.Ct_primary) AS meters_using
            FROM dbo.Contract_meter_ct_ms c
            WHERE c.UseOrNot = 1 OR ? = 0
            ORDER BY c.Ct_primary
            """,
            1 if active_only else 0,
        )
        columns = [col[0] for col in cursor.description]
        return [dict(zip(columns, row)) for row in cursor.fetchall()]
    finally:
        conn.close()


def ct_primary_options(current=None):
    """อัตราที่เลือกได้ในหน้าจัดการมิเตอร์ + อัตราปัจจุบันของมิเตอร์ (ถ้าถูกปิดใช้งานไปแล้ว ยังต้องเห็น)"""
    options = [r['Ct_primary'] for r in fetch_ct_ratios(active_only=True)]
    if current and current not in options:
        options = sorted(options + [current])
    return options


def add_ct_ratio(ct_primary, user_id):
    """เพิ่มอัตรา -- มีอยู่แล้ว (แม้ปิดใช้งาน) จะเปิดใช้งานให้แทนการเพิ่มซ้ำ ValueError เมื่อค่าไม่ถูกต้อง"""
    if not isinstance(ct_primary, int) or not CT_SECONDARY < ct_primary <= MAX_CT_PRIMARY:
        raise ValueError(f'อัตรา CT ด้านปฐมภูมิต้องเป็นจำนวนเต็มมากกว่า {CT_SECONDARY} และไม่เกิน {MAX_CT_PRIMARY:,}')
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute('SELECT Ct_id, UseOrNot FROM dbo.Contract_meter_ct_ms WITH (UPDLOCK, HOLDLOCK) WHERE Ct_primary = ?',
                       ct_primary)
        row = cursor.fetchone()
        if row and row[1]:
            raise ValueError(f'มีอัตรา {ct_primary}/{CT_SECONDARY} อยู่แล้ว')
        if row:
            cursor.execute('UPDATE dbo.Contract_meter_ct_ms SET UseOrNot = 1, UserUpdate = ?, DateUpdate = GETDATE() '
                           'WHERE Ct_id = ?', user_id, row[0])
        else:
            cursor.execute('INSERT INTO dbo.Contract_meter_ct_ms (Ct_primary, UseOrNot, UserEntry) VALUES (?, 1, ?)',
                           ct_primary, user_id)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def set_ct_active(ct_id, active, user_id):
    """เปิด/ปิดใช้งานอัตรา คืน Ct_primary ของแถวนั้น (None ถ้าไม่พบ)"""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute('SELECT Ct_primary FROM dbo.Contract_meter_ct_ms WHERE Ct_id = ?', int(ct_id))
        row = cursor.fetchone()
        if not row:
            return None
        cursor.execute('UPDATE dbo.Contract_meter_ct_ms SET UseOrNot = ?, UserUpdate = ?, DateUpdate = GETDATE() '
                       'WHERE Ct_id = ?', 1 if active else 0, user_id, int(ct_id))
        conn.commit()
        return row[0]
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
