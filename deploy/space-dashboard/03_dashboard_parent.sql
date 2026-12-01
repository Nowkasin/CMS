-- เพิ่มเมนูแม่ใหม่ เก็บสิทธิ์ลูก dashboard_view / space_dashboard_view เดิม
-- ไม่ให้สิทธิ์กลุ่มอัตโนมัติ กำหนด dashboard_group ให้กลุ่มที่ต้องการใน K2 ภายหลัง
-- สำคัญ: หน้ากำหนดสิทธิ์ K2 เดิมอาจไม่แสดงลำดับชั้นที่สาม ต้องตรวจว่ารายการลูกยังเลือกสิทธิ์ได้
USE [SWU_contract];
SET NOCOUNT ON;
SET XACT_ABORT ON;
DECLARE @Mode nvarchar(10) = N'PREVIEW'; -- PREVIEW / APPLY / ROLLBACK
DECLARE @AppBaseUrl nvarchar(1500) = N''; -- URL ฐานจริง รวม prefix ถ้ามี ไม่ลงท้าย /
DECLARE @BackupJson nvarchar(max) = N''; -- ROLLBACK: วาง BackupJson ที่ได้จาก APPLY
IF @Mode NOT IN (N'PREVIEW', N'APPLY', N'ROLLBACK')
    THROW 50001, N'Mode ไม่ถูกต้อง', 1;
BEGIN TRY
    BEGIN TRANSACTION;
    DECLARE @Root int, @Meter int, @Space int, @Parent int;
    IF (SELECT COUNT(*) FROM dbo.Sysmenu WITH (UPDLOCK,HOLDLOCK)
        WHERE menu_name_eng = N'water_electric_new' AND IsActive = 1) <> 1
        THROW 50002, N'ไม่พบเมนูหลัก CMS ที่เปิดใช้งานเพียงหนึ่งรายการ', 1;
    SELECT @Root = menuId FROM dbo.Sysmenu WHERE menu_name_eng = N'water_electric_new' AND IsActive = 1;
    IF (SELECT COUNT(*) FROM dbo.Sysmenu WHERE menu_name_eng = N'dashboard_view' AND IsActive = 1) <> 1
        THROW 50003, N'ต้องมีเมนูข้อมูลมิเตอร์ที่เปิดใช้งานเพียงหนึ่งรายการ', 1;
    IF (SELECT COUNT(*) FROM dbo.Sysmenu WHERE menu_name_eng = N'space_dashboard_view' AND IsActive = 1) <> 1
        THROW 50004, N'ต้องมีเมนูภาพรวมพื้นที่เช่าที่เปิดใช้งานเพียงหนึ่งรายการ', 1;
    SELECT @Meter = menuId FROM dbo.Sysmenu WHERE menu_name_eng = N'dashboard_view' AND IsActive = 1;
    SELECT @Space = menuId FROM dbo.Sysmenu WHERE menu_name_eng = N'space_dashboard_view' AND IsActive = 1;
    IF @Mode = N'ROLLBACK'
    BEGIN
        IF ISJSON(@BackupJson) <> 1
            THROW 50005, N'ต้องใส่ BackupJson จาก APPLY', 1;
        SET @Parent = TRY_CONVERT(int,JSON_VALUE(@BackupJson,'$.created_parent_id'));
        IF NOT EXISTS (SELECT 1 FROM dbo.Sysmenu WHERE menuId = @Parent AND menu_name_eng = N'dashboard_group' AND ParentMenu = @Root)
            THROW 50006, N'เมนูแม่ไม่ตรงกับ BackupJson', 1;
        IF (SELECT COUNT(*) FROM dbo.Sysmenu WHERE menuId IN (@Meter,@Space) AND ParentMenu = @Parent) <> 2
            THROW 50007, N'ตำแหน่งเมนูลูกเปลี่ยนไปแล้ว หยุดเพื่อไม่เขียนทับ', 1;
        IF (SELECT COUNT(*) FROM OPENJSON(@BackupJson,'$.menus')
            WITH (menuId int, menu_name_eng nvarchar(255))
            WHERE (menuId = @Meter AND menu_name_eng = N'dashboard_view')
               OR (menuId = @Space AND menu_name_eng = N'space_dashboard_view')) <> 2
            THROW 50008, N'BackupJson ต้องมีเมนูลูกเดิมครบสองรายการ', 1;
        UPDATE m SET ParentMenu = b.ParentMenu, MenuNameThai = b.MenuNameThai,
                     MenuUrl = b.MenuUrl, OrderNo = b.OrderNo
        FROM dbo.Sysmenu m JOIN OPENJSON(@BackupJson,'$.menus')
            WITH (menuId int, ParentMenu int, MenuNameThai nvarchar(2000), MenuUrl nvarchar(2000), OrderNo int) b
            ON b.menuId = m.menuId
        WHERE m.menuId IN (@Meter,@Space);
        UPDATE dbo.Sysmenu SET IsActive = 0 WHERE menuId = @Parent;
        -- ไม่ลบ association ที่อาจมีผู้กำหนดเพิ่มภายหลัง เมนูแม่ที่ปิดแล้วไม่มีผลให้สิทธิ์
    END
    ELSE
    BEGIN
        IF EXISTS (SELECT 1 FROM dbo.Sysmenu WHERE menu_name_eng = N'dashboard_group')
            THROW 50009, N'มี dashboard_group อยู่แล้ว ต้องตรวจรายการเดิมก่อน', 1;
        IF NOT EXISTS (SELECT 1 FROM dbo.Sysmenu WHERE menuId = @Meter AND ParentMenu = @Root)
            OR NOT EXISTS (SELECT 1 FROM dbo.Sysmenu WHERE menuId = @Space AND ParentMenu IN (@Root,@Meter))
            THROW 50010, N'ตำแหน่งเมนูเดิมไม่ตรงกับที่รองรับ', 1;
        SET @BackupJson = (SELECT menuId,menu_name_eng,ParentMenu,MenuNameThai,MenuUrl,OrderNo
                           FROM dbo.Sysmenu WHERE menuId IN (@Meter,@Space) FOR JSON PATH);
        SET @BackupJson = N'{"menus":'+@BackupJson+N'}';
        SELECT @Mode AS Mode, @Root AS CmsRoot, @Meter AS MeterMenu, @Space AS SpaceMenu,
               N'dashboard_group' AS NewParentKey, N'#' AS ParentUrl;
        SELECT menuId,menu_name_eng,ParentMenu,MenuNameThai,MenuUrl,OrderNo
        FROM dbo.Sysmenu WHERE menuId IN (@Meter,@Space);
        IF @Mode = N'APPLY'
        BEGIN
            IF NULLIF(LTRIM(RTRIM(@AppBaseUrl)),N'') IS NULL OR RIGHT(@AppBaseUrl,1) = N'/'
                THROW 50011, N'กรอก AppBaseUrl จริง โดยไม่ลงท้าย /', 1;
            INSERT dbo.Sysmenu (menu_name_eng,MenuNameThai,MenuUrl,MenuImage,ParentMenu,OrderNo,TargetPage,
                                IsActive,last_modified_date,last_modified_by)
            SELECT N'dashboard_group',N'แดชบอร์ด',N'#',MenuImage,@Root,OrderNo,N'_self',1,GETDATE(),SUSER_SNAME()
            FROM dbo.Sysmenu WHERE menuId = @Meter;
            SET @Parent = CONVERT(int,SCOPE_IDENTITY());
            SET @BackupJson = JSON_MODIFY(@BackupJson,'$.created_parent_id',@Parent);
            UPDATE dbo.Sysmenu SET ParentMenu = @Parent, MenuNameThai = N'ข้อมูลมิเตอร์',
                MenuUrl = @AppBaseUrl+N'/dashboard/meters/', OrderNo = 1 WHERE menuId = @Meter;
            UPDATE dbo.Sysmenu SET ParentMenu = @Parent,
                MenuUrl = @AppBaseUrl+N'/dashboard/spaces/', OrderNo = 2 WHERE menuId = @Space;
        END;
        SELECT @BackupJson AS BackupJson_SaveBeforeClosing;
    END;
    COMMIT TRANSACTION;
END TRY
BEGIN CATCH
    IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
    THROW;
END CATCH;
