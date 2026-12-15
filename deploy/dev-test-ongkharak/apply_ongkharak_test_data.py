"""
DEV เท่านั้น -- ข้อมูลจำลองค่าน้ำ/ค่าไฟ มศว องครักษ์ (ผู้ใช้สั่ง 2026-12-15)

รัน:   .\\venv\\Scripts\\python.exe deploy\\dev-test-ongkharak\\apply_ongkharak_test_data.py
ถอน:   rollback_ongkharak_test_data.sql (ทุกแถวติด UserEntry = 'CMS-TEST')

เขียนผ่าน SP/service เดิมของ CMS บน cursor เดียว commit ครั้งเดียว (ล้มกลางทาง = ไม่มีอะไรถูกบันทึก):
  sp_Contract_Meter_Save -> save_meter_billing_settings (CT/หน่วยงาน/สูญเสีย)
  -> sp_Contract_Meter_BindToContract -> sp_Contract_Meter_Reading_Save -> apply_reading_billing (คิดหน่วย/ยอด)
แล้วใส่เลขตั้งหนี้ SAP ปลอม (TESTOK...) ให้แถวที่ต้องการให้ขึ้นใบแจ้งหนี้ -- ไม่แตะงวดจริงใน Contract_Installment_tr

กรณีทดสอบ
  1. B1/2568 (214)  มิเตอร์เดิม น้ำ W002 + ไฟ 1234567 (กายภาพ ไม่มี CT) -- ใบ ต.ค. และ พ.ย. 2569
  2. AC5/2567 (174) สร้างไฟ 3 ตัว (ตัวแรก CT 500/5 = x100) + น้ำ 1 ตัว ยั่งยืน สูญเสีย 2% -- ใบหลายมิเตอร์
  3. Q2/2567 (179)  สร้างไฟ 1 ตัว CT 800/5 = x160 ยั่งยืน -- มีแค่เลขอ่าน ต.ค. ยังไม่ตั้งหนี้
                    ไว้ลองกรอก/นำเข้าเลขอ่าน พ.ย. (เลขครั้งก่อนเติมให้เอง)
"""
import os
import sys
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')

import django  # noqa: E402

django.setup()

from meters.services.billing import apply_reading_billing, save_meter_billing_settings  # noqa: E402
from meters.services.db import get_db_connection  # noqa: E402
from meters.services.meter_import import sp_bind_to_contract, sp_meter_reading_save, sp_meter_save  # noqa: E402

USER = 'CMS-TEST'
YEAR = 2569
WATER, ELECTRIC = 9, 8
SUS_LOSS = ('SUS', Decimal('2.00'))

# (Contract_id, Contract_code, SubArea_id, มิเตอร์ใหม่ [(ประเภท, เลข, CT primary, loss)], มิเตอร์เดิม [Meter_id])
CONTRACTS = [
    (214, 'B1/2568', 'AD1', [], [3, 4]),
    (174, 'AC5/2567', 'AC5', [
        (ELECTRIC, 'OK-E5001', 500, SUS_LOSS),
        (ELECTRIC, 'OK-E5002', None, SUS_LOSS),
        (ELECTRIC, 'OK-E5003', None, SUS_LOSS),
        (WATER, 'OK-W5001', None, ('SUS', Decimal('0.00'))),
    ], []),
    (179, 'Q2/2567', 'Q2', [(ELECTRIC, 'OK-E6001', 800, SUS_LOSS)], []),
]

# เลขอ่านตามเลขมิเตอร์: {เดือน: (ก่อน, หลัง)}
READINGS = {
    'W002': {10: (200, 215), 11: (215, 231)},
    '1234567': {10: (1000, 1180), 11: (1180, 1342)},
    'OK-E5001': {10: (1200, 1260), 11: (1260, 1318)},
    'OK-E5002': {10: (5000, 5420), 11: (5420, 5860)},
    'OK-E5003': {10: (300, 355), 11: (355, 402)},
    'OK-W5001': {10: (80, 92), 11: (92, 105)},
    'OK-E6001': {10: (400, 430)},
}

# เลขตั้งหนี้ปลอมต่อ (สัญญา, เดือน) -- Q2 ไม่มี = ยังไม่ตั้งหนี้
FI_DOCS = {
    (214, 10): ('TESTOK0001', '2026-11-01'), (214, 11): ('TESTOK0002', '2026-12-01'),
    (174, 10): ('TESTOK0003', '2026-11-01'), (174, 11): ('TESTOK0004', '2026-12-01'),
}


def main():
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute('SELECT @@SERVERNAME, DB_NAME()')
        server, db = cur.fetchone()
        if (server, db) != ('DBDEV', 'SWU_contract'):
            sys.exit(f'หยุด: สคริปต์นี้ใช้กับ DEV (DBDEV / SWU_contract) เท่านั้น -- ตอนนี้ต่อ {server} / {db}')
        cur.execute(
            "SELECT (SELECT COUNT(*) FROM dbo.Contract_meter_ms WHERE UserEntry = ?)"
            " + (SELECT COUNT(*) FROM dbo.Contract_meter_reading_tr WHERE UserEntry = ?)", USER, USER)
        if cur.fetchone()[0]:
            sys.exit('หยุด: มีข้อมูล CMS-TEST อยู่แล้ว -- รัน rollback_ongkharak_test_data.sql ก่อนถ้าจะลงใหม่')

        logs = []
        summary = []
        for contract_id, code, subarea_id, new_meters, old_meter_ids in CONTRACTS:
            cur.execute('SELECT Location_id, Area_id FROM dbo.Contract_location_subarea_ms WHERE SubArea_id = ?',
                        subarea_id)
            location_id, area_id = cur.fetchone()
            meters = []   # (Meter_id, Meter_no)
            for type_cd, meter_no, ct_primary, loss in new_meters:
                meter_id = int(sp_meter_save(cur, location_id, area_id, subarea_id, type_cd, meter_no,
                                             'ปกติ', USER, logs))
                save_meter_billing_settings(cur, meter_id, bool(ct_primary), ct_primary, None, USER, loss=loss)
                sp_bind_to_contract(cur, contract_id, location_id, area_id, subarea_id, meter_id, USER, logs)
                meters.append((meter_id, meter_no))
            for meter_id in old_meter_ids:
                cur.execute('SELECT Meter_no FROM dbo.Contract_meter_ms WHERE Meter_id = ?', meter_id)
                meters.append((meter_id, cur.fetchone()[0].strip()))

            for meter_id, meter_no in meters:
                for month, (before, after) in READINGS[meter_no].items():
                    reading_id = sp_meter_reading_save(cur, meter_id, YEAR, month, before, after, USER,
                                                       contract_id=contract_id, contract_code=code)
                    result = apply_reading_billing(cur, reading_id)
                    fi = FI_DOCS.get((contract_id, month))
                    if fi:
                        cur.execute(
                            """UPDATE dbo.Contract_meter_reading_tr
                               SET Contract_debt_to_SAP = N'1', Contract_fi_doc = ?, Contract_fi_date = ?
                               WHERE Reading_id = ? AND Contract_fi_doc IS NULL""",
                            fi[0], fi[1], reading_id)
                    summary.append((code, meter_no, month, before, after, result['units'], result['amount'],
                                    fi[0] if fi else '-'))
        conn.commit()
    finally:
        conn.close()

    for row in summary:
        print(' | '.join(str(x) for x in row))
    print(f'บันทึกแล้ว {len(summary)} แถวเลขอ่าน')


if __name__ == '__main__':
    main()
