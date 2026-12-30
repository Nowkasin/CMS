-- ถอนคอลัมน์ Document_type (01_apply_reading_doc_type.sql)
-- ต้อง deploy โค้ดรุ่นก่อนหน้า (ไม่เขียน Document_type) และให้ SP F22 เลิกอ่านคอลัมน์นี้ก่อนรัน
-- ข้อมูลในคอลัมน์สร้างใหม่ได้จาก Contract_meter_ms.Owner_unit จึงไม่ต้องมี @Force
USE [SWU_contract];
SET NOCOUNT ON;
SET XACT_ABORT ON;

BEGIN TRY
    BEGIN TRANSACTION;

    IF OBJECT_ID(N'dbo.CK_Contract_meter_reading_tr_Document_type', N'C') IS NOT NULL
        ALTER TABLE dbo.Contract_meter_reading_tr DROP CONSTRAINT CK_Contract_meter_reading_tr_Document_type;
    IF COL_LENGTH('dbo.Contract_meter_reading_tr', 'Document_type') IS NOT NULL
        ALTER TABLE dbo.Contract_meter_reading_tr DROP COLUMN Document_type;

    COMMIT TRANSACTION;
END TRY
BEGIN CATCH
    IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
    THROW;
END CATCH;
