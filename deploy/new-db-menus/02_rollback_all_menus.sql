-- ปิดเมนู CMS ทั้งชุดที่ 01_create_all_menus.sql สร้าง พร้อมสิทธิ์กลุ่มของเมนูเหล่านี้ (IsActive = 0)
-- ไม่ลบแถว (ไม่กระทบ Identity และเก็บหลักฐานการติดตั้ง) ไม่แตะเมนูอื่นของ K2 รันซ้ำได้
USE [SWU_contract]; -- แก้เป็นชื่อฐานใหม่ถ้าไม่ใช่ SWU_contract
SET NOCOUNT ON;
SET XACT_ABORT ON;

DECLARE @Keys table (MenuKey nvarchar(100) NOT NULL PRIMARY KEY);
INSERT INTO @Keys (MenuKey) VALUES
    (N'water_electric_new'),
    (N'meter_management'), (N'excel_upload'), (N'excel_download'), (N'phase_management'),
    (N'dashboard_group'), (N'dashboard_view'), (N'space_dashboard_view'),
    (N'contract_termination'), (N'activity_log_view'), (N'invoice_print'), (N'dishwash_fee'),
    (N'space_profile_view'), (N'system_settings');

BEGIN TRY
    BEGIN TRANSACTION;

    UPDATE a SET a.IsActive = 0
    FROM dbo.SysMenuGroupAssociate a
    INNER JOIN dbo.Sysmenu s ON s.menuId = a.MenuId
    INNER JOIN @Keys k ON k.MenuKey = s.menu_name_eng
    WHERE a.IsActive = 1;

    UPDATE s SET s.IsActive = 0, s.last_modified_date = GETDATE(), s.last_modified_by = SUSER_SNAME()
    FROM dbo.Sysmenu s
    INNER JOIN @Keys k ON k.MenuKey = s.menu_name_eng
    WHERE s.IsActive = 1;

    COMMIT TRANSACTION;
END TRY
BEGIN CATCH
    IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
    THROW;
END CATCH;

SELECT s.menuId, s.menu_name_eng, s.IsActive
FROM dbo.Sysmenu s INNER JOIN @Keys k ON k.MenuKey = s.menu_name_eng
ORDER BY s.ParentMenu, s.OrderNo;
