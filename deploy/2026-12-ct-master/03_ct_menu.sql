-- เมนู K2 ของหน้า "อัตรา CT" (ct_management) -- ให้ผู้ดูแลกำหนดสิทธิ์แยกได้ในหน้าสิทธิ์เมนูตามกลุ่ม
-- เดิมหน้านี้ใช้สิทธิ์ phase_management: ให้สิทธิ์ใหม่กับทุกกลุ่มที่มี phase_management อยู่ตอนนี้ คนเดิมจึงเข้าได้เหมือนเดิม
-- URL ของเมนูใช้ฐานเดียวกับเมนูจัดการระบบไฟฟ้า (ตัด /phases/ ออก) ไม่ต้องแก้ค่าในไฟล์ รันซ้ำได้ ไม่มี GO
USE [SWU_contract];
SET NOCOUNT ON;
SET XACT_ABORT ON;

DECLARE @RootMenuId int, @PhaseMenuId int, @PhaseUrl nvarchar(500), @MenuId int;
SELECT @RootMenuId = menuId FROM dbo.Sysmenu WHERE menu_name_eng = N'water_electric_new' AND IsActive = 1;
SELECT @PhaseMenuId = menuId, @PhaseUrl = MenuUrl FROM dbo.Sysmenu WHERE menu_name_eng = N'phase_management';
IF @RootMenuId IS NULL OR @PhaseMenuId IS NULL OR @PhaseUrl NOT LIKE N'%/phases/'
    THROW 50031, N'ไม่พบเมนูหลักหรือเมนู phase_management (URL ต้องลงท้าย /phases/)', 1;
DECLARE @Url nvarchar(500) = LEFT(@PhaseUrl, LEN(@PhaseUrl) - LEN(N'/phases/')) + N'/ct-ratios/';

BEGIN TRY
    BEGIN TRANSACTION;

    SELECT @MenuId = menuId FROM dbo.Sysmenu WHERE menu_name_eng = N'ct_management';
    IF @MenuId IS NULL
    BEGIN
        INSERT INTO dbo.Sysmenu (menu_name_eng, MenuNameThai, MenuUrl, MenuImage, ParentMenu,
                                 OrderNo, TargetPage, IsActive, last_modified_date, last_modified_by)
        SELECT N'ct_management', N'อัตรา CT', @Url, MenuImage, @RootMenuId,
               12, N'_self', 1, GETDATE(), SUSER_SNAME()
        FROM dbo.Sysmenu WHERE menuId = @PhaseMenuId;
        SET @MenuId = CONVERT(int, SCOPE_IDENTITY());

        -- ครั้งแรกเท่านั้น: กลุ่มที่จัดการระบบไฟฟ้าได้ ได้สิทธิ์อัตรา CT ด้วย (รันซ้ำไม่ทับที่ผู้ดูแลแก้ทีหลัง)
        INSERT INTO dbo.SysMenuGroupAssociate (GroupId, MenuId, IsActive, CreateBy, CreateDate)
        SELECT a.GroupId, @MenuId, 1, SUSER_SNAME(), GETDATE()
        FROM dbo.SysMenuGroupAssociate a
        WHERE a.MenuId = @PhaseMenuId AND a.IsActive = 1;
    END
    ELSE
        UPDATE dbo.Sysmenu SET MenuUrl = @Url, IsActive = 1, last_modified_date = GETDATE(), last_modified_by = SUSER_SNAME()
        WHERE menuId = @MenuId;

    COMMIT TRANSACTION;
END TRY
BEGIN CATCH
    IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
    THROW;
END CATCH;

SELECT m.menuId, m.menu_name_eng, g.GroupName, a.IsActive
FROM dbo.Sysmenu m
LEFT JOIN dbo.SysMenuGroupAssociate a ON a.MenuId = m.menuId
LEFT JOIN dbo.SysGroup g ON g.GroupId = a.GroupId
WHERE m.menu_name_eng = N'ct_management'
ORDER BY g.GroupName;
