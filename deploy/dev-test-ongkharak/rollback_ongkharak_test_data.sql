/*
  DEV เท่านั้น -- ถอนข้อมูลจำลององครักษ์จาก apply_ongkharak_test_data.py
  ลบเฉพาะแถวที่ UserEntry = 'CMS-TEST' (เลขอ่าน การผูกสัญญา และมิเตอร์ที่สคริปต์สร้าง)
  มิเตอร์เดิมของ B1/2568 (W002, 1234567) ไม่ถูกลบ -- ลบแค่เลขอ่านที่สคริปต์ใส่ รันซ้ำได้
*/
SET XACT_ABORT ON;
SET NOCOUNT ON;

IF DB_NAME() <> N'SWU_contract' OR @@SERVERNAME <> N'DBDEV'
    THROW 50010, N'สคริปต์นี้ใช้กับ DEV (DBDEV / SWU_contract) เท่านั้น', 1;

BEGIN TRANSACTION;

DELETE FROM dbo.Contract_meter_reading_tr
WHERE UserEntry = 'CMS-TEST'
   OR Meter_id IN (SELECT Meter_id FROM dbo.Contract_meter_ms WHERE UserEntry = 'CMS-TEST');

DELETE FROM dbo.Contract_meter_tr WHERE UserEntry = 'CMS-TEST';

DELETE FROM dbo.Contract_meter_ms WHERE UserEntry = 'CMS-TEST';

COMMIT TRANSACTION;

SELECT (SELECT COUNT(*) FROM dbo.Contract_meter_ms WHERE UserEntry = 'CMS-TEST')
     + (SELECT COUNT(*) FROM dbo.Contract_meter_tr WHERE UserEntry = 'CMS-TEST')
     + (SELECT COUNT(*) FROM dbo.Contract_meter_reading_tr WHERE UserEntry = 'CMS-TEST') AS RemainingTestRows;
