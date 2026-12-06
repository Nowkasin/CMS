"""ตัวเลือกประเภทธุรกิจและวัตถุประสงค์จากค่าที่ผู้ใช้เคยกรอก อ่านอย่างเดียว

Master BI เดิม (Contract_type_contract_bi_ms / Contract_objective_bi_ms) เลิกใช้แล้ว
ผู้ใช้กรอกข้อความลงช่องเดิมเอง ระบบเพียงเสนอค่าที่ใช้อยู่ เพื่อให้เลือกซ้ำได้และลดคำสะกดต่างกัน
แหล่งค่า: Contract_Location_Input (รอบที่กำลังจัดทำ) + Snapshot ของรอบปิดล่าสุดรอบเดียว
ข้อมูลจริงส่วนใหญ่อยู่ใน Snapshot (นำเข้าและปิดรอบ) แต่ไม่อ่านทุกรอบ เพราะรอบเก่าแก้ไม่ได้
คำผิดหรือค่าทดสอบจะค้างในรายการตลอด เมื่อแก้แล้วปิดรอบใหม่ ค่าเก่าจะหายจากรายการเอง
"""
from .db import get_db_connection
from .space_profile import SPECIAL_DETAIL_VALUES, normalize_detail_text

MAX_LENGTH = 255

SUGGESTION_SQL = '''
    SELECT Business_Types_BI, Objective_Desc_BI FROM dbo.Contract_Location_Input
    UNION
    SELECT s.Business_Types_BI, s.Objective_Desc_BI
    FROM dbo.Contract_Location_Snapshot s
    WHERE s.Snapshot_date = (
        SELECT MAX(p.Period_date) FROM dbo.Contract_Location_Period p WHERE p.Period_status = 'CLOSED'
    )
'''


def _clean(values):
    names = {normalize_detail_text(value) for value in values if value is not None}
    return sorted(
        (name for name in names if name and len(name) <= MAX_LENGTH and name not in SPECIAL_DETAIL_VALUES),
        key=str.casefold,
    )


def fetch_space_detail_suggestions():
    conn = get_db_connection()
    try:
        conn.timeout = 20
        cursor = conn.cursor()
        cursor.execute(SUGGESTION_SQL)
        rows = cursor.fetchall()
        return {
            'business_type': _clean(row[0] for row in rows),
            'purpose': _clean(row[1] for row in rows),
        }
    finally:
        conn.close()
