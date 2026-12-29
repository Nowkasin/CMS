-- ถอนคอลัมน์ Ct_secondary / Ct_multiplier (01_apply_ct_multiplier.sql)
-- ยกเลิกเองถ้ามีตัวคูณที่ไม่เท่ากับ Ct_primary / 5 (ถอนแล้วยอดจะเปลี่ยน) ตั้ง @Force = 1 เมื่อยืนยันว่าทิ้งได้
-- ต้องถอยโค้ดเป็นรุ่นก่อนหน้าก่อนรัน -- แถวเลขอ่านที่คิดเงินไปแล้วไม่เปลี่ยน
USE [SWU_contract];
SET NOCOUNT ON;
SET XACT_ABORT ON;

DECLARE @Force bit = 0;

IF @Force = 0 AND COL_LENGTH('dbo.Contract_meter_ms', 'Ct_multiplier') IS NOT NULL
BEGIN
    DECLARE @Used int;
    EXEC sys.sp_executesql N'SELECT @n = COUNT(*) FROM dbo.Contract_meter_ms
        WHERE ISNULL(Ct_multiplier, 1) <> CASE WHEN Ct_flag = 1 THEN ROUND(Ct_primary / 5.0, 2) ELSE 1 END
          AND Ct_multiplier IS NOT NULL', N'@n int OUTPUT', @n = @Used OUTPUT;
    IF @Used > 0
        THROW 50032, N'มีมิเตอร์ที่กรอกตัวคูณเองแล้ว -- ตั้ง @Force = 1 ถ้าต้องการถอนจริง', 1;
END;

BEGIN TRY
    BEGIN TRANSACTION;

    IF OBJECT_ID(N'dbo.CK_Contract_meter_ms_Ct_secondary', N'C') IS NOT NULL
        ALTER TABLE dbo.Contract_meter_ms DROP CONSTRAINT CK_Contract_meter_ms_Ct_secondary;
    IF OBJECT_ID(N'dbo.CK_Contract_meter_ms_Ct_multiplier', N'C') IS NOT NULL
        ALTER TABLE dbo.Contract_meter_ms DROP CONSTRAINT CK_Contract_meter_ms_Ct_multiplier;
    IF COL_LENGTH('dbo.Contract_meter_ms', 'Ct_secondary') IS NOT NULL
        ALTER TABLE dbo.Contract_meter_ms DROP COLUMN Ct_secondary;
    IF COL_LENGTH('dbo.Contract_meter_ms', 'Ct_multiplier') IS NOT NULL
        ALTER TABLE dbo.Contract_meter_ms DROP COLUMN Ct_multiplier;

    COMMIT TRANSACTION;
END TRY
BEGIN CATCH
    IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
    THROW;
END CATCH;
