-- ทดลอง CMS > แดชบอร์ด > ภาพรวมพื้นที่เช่า
-- อ่าน PREVIEW ก่อน; APPLY เปลี่ยน ParentMenu รายการเดียว; ROLLBACK ย้ายกลับ
-- ไม่แก้ Stored Procedure และไม่เพิ่ม/ถอนสิทธิ์กลุ่ม
USE [SWU_contract];
SET NOCOUNT ON;
SET XACT_ABORT ON;
DECLARE @Mode nvarchar(10) = N'PREVIEW';
IF @Mode NOT IN (N'PREVIEW', N'APPLY', N'ROLLBACK')
    THROW 50001, N'Mode ไม่ถูกต้อง', 1;
BEGIN TRY
    BEGIN TRANSACTION;
    IF (SELECT COUNT(*) FROM dbo.Sysmenu WITH (UPDLOCK, HOLDLOCK)
        WHERE menu_name_eng IN (N'water_electric_new', N'dashboard_view', N'space_dashboard_view') AND IsActive = 1) <> 3
        THROW 50002, N'ต้องมีเมนู CMS แดชบอร์ด และภาพรวมพื้นที่เช่าที่เปิดใช้งานอย่างละหนึ่งรายการ', 1;
    DECLARE @Root int = (SELECT menuId FROM dbo.Sysmenu WHERE menu_name_eng = N'water_electric_new' AND IsActive = 1);
    DECLARE @Dashboard int = (SELECT menuId FROM dbo.Sysmenu WHERE menu_name_eng = N'dashboard_view' AND IsActive = 1);
    DECLARE @Space int = (SELECT menuId FROM dbo.Sysmenu WHERE menu_name_eng = N'space_dashboard_view' AND IsActive = 1);
    -- ใช้สถานะที่ตรวจจาก DEV เป็น guard ไม่ใช้สคริปต์นี้กับฐานอื่นโดยไม่ตรวจ
    IF @Root <> 83 OR @Dashboard <> 88 OR @Space <> 96
        THROW 50003, N'รหัสเมนูไม่ตรงกับ DEV ที่ตรวจไว้ ต้องทบทวนก่อน', 1;
    IF NOT EXISTS (SELECT 1 FROM dbo.Sysmenu WHERE menuId = @Dashboard AND ParentMenu = @Root)
        THROW 50004, N'แดชบอร์ดไม่ได้อยู่ใต้ CMS ตามที่คาด', 1;
    DECLARE @ExpectedParent int = CASE WHEN @Mode = N'ROLLBACK' THEN @Dashboard ELSE @Root END;
    DECLARE @NewParent int = CASE WHEN @Mode = N'ROLLBACK' THEN @Root ELSE @Dashboard END;
    SELECT @Mode AS Mode, menuId, menu_name_eng, ParentMenu AS CurrentParent, @NewParent AS ProposedParent
    FROM dbo.Sysmenu WHERE menuId = @Space;
    -- กลุ่มที่มีสิทธิ์หน้าลูกแต่ไม่มีเมนูแดชบอร์ด อาจเข้าถึงผ่านเมนู K2 ไม่ได้
    SELECT DISTINCT child.GroupId AS GroupMissingDashboardMenu
    FROM dbo.SysMenuGroupAssociate child
    WHERE child.MenuId = @Space AND child.IsActive = 1
      AND NOT EXISTS (SELECT 1 FROM dbo.SysMenuGroupAssociate parent
                      WHERE parent.GroupId = child.GroupId AND parent.MenuId = @Dashboard AND parent.IsActive = 1);
    IF @Mode <> N'PREVIEW'
    BEGIN
        IF NOT EXISTS (SELECT 1 FROM dbo.Sysmenu WHERE menuId = @Space AND ParentMenu = @ExpectedParent)
            THROW 50005, N'ตำแหน่งปัจจุบันไม่ตรงที่คาด หยุดเพื่อไม่เขียนทับการเปลี่ยนอื่น', 1;
        UPDATE dbo.Sysmenu SET ParentMenu = @NewParent WHERE menuId = @Space AND ParentMenu = @ExpectedParent;
        IF @@ROWCOUNT <> 1
            THROW 50006, N'จำนวนรายการที่เปลี่ยนไม่ถูกต้อง', 1;
    END;
    COMMIT TRANSACTION;
END TRY
BEGIN CATCH
    IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
    THROW;
END CATCH;
