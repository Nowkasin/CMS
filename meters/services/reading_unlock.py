# meters/services/reading_unlock.py
"""
ปลดล็อกเลขอ่านที่ตั้งหนี้ SAP แล้ว เพื่อแก้เลขและตั้งหนี้ใหม่ (ผู้ใช้สั่ง 2026-12-28) -- เฉพาะผู้ดูแลระบบ

- ปลดทั้งเอกสาร ไม่ใช่ทีละมิเตอร์: F22 รวมหลายมิเตอร์ของสัญญาเป็นเอกสารเดียว บัญชียกเลิกทั้งใบ
  ถ้าปลดตัวเดียว มิเตอร์ที่เหลือจะค้างเลขเอกสารที่ถูกยกเลิกและไม่ถูกตั้งหนี้ใหม่
- ล้าง Contract_fi_doc + Contract_fi_date + Contract_debt_to_SAP (view F22_3 หยิบเฉพาะแถวที่ Contract_fi_date ว่าง)
- มีการรับเงิน/ใบเสร็จแล้ว = ไม่ให้ปลด ต้องให้ฝ่ายบัญชีจัดการ
- log อยู่ในทรานแซกชันเดียวกัน เพราะหลังปลดแล้วเลขเอกสารเดิมเหลืออยู่ใน log ที่เดียว
"""
from .activity_log import ACTION_READING_UNLOCK, add_activity_log
from .db import get_db_connection

MAX_REASON_LEN = 300
MAX_DETAIL_LEN = 1000   # Contract_activity_log.Detail


class ReadingUnlockError(Exception):
    """ปลดล็อกไม่ได้ -- str(exc) เป็นข้อความสำหรับผู้ใช้"""


def _read_document(cursor, reading_id):
    """เอกสาร SAP ของเลขอ่านนี้ พร้อมเลขอ่านทุกแถวของสัญญาเดียวกันที่อยู่ในเอกสาร -- None ถ้ายังไม่ตั้งหนี้"""
    cursor.execute(
        """
        SELECT rd.Reading_id, rd.Contract_id, rd.Contract_code, rd.Contract_fi_doc, rd.Contract_fi_date,
               rd.Billing_year_be, rd.Billing_month, rd.Reading_before, rd.Reading_after, rd.Amount,
               ms.Meter_no, ms.Meter_type_cd, ms.SubArea_id,
               CASE WHEN rd.contract_paid_id IS NOT NULL OR rd.Contract_receipt_date IS NOT NULL
                      OR NULLIF(LTRIM(RTRIM(rd.Contract_receipt_number)), '') IS NOT NULL
                    THEN 1 ELSE 0 END AS is_paid
        FROM dbo.Contract_meter_reading_tr target
        JOIN dbo.Contract_meter_reading_tr rd WITH (UPDLOCK)
          ON rd.Contract_fi_doc = target.Contract_fi_doc AND rd.Contract_id = target.Contract_id
        JOIN dbo.Contract_meter_ms ms ON ms.Meter_id = rd.Meter_id
        WHERE target.Reading_id = ? AND target.Contract_fi_doc <> ''
        ORDER BY rd.Billing_year_be, rd.Billing_month, ms.SubArea_id, ms.Meter_type_cd
        """,
        int(reading_id),
    )
    keys = ('reading_id', 'contract_id', 'contract_code', 'doc', 'fi_date', 'year', 'month',
            'before', 'after', 'amount', 'meter_no', 'type_cd', 'subarea_id', 'is_paid')
    readings = [dict(zip(keys, row)) for row in cursor.fetchall()]
    target = next((r for r in readings if r['reading_id'] == int(reading_id)), None)
    if not target:
        return None
    return {'target': target, 'readings': readings, 'doc': target['doc'], 'fi_date': target['fi_date'],
            'contract_id': target['contract_id'], 'contract_code': target['contract_code'],
            'total': sum(r['amount'] or 0 for r in readings), 'is_paid': any(r['is_paid'] for r in readings)}


def fetch_billed_document(reading_id):
    """
    ข้อมูลหน้ายืนยัน (อ่านอย่างเดียว) + pending_f22 = ผู้ส่งชุด F22 เดิมที่ยังค้างใน Contract_F22_tr
    ค้างอยู่ = sp_6000_Contract_load_F22_SAP ครั้งถัดไปจะใส่เลขเอกสารเดิมกลับมา
    """
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        document = _read_document(cursor, reading_id)
        if document:
            cursor.execute(
                "SELECT DISTINCT Buasri_Id FROM dbo.Contract_F22_tr WHERE Contract_id = ? AND AR_SAP_Installment_no = ?",
                document['contract_id'], document['doc'],
            )
            document['pending_f22'] = [str(row[0] or '-') for row in cursor.fetchall()]
        return document
    finally:
        conn.close()


def unlock_billed_document(reading_id, expected_doc, reason, user_id):
    """
    ล้างการตั้งหนี้ของทุกเลขอ่านในเอกสาร + เขียน log ใน transaction เดียว คืนข้อมูลเอกสารก่อนปลด
    expected_doc -- เลขเอกสารที่ผู้ใช้เห็นบนหน้ายืนยัน ไม่ตรงกับปัจจุบัน = มีการเปลี่ยนระหว่างนั้น ไม่ทำ
    """
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        document = _read_document(cursor, reading_id)
        if not document or document['doc'] != expected_doc:
            raise ReadingUnlockError('รายการนี้เปลี่ยนไปแล้วหลังจากเปิดหน้า ยังไม่ได้ปลดล็อก กรุณาเปิดหน้านี้ใหม่')
        if document['is_paid']:
            raise ReadingUnlockError('เอกสารนี้มีการรับเงินหรือออกใบเสร็จแล้ว ปลดล็อกจากเว็บไม่ได้ กรุณาติดต่อฝ่ายบัญชี')
        cursor.execute(
            """
            UPDATE dbo.Contract_meter_reading_tr
            SET Contract_fi_doc = NULL, Contract_fi_date = NULL, Contract_debt_to_SAP = NULL,
                UserUpdate = ?, DateUpdate = GETDATE()
            WHERE Contract_id = ? AND Contract_fi_doc = ?
            """,
            user_id, document['contract_id'], document['doc'],
        )
        lines = [f"ปลดล็อกเอกสาร SAP {document['doc']} (วันที่ตั้งหนี้ {document['fi_date'] or '-'})", f'เหตุผล: {reason}']
        lines += [f"{r['month']}/{r['year']} มิเตอร์ {r['meter_no'] or '-'} {r['before']} → {r['after']} ยอด {r['amount']}"
                  for r in document['readings']]
        add_activity_log(
            ACTION_READING_UNLOCK, user_id, contract_id=document['contract_id'],
            subarea_id=document['target']['subarea_id'], ref_text=f"เอกสาร SAP {document['doc']}",
            detail='\n'.join(lines)[:MAX_DETAIL_LEN], cursor=cursor,
        )
        conn.commit()
        return document
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
