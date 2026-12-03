-- ถอนคอลัมน์ CT / ราคาต่อหน่วย (01_apply_meter_ct.sql)
-- ยกเลิกเองถ้ามีข้อมูลจริงแล้ว: มิเตอร์ที่ตั้ง CT/ราคา หรือแถวเลขอ่านที่คำนวณหน่วยแล้ว
-- ตั้ง @Force = 1 เมื่อยืนยันว่าทิ้งข้อมูลเหล่านั้นได้ (Amount ในแถวเลขอ่านไม่ถูกแตะ)
-- ต้อง deploy โค้ดรุ่นก่อนหน้า (ไม่มี CT) ก่อนรัน ไม่งั้นหน้ามิเตอร์จะอ่านคอลัมน์ที่หายไปไม่ได้
USE [SWU_contract];
SET NOCOUNT ON;
SET XACT_ABORT ON;

DECLARE @Force bit = 0;

IF @Force = 0 AND COL_LENGTH('dbo.Contract_meter_ms', 'Ct_flag') IS NOT NULL
BEGIN
    DECLARE @Used int;
    EXEC sys.sp_executesql N'SELECT @n = COUNT(*) FROM dbo.Contract_meter_ms
                             WHERE Ct_flag = 1 OR Unit_price IS NOT NULL', N'@n int OUTPUT', @n = @Used OUTPUT;
    IF @Used > 0
        THROW 50011, N'มีมิเตอร์ที่ตั้ง CT หรือราคาต่อหน่วยแล้ว -- ตั้ง @Force = 1 ถ้าต้องการถอนจริง', 1;
END;
IF @Force = 0 AND COL_LENGTH('dbo.Contract_meter_reading_tr', 'Units_used') IS NOT NULL
BEGIN
    DECLARE @Calc int;
    EXEC sys.sp_executesql N'SELECT @n = COUNT(*) FROM dbo.Contract_meter_reading_tr
                             WHERE Units_used IS NOT NULL', N'@n int OUTPUT', @n = @Calc OUTPUT;
    IF @Calc > 0
        THROW 50012, N'มีแถวเลขอ่านที่คำนวณหน่วยแล้ว -- ตั้ง @Force = 1 ถ้าต้องการถอนจริง', 1;
END;

BEGIN TRY
    BEGIN TRANSACTION;

    IF OBJECT_ID(N'dbo.CK_Contract_meter_ms_Ct', N'C') IS NOT NULL
        ALTER TABLE dbo.Contract_meter_ms DROP CONSTRAINT CK_Contract_meter_ms_Ct;
    IF OBJECT_ID(N'dbo.CK_Contract_meter_ms_Unit_price', N'C') IS NOT NULL
        ALTER TABLE dbo.Contract_meter_ms DROP CONSTRAINT CK_Contract_meter_ms_Unit_price;
    IF OBJECT_ID(N'dbo.DF_Contract_meter_ms_Ct_flag', N'D') IS NOT NULL
        ALTER TABLE dbo.Contract_meter_ms DROP CONSTRAINT DF_Contract_meter_ms_Ct_flag;

    IF COL_LENGTH('dbo.Contract_meter_ms', 'Ct_flag') IS NOT NULL
        ALTER TABLE dbo.Contract_meter_ms DROP COLUMN Ct_flag;
    IF COL_LENGTH('dbo.Contract_meter_ms', 'Ct_primary') IS NOT NULL
        ALTER TABLE dbo.Contract_meter_ms DROP COLUMN Ct_primary;
    IF COL_LENGTH('dbo.Contract_meter_ms', 'Unit_price') IS NOT NULL
        ALTER TABLE dbo.Contract_meter_ms DROP COLUMN Unit_price;

    IF COL_LENGTH('dbo.Contract_meter_reading_tr', 'Dial_diff') IS NOT NULL
        ALTER TABLE dbo.Contract_meter_reading_tr DROP COLUMN Dial_diff;
    IF COL_LENGTH('dbo.Contract_meter_reading_tr', 'Ct_multiplier') IS NOT NULL
        ALTER TABLE dbo.Contract_meter_reading_tr DROP COLUMN Ct_multiplier;
    IF COL_LENGTH('dbo.Contract_meter_reading_tr', 'Units_used') IS NOT NULL
        ALTER TABLE dbo.Contract_meter_reading_tr DROP COLUMN Units_used;
    IF COL_LENGTH('dbo.Contract_meter_reading_tr', 'Unit_price') IS NOT NULL
        ALTER TABLE dbo.Contract_meter_reading_tr DROP COLUMN Unit_price;

    COMMIT TRANSACTION;
END TRY
BEGIN CATCH
    IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
    THROW;
END CATCH;
