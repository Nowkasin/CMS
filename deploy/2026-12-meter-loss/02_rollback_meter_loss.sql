-- ถอนคอลัมน์หน่วยงาน/ค่าสูญเสีย (01_apply_meter_loss.sql)
-- ยกเลิกเองถ้ามีข้อมูลจริงแล้ว: มิเตอร์ที่ตั้งหน่วยงาน/ค่าสูญเสีย หรือแถวเลขอ่านที่คิดค่าสูญเสียแล้ว
-- ตั้ง @Force = 1 เมื่อยืนยันว่าทิ้งได้ -- Units_used/Amount ที่คิดรวมค่าสูญเสียไปแล้วจะไม่ถูกแก้กลับ
-- ต้อง deploy โค้ดรุ่นก่อนหน้า (ไม่มีค่าสูญเสีย) ก่อนรัน
USE [SWU_contract];
SET NOCOUNT ON;
SET XACT_ABORT ON;

DECLARE @Force bit = 0;

IF @Force = 0 AND COL_LENGTH('dbo.Contract_meter_ms', 'Owner_unit') IS NOT NULL
BEGIN
    DECLARE @Used int;
    EXEC sys.sp_executesql N'SELECT @n = COUNT(*) FROM dbo.Contract_meter_ms
                             WHERE Owner_unit IS NOT NULL OR ISNULL(Loss_pct, 0) <> 0', N'@n int OUTPUT', @n = @Used OUTPUT;
    IF @Used > 0
        THROW 50022, N'มีมิเตอร์ที่ตั้งหน่วยงานหรือค่าสูญเสียแล้ว -- ตั้ง @Force = 1 ถ้าต้องการถอนจริง', 1;
END;
IF @Force = 0 AND COL_LENGTH('dbo.Contract_meter_reading_tr', 'Loss_units') IS NOT NULL
BEGIN
    DECLARE @Calc int;
    EXEC sys.sp_executesql N'SELECT @n = COUNT(*) FROM dbo.Contract_meter_reading_tr
                             WHERE ISNULL(Loss_units, 0) <> 0', N'@n int OUTPUT', @n = @Calc OUTPUT;
    IF @Calc > 0
        THROW 50023, N'มีแถวเลขอ่านที่คิดค่าสูญเสียแล้ว -- ตั้ง @Force = 1 ถ้าต้องการถอนจริง', 1;
END;

BEGIN TRY
    BEGIN TRANSACTION;

    IF OBJECT_ID(N'dbo.CK_Contract_meter_ms_Owner_unit', N'C') IS NOT NULL
        ALTER TABLE dbo.Contract_meter_ms DROP CONSTRAINT CK_Contract_meter_ms_Owner_unit;
    IF OBJECT_ID(N'dbo.CK_Contract_meter_ms_Loss_pct', N'C') IS NOT NULL
        ALTER TABLE dbo.Contract_meter_ms DROP CONSTRAINT CK_Contract_meter_ms_Loss_pct;

    IF COL_LENGTH('dbo.Contract_meter_ms', 'Owner_unit') IS NOT NULL
        ALTER TABLE dbo.Contract_meter_ms DROP COLUMN Owner_unit;
    IF COL_LENGTH('dbo.Contract_meter_ms', 'Loss_pct') IS NOT NULL
        ALTER TABLE dbo.Contract_meter_ms DROP COLUMN Loss_pct;
    IF COL_LENGTH('dbo.Contract_meter_reading_tr', 'Loss_pct') IS NOT NULL
        ALTER TABLE dbo.Contract_meter_reading_tr DROP COLUMN Loss_pct;
    IF COL_LENGTH('dbo.Contract_meter_reading_tr', 'Loss_units') IS NOT NULL
        ALTER TABLE dbo.Contract_meter_reading_tr DROP COLUMN Loss_units;

    COMMIT TRANSACTION;
END TRY
BEGIN CATCH
    IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
    THROW;
END CATCH;
