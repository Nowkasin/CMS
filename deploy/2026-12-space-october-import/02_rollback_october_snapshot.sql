/*
  ย้อนการคัดลอกข้อมูล ต.ค. 2569 (01_import_october_snapshot.sql)
  ลบเฉพาะ Snapshot และ Period ของ 2026-10-31 ไม่แตะ Contract_Location_forBI หรือรอบอื่น
  ใช้ได้เมื่อรอบ ต.ค. ยังเป็น CLOSED จากการคัดลอกนี้เท่านั้น
*/
SET NOCOUNT ON;
SET XACT_ABORT ON;

DECLARE @snapshot_date date = '2026-10-31';

-- นับก่อนลบแทน @@ROWCOUNT เพราะ SSMS ที่ต่อ connection ใหม่เอง (Msg 4083) จะไม่มีค่า rowcount
DECLARE @deleted int = (SELECT COUNT(*) FROM dbo.Contract_Location_Snapshot WHERE Snapshot_date = @snapshot_date);

BEGIN TRANSACTION;

DELETE FROM dbo.Contract_Location_Snapshot WHERE Snapshot_date = @snapshot_date;

DELETE FROM dbo.Contract_Location_Period WHERE Period_date = @snapshot_date AND Period_status = 'CLOSED';

COMMIT TRANSACTION;

PRINT N'ลบ Snapshot ต.ค. 2569 แล้ว ' + CAST(@deleted AS nvarchar(10)) + N' แถว';
