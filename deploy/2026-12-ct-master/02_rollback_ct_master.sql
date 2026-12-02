-- ถอน master อัตรา CT (01_apply_ct_master.sql) -- ลบตาราง Contract_meter_ct_ms
-- มิเตอร์ไม่กระทบ (Ct_primary เก็บตัวเลขเอง) ต้องถอยโค้ดเป็นรุ่นก่อน master CT ก่อนรัน ไม่งั้นหน้าจัดการมิเตอร์อ่านตารางไม่ได้
USE [SWU_contract];
SET NOCOUNT ON;
IF OBJECT_ID(N'dbo.Contract_meter_ct_ms', N'U') IS NOT NULL
    DROP TABLE dbo.Contract_meter_ct_ms;
