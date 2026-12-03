-- ปิดเมนู space_profile_view และ system_settings พร้อมสิทธิ์กลุ่มของสองเมนูนี้ (IsActive = 0)
-- ไม่ลบแถว ไม่แตะเมนูหลัก water_electric_new หรือสิทธิ์เมนูอื่น รันซ้ำได้
USE [SWU_contract];
SET NOCOUNT ON;
SET XACT_ABORT ON;

DECLARE @Keys table (MenuKey nvarchar(100) NOT NULL PRIMARY KEY);
INSERT INTO @Keys (MenuKey) VALUES (N'space_profile_view'), (N'system_settings');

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
FROM dbo.Sysmenu s INNER JOIN @Keys k ON k.MenuKey = s.menu_name_eng;
