-- เพิ่มเมนู "ข้อมูลพื้นที่และร้านค้า" (space_profile_view) และ "ตั้งค่าระบบ" (system_settings)
-- ใต้เมนูหลัก water_electric_new พร้อมสิทธิ์กลุ่ม -- รันภายใน Transaction เดียว ไม่แก้ Schema
-- ค่าเริ่มต้น @Mode = PREVIEW แสดงสิ่งที่จะทำโดยไม่เขียน เปลี่ยนเป็น APPLY เมื่อตรวจแล้ว
-- รันซ้ำได้: มีเมนูอยู่แล้วจะปรับ URL/Parent/IsActive ให้ตรง ไม่สร้างซ้ำ ไม่ปิดสิทธิ์กลุ่มอื่น
-- ผู้ดูแลฐานข้อมูลเป็นผู้รัน (โค้ด Django ไม่เขียนตารางเมนู/สิทธิ์เอง)
USE [SWU_contract];
SET NOCOUNT ON;
SET XACT_ABORT ON;

DECLARE @Mode nvarchar(10) = N'PREVIEW'; -- เปลี่ยนเป็น APPLY เมื่อตรวจแล้ว
-- URL ฐานของ CMS บนเครื่องนั้น (รวม prefix เช่น /cms) ให้ตรงกับเมนูอื่นใน deploy/2026-11-cms-menu
DECLARE @CmsBaseUrl nvarchar(500) = N'https://CHANGE-ME.example/cms';
DECLARE @RootKey nvarchar(100) = N'water_electric_new';
DECLARE @IconUrl nvarchar(500) = N'/Runtime/Styles/Themes/Platinum/ico-quotation-request.png';

-- เมนูที่จะสร้าง: key ต้องตรงกับ meters/permissions.py
DECLARE @Menus table (
    MenuKey nvarchar(100) NOT NULL PRIMARY KEY,
    NameThai nvarchar(200) NOT NULL,
    UrlPath nvarchar(200) NOT NULL,
    OrderNo int NOT NULL
);
INSERT INTO @Menus (MenuKey, NameThai, UrlPath, OrderNo) VALUES
    (N'space_profile_view', N'ข้อมูลพื้นที่และร้านค้า', N'/spaces/form-preview/', 12),
    (N'system_settings',    N'ตั้งค่าระบบ',             N'/settings/',            13);

-- สิทธิ์กลุ่มต่อเมนู (ตรวจ GroupId จาก SysGroup บนฐานนี้ก่อนรัน)
-- system_settings ใช้ได้เฉพาะกลุ่มที่อยู่ใน CMS_ADMIN_GROUP_IDS ของ .env ด้วย
-- เพิ่มแถวได้ตามต้องการ เช่น ('<GroupId>', N'space_profile_view')
DECLARE @Grants table (
    GroupId uniqueidentifier NOT NULL,
    MenuKey nvarchar(100) NOT NULL,
    PRIMARY KEY (GroupId, MenuKey)
);
INSERT INTO @Grants (GroupId, MenuKey) VALUES
    ('9B148353-6383-40D7-B3B8-F04FC8C5A4C5', N'space_profile_view'), -- ผู้ดูแลระบบ ( Admin )
    ('9B148353-6383-40D7-B3B8-F04FC8C5A4C5', N'system_settings');    -- ผู้ดูแลระบบ ( Admin )

------------------------------------------------------------------------------------------
IF @Mode NOT IN (N'PREVIEW', N'APPLY')
    THROW 50001, N'Mode ต้องเป็น PREVIEW หรือ APPLY', 1;

WHILE RIGHT(@CmsBaseUrl, 1) = N'/'
    SET @CmsBaseUrl = LEFT(@CmsBaseUrl, LEN(@CmsBaseUrl) - 1);

IF (SELECT COUNT(*) FROM dbo.Sysmenu WHERE menu_name_eng = @RootKey AND IsActive = 1) <> 1
    THROW 50002, N'ไม่พบเมนูหลัก water_electric_new ที่เปิดใช้งานเพียงรายการเดียว -- ติดตั้ง deploy/2026-11-cms-menu ก่อน', 1;

DECLARE @RootMenuId int = (SELECT menuId FROM dbo.Sysmenu WHERE menu_name_eng = @RootKey AND IsActive = 1);

IF EXISTS (SELECT 1 FROM @Grants g WHERE g.MenuKey NOT IN (SELECT MenuKey FROM @Menus))
    THROW 50003, N'@Grants อ้าง MenuKey ที่ไม่อยู่ใน @Menus', 1;

IF EXISTS (
    SELECT 1 FROM (SELECT DISTINCT GroupId FROM @Grants) g
    LEFT JOIN dbo.SysGroup s ON s.GroupId = g.GroupId
    WHERE s.GroupId IS NULL OR ISNULL(s.IsActive, 0) <> 1
)
    THROW 50004, N'พบ GroupId ที่ไม่มีอยู่หรือไม่ได้เปิดใช้งานในฐานนี้', 1;

IF EXISTS (
    SELECT 1 FROM dbo.Sysmenu s INNER JOIN @Menus m ON m.MenuKey = s.menu_name_eng
    GROUP BY s.menu_name_eng HAVING COUNT(*) > 1
)
    THROW 50005, N'พบเมนู key ซ้ำมากกว่าหนึ่งแถว ตรวจและแก้ด้วยมือก่อน', 1;

IF @Mode = N'PREVIEW'
BEGIN
    SELECT @RootMenuId AS ParentMenu, m.MenuKey, m.NameThai, @CmsBaseUrl + m.UrlPath AS MenuUrl, m.OrderNo,
           s.menuId AS ExistingMenuId,
           CASE WHEN s.menuId IS NULL THEN N'จะสร้างใหม่' ELSE N'มีแล้ว จะปรับให้ตรง' END AS Action
    FROM @Menus m
    LEFT JOIN dbo.Sysmenu s ON s.menu_name_eng = m.MenuKey;

    SELECT g.MenuKey, g.GroupId, sg.GroupName FROM @Grants g
    LEFT JOIN dbo.SysGroup sg ON sg.GroupId = g.GroupId
    ORDER BY g.MenuKey, sg.GroupName;

    IF @CmsBaseUrl LIKE N'%CHANGE-ME%'
        PRINT N'ยังไม่ได้กำหนด @CmsBaseUrl -- ต้องแก้ก่อน APPLY';
    RETURN;
END;

IF @CmsBaseUrl LIKE N'%CHANGE-ME%'
    THROW 50006, N'กรุณากำหนด @CmsBaseUrl เป็น URL จริงก่อน APPLY', 1;

BEGIN TRY
    BEGIN TRANSACTION;

    UPDATE s
    SET MenuNameThai = m.NameThai, MenuUrl = @CmsBaseUrl + m.UrlPath, MenuImage = @IconUrl,
        ParentMenu = @RootMenuId, OrderNo = m.OrderNo, TargetPage = N'_self', IsActive = 1,
        last_modified_date = GETDATE(), last_modified_by = SUSER_SNAME()
    FROM dbo.Sysmenu s WITH (UPDLOCK, HOLDLOCK)
    INNER JOIN @Menus m ON m.MenuKey = s.menu_name_eng;

    INSERT INTO dbo.Sysmenu (
        menu_name_eng, MenuNameThai, MenuUrl, MenuImage, ParentMenu,
        OrderNo, TargetPage, IsActive, last_modified_date, last_modified_by
    )
    SELECT m.MenuKey, m.NameThai, @CmsBaseUrl + m.UrlPath, @IconUrl, @RootMenuId,
           m.OrderNo, N'_self', 1, GETDATE(), SUSER_SNAME()
    FROM @Menus m
    WHERE NOT EXISTS (SELECT 1 FROM dbo.Sysmenu s WHERE s.menu_name_eng = m.MenuKey);

    -- กลุ่มที่ใช้เมนูย่อยต้องมีสิทธิ์เมนูหลักด้วย (CMS ตรวจผ่าน water_electric_new)
    DECLARE @GrantIds table (GroupId uniqueidentifier NOT NULL, MenuId int NOT NULL, PRIMARY KEY (GroupId, MenuId));
    INSERT INTO @GrantIds (GroupId, MenuId)
    SELECT g.GroupId, s.menuId
    FROM @Grants g INNER JOIN dbo.Sysmenu s ON s.menu_name_eng = g.MenuKey
    UNION
    SELECT DISTINCT g.GroupId, @RootMenuId FROM @Grants g;

    UPDATE existing SET existing.IsActive = 1
    FROM dbo.SysMenuGroupAssociate existing
    INNER JOIN @GrantIds g ON g.GroupId = existing.GroupId AND g.MenuId = existing.MenuId;

    INSERT INTO dbo.SysMenuGroupAssociate (GroupId, MenuId, IsActive, CreateBy, CreateDate)
    SELECT g.GroupId, g.MenuId, 1, SUSER_SNAME(), GETDATE()
    FROM @GrantIds g
    WHERE NOT EXISTS (
        SELECT 1 FROM dbo.SysMenuGroupAssociate existing
        WHERE existing.GroupId = g.GroupId AND existing.MenuId = g.MenuId
    );

    COMMIT TRANSACTION;
END TRY
BEGIN CATCH
    IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
    THROW;
END CATCH;

SELECT s.menuId, s.menu_name_eng, s.MenuNameThai, s.MenuUrl, s.ParentMenu, s.OrderNo, s.IsActive,
       sg.GroupName, a.IsActive AS GroupAccessActive
FROM dbo.Sysmenu s
INNER JOIN @Menus m ON m.MenuKey = s.menu_name_eng
LEFT JOIN dbo.SysMenuGroupAssociate a ON a.MenuId = s.menuId
LEFT JOIN dbo.SysGroup sg ON sg.GroupId = a.GroupId
ORDER BY s.OrderNo, sg.GroupName;
