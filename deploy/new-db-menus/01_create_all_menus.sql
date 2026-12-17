-- สร้างเมนู CMS ทั้งชุดบนฐานใหม่ในครั้งเดียว (รวม 2026-11-cms-menu, invoice, dishwash,
-- space-dashboard 01+03 และ 2026-12-space-menus) -- เขียนเฉพาะ Sysmenu / SysMenuGroupAssociate
-- ไม่แก้ Schema ไม่สร้างตาราง (ตาราง Contract_dishwash_tr ฯลฯ ต้องสร้างแยก)
--
-- ค่าเริ่มต้น @Mode = PREVIEW: แสดงสิ่งที่จะทำ ไม่เขียนข้อมูล เปลี่ยนเป็น APPLY เมื่อตรวจแล้ว
-- รันซ้ำได้: key ที่มีอยู่แล้วจะถูกปรับให้ตรงโครงสร้างนี้ ไม่สร้างซ้ำ
-- menuId ให้ SQL Server กำหนดเอง โค้ด Django อ่านเมนูจาก menu_name_eng จึงไม่ต้องตรงกับ DEV
-- ผู้ดูแลฐานข้อมูลเป็นผู้รัน (โค้ด Django ไม่เขียนตารางเมนู/สิทธิ์เอง)
USE [SWU_contract]; -- แก้เป็นชื่อฐานใหม่ถ้าไม่ใช่ SWU_contract
SET NOCOUNT ON;
SET XACT_ABORT ON;

DECLARE @Mode nvarchar(10) = N'PREVIEW'; -- เปลี่ยนเป็น APPLY เมื่อตรวจแล้ว
-- URL ฐานของ CMS บนเครื่องนั้น รวม prefix (เช่น /cms) ไม่ต้องลงท้าย /
DECLARE @CmsBaseUrl nvarchar(500) = N'https://CHANGE-ME.example/cms';
DECLARE @IconUrl nvarchar(500) = N'/Runtime/Styles/Themes/Platinum/ico-quotation-request.png';

-- โครงสร้างเมนู: ParentKey ว่าง = อยู่ใต้ water_electric_new โดยตรง
-- key ต้องตรงกับ meters/permissions.py
-- dashboard_view และ space_dashboard_view ต้องอยู่ใต้ dashboard_group และกลุ่มต้องได้สิทธิ์แม่ด้วย
-- (PARENT_PERMISSIONS ใน meters/permissions.py) ไม่งั้นเมนูแดชบอร์ดจะถูกซ่อน
DECLARE @Menus table (
    MenuKey nvarchar(100) NOT NULL PRIMARY KEY,
    ParentKey nvarchar(100) NULL,
    NameThai nvarchar(200) NOT NULL,
    UrlPath nvarchar(200) NOT NULL, -- '#' = เมนูแม่ ไม่มีหน้า
    OrderNo int NOT NULL
);
INSERT INTO @Menus (MenuKey, ParentKey, NameThai, UrlPath, OrderNo) VALUES
    (N'meter_management',     NULL,               N'จัดการมิเตอร์',            N'/meters/',             1),
    (N'excel_upload',         NULL,               N'อัปโหลดไฟล์',             N'/upload/',             2),
    (N'excel_download',       NULL,               N'ดาวน์โหลด Excel',          N'/download/',           3),
    (N'phase_management',     NULL,               N'จัดการระบบไฟฟ้า',          N'/phases/',             4),
    (N'dashboard_group',      NULL,               N'แดชบอร์ด',                N'#',                    5),
    (N'contract_termination', NULL,               N'ยกเลิกสัญญา',             N'/termination/',        6),
    (N'activity_log_view',    NULL,               N'ประวัติการใช้งาน',          N'/log/',                7),
    (N'invoice_print',        NULL,               N'ใบแจ้งหนี้',               N'/invoice/',            8),
    (N'dishwash_fee',         NULL,               N'ค่าล้างจาน',               N'/dishwash/',           9),
    (N'space_profile_view',   NULL,               N'ข้อมูลพื้นที่และร้านค้า',     N'/spaces/form-preview/', 12),
    (N'system_settings',      NULL,               N'ตั้งค่าระบบ',              N'/settings/',           13),
    (N'dashboard_view',       N'dashboard_group', N'ข้อมูลมิเตอร์',             N'/dashboard/meters/',   1),
    (N'space_dashboard_view', N'dashboard_group', N'ภาพรวมพื้นที่เช่า',          N'/dashboard/spaces/',   2);

-- สิทธิ์กลุ่ม (ไม่บังคับ -- ว่างไว้แล้วไปให้สิทธิ์ใน K2 ทีหลังได้)
-- ใส่เฉพาะเมนูที่ต้องการ สคริปต์เพิ่มสิทธิ์ water_electric_new และ dashboard_group ให้เอง
-- system_settings ใช้ได้เฉพาะกลุ่มที่อยู่ใน CMS_ADMIN_GROUP_IDS ของ .env ด้วย
DECLARE @Grants table (
    GroupId uniqueidentifier NOT NULL,
    MenuKey nvarchar(100) NOT NULL,
    PRIMARY KEY (GroupId, MenuKey)
);
-- ตัวอย่าง (เอา -- ออกและแก้ GroupId ตามฐานนี้):
-- INSERT INTO @Grants (GroupId, MenuKey) VALUES
--     ('9B148353-6383-40D7-B3B8-F04FC8C5A4C5', N'meter_management'),
--     ('9B148353-6383-40D7-B3B8-F04FC8C5A4C5', N'system_settings');

------------------------------------------------------------------------------------------
DECLARE @RootKey nvarchar(100) = N'water_electric_new';
DECLARE @RootMenuId int;
DECLARE @RootOrderNo int;

IF @Mode NOT IN (N'PREVIEW', N'APPLY')
    THROW 50001, N'Mode ต้องเป็น PREVIEW หรือ APPLY', 1;

IF OBJECT_ID(N'dbo.Sysmenu', N'U') IS NULL
   OR OBJECT_ID(N'dbo.SysMenuGroupAssociate', N'U') IS NULL
   OR OBJECT_ID(N'dbo.SysGroup', N'U') IS NULL
    THROW 50002, N'ไม่พบตาราง Sysmenu / SysMenuGroupAssociate / SysGroup ในฐานนี้', 1;

WHILE RIGHT(@CmsBaseUrl, 1) = N'/'
    SET @CmsBaseUrl = LEFT(@CmsBaseUrl, LEN(@CmsBaseUrl) - 1);

IF EXISTS (
    SELECT s.menu_name_eng FROM dbo.Sysmenu s
    WHERE s.menu_name_eng = @RootKey OR s.menu_name_eng IN (SELECT MenuKey FROM @Menus)
    GROUP BY s.menu_name_eng HAVING COUNT(*) > 1
)
    THROW 50003, N'พบเมนู key ซ้ำมากกว่าหนึ่งแถว ต้องแก้ข้อมูลซ้ำก่อน', 1;

IF EXISTS (SELECT 1 FROM @Grants g WHERE g.MenuKey NOT IN (SELECT MenuKey FROM @Menus))
    THROW 50004, N'@Grants อ้าง MenuKey ที่ไม่อยู่ใน @Menus', 1;

IF EXISTS (
    SELECT 1 FROM (SELECT DISTINCT GroupId FROM @Grants) g
    LEFT JOIN dbo.SysGroup s ON s.GroupId = g.GroupId
    WHERE s.GroupId IS NULL OR ISNULL(s.IsActive, 0) <> 1
)
    THROW 50005, N'พบ GroupId ที่ไม่มีอยู่หรือไม่ได้เปิดใช้งานในฐานนี้', 1;

IF @Mode = N'PREVIEW'
BEGIN
    SELECT DB_NAME() AS DatabaseName, @@SERVERNAME AS ServerName, @CmsBaseUrl AS CmsBaseUrl;

    SELECT N'(root)' AS ParentKey, @RootKey AS MenuKey, N'ค่าน้ำประปา-ค่าไฟฟ้า' AS NameThai,
           @CmsBaseUrl + N'/login/' AS MenuUrl, s.menuId AS ExistingMenuId,
           CASE WHEN s.menuId IS NULL THEN N'จะสร้างใหม่' ELSE N'มีแล้ว จะปรับให้ตรง' END AS Action
    FROM (SELECT 1 AS x) d
    LEFT JOIN dbo.Sysmenu s ON s.menu_name_eng = @RootKey
    UNION ALL
    SELECT ISNULL(m.ParentKey, @RootKey), m.MenuKey, m.NameThai,
           CASE WHEN m.UrlPath = N'#' THEN N'#' ELSE @CmsBaseUrl + m.UrlPath END,
           s.menuId,
           CASE WHEN s.menuId IS NULL THEN N'จะสร้างใหม่' ELSE N'มีแล้ว จะปรับให้ตรง' END
    FROM @Menus m
    LEFT JOIN dbo.Sysmenu s ON s.menu_name_eng = m.MenuKey;

    SELECT g.MenuKey, g.GroupId, sg.GroupName FROM @Grants g
    LEFT JOIN dbo.SysGroup sg ON sg.GroupId = g.GroupId
    ORDER BY sg.GroupName, g.MenuKey;

    IF @CmsBaseUrl LIKE N'%CHANGE-ME%'
        PRINT N'ยังไม่ได้กำหนด @CmsBaseUrl -- ต้องแก้ก่อน APPLY';
    RETURN;
END;

IF @CmsBaseUrl LIKE N'%CHANGE-ME%' OR NULLIF(LTRIM(RTRIM(@CmsBaseUrl)), N'') IS NULL
    THROW 50006, N'กรุณากำหนด @CmsBaseUrl เป็น URL จริงก่อน APPLY', 1;

BEGIN TRY
    BEGIN TRANSACTION;

    -- 1) เมนูหลัก
    SELECT @RootMenuId = menuId FROM dbo.Sysmenu WITH (UPDLOCK, HOLDLOCK) WHERE menu_name_eng = @RootKey;
    SELECT @RootOrderNo = ISNULL(MAX(OrderNo), 0) + 1 FROM dbo.Sysmenu WHERE ISNULL(ParentMenu, 0) = 0;

    IF @RootMenuId IS NULL
    BEGIN
        INSERT INTO dbo.Sysmenu (
            menu_name_eng, MenuNameThai, MenuUrl, MenuImage, ParentMenu,
            OrderNo, TargetPage, IsActive, last_modified_date, last_modified_by
        )
        VALUES (
            @RootKey, N'ค่าน้ำประปา-ค่าไฟฟ้า', @CmsBaseUrl + N'/login/', @IconUrl, 0,
            @RootOrderNo, N'_blank', 1, GETDATE(), SUSER_SNAME()
        );
        SET @RootMenuId = CONVERT(int, SCOPE_IDENTITY());
    END
    ELSE
    BEGIN
        UPDATE dbo.Sysmenu
        SET MenuNameThai = N'ค่าน้ำประปา-ค่าไฟฟ้า', MenuUrl = @CmsBaseUrl + N'/login/', MenuImage = @IconUrl,
            ParentMenu = 0, OrderNo = ISNULL(OrderNo, @RootOrderNo), TargetPage = N'_blank', IsActive = 1,
            last_modified_date = GETDATE(), last_modified_by = SUSER_SNAME()
        WHERE menuId = @RootMenuId;
    END;

    -- 2) เมนูชั้นที่ 2 (ใต้เมนูหลัก) ก่อน เพื่อให้มี menuId ของ dashboard_group สำหรับชั้นที่ 3
    -- 3) เมนูชั้นที่ 3 (ใต้ dashboard_group)
    DECLARE @Level int = 2;
    WHILE @Level <= 3
    BEGIN
        UPDATE s
        SET MenuNameThai = m.NameThai,
            MenuUrl = CASE WHEN m.UrlPath = N'#' THEN N'#' ELSE @CmsBaseUrl + m.UrlPath END,
            MenuImage = @IconUrl,
            ParentMenu = ISNULL(p.menuId, @RootMenuId),
            OrderNo = m.OrderNo, TargetPage = N'_self', IsActive = 1,
            last_modified_date = GETDATE(), last_modified_by = SUSER_SNAME()
        FROM dbo.Sysmenu s WITH (UPDLOCK, HOLDLOCK)
        INNER JOIN @Menus m ON m.MenuKey = s.menu_name_eng
        LEFT JOIN dbo.Sysmenu p ON p.menu_name_eng = m.ParentKey
        WHERE (@Level = 2 AND m.ParentKey IS NULL) OR (@Level = 3 AND m.ParentKey IS NOT NULL);

        INSERT INTO dbo.Sysmenu (
            menu_name_eng, MenuNameThai, MenuUrl, MenuImage, ParentMenu,
            OrderNo, TargetPage, IsActive, last_modified_date, last_modified_by
        )
        SELECT m.MenuKey, m.NameThai,
               CASE WHEN m.UrlPath = N'#' THEN N'#' ELSE @CmsBaseUrl + m.UrlPath END,
               @IconUrl, ISNULL(p.menuId, @RootMenuId),
               m.OrderNo, N'_self', 1, GETDATE(), SUSER_SNAME()
        FROM @Menus m
        LEFT JOIN dbo.Sysmenu p ON p.menu_name_eng = m.ParentKey
        WHERE ((@Level = 2 AND m.ParentKey IS NULL) OR (@Level = 3 AND m.ParentKey IS NOT NULL))
          AND NOT EXISTS (SELECT 1 FROM dbo.Sysmenu s WHERE s.menu_name_eng = m.MenuKey);

        SET @Level += 1;
    END;

    -- ตรวจว่าครบและอยู่ถูกตำแหน่งก่อน COMMIT
    IF (
        SELECT COUNT(*)
        FROM @Menus m
        INNER JOIN dbo.Sysmenu s ON s.menu_name_eng = m.MenuKey AND s.IsActive = 1
        LEFT JOIN dbo.Sysmenu p ON p.menu_name_eng = m.ParentKey
        WHERE s.ParentMenu = ISNULL(p.menuId, @RootMenuId)
    ) <> (SELECT COUNT(*) FROM @Menus)
        THROW 50007, N'สร้างหรือย้ายเมนูไม่ครบ/ไม่อยู่ใต้เมนูแม่ที่ถูกต้อง ยกเลิกทั้งหมด', 1;

    -- 4) สิทธิ์กลุ่ม (ถ้ามี) + เมนูหลัก + dashboard_group สำหรับกลุ่มที่ได้เมนูลูกของแดชบอร์ด
    DECLARE @GrantIds table (GroupId uniqueidentifier NOT NULL, MenuId int NOT NULL, PRIMARY KEY (GroupId, MenuId));
    INSERT INTO @GrantIds (GroupId, MenuId)
    SELECT g.GroupId, s.menuId
    FROM @Grants g INNER JOIN dbo.Sysmenu s ON s.menu_name_eng = g.MenuKey
    UNION
    SELECT DISTINCT g.GroupId, @RootMenuId FROM @Grants g
    UNION
    SELECT DISTINCT g.GroupId, p.menuId
    FROM @Grants g
    INNER JOIN @Menus m ON m.MenuKey = g.MenuKey AND m.ParentKey IS NOT NULL
    INNER JOIN dbo.Sysmenu p ON p.menu_name_eng = m.ParentKey;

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

-- ผลลัพธ์: โครงสร้างเมนูหลังติดตั้ง (menuId บนฐานนี้)
SELECT s.menuId, s.menu_name_eng, s.MenuNameThai, s.MenuUrl, s.ParentMenu,
       p.menu_name_eng AS ParentKey, s.OrderNo, s.TargetPage, s.IsActive
FROM dbo.Sysmenu s
LEFT JOIN dbo.Sysmenu p ON p.menuId = s.ParentMenu
WHERE s.menuId = @RootMenuId OR s.menu_name_eng IN (SELECT MenuKey FROM @Menus)
ORDER BY CASE WHEN s.menuId = @RootMenuId THEN 0 ELSE 1 END, s.ParentMenu, s.OrderNo;

SELECT sg.GroupName, s.menu_name_eng, a.IsActive AS GroupAccessActive
FROM dbo.SysMenuGroupAssociate a
INNER JOIN dbo.Sysmenu s ON s.menuId = a.MenuId
INNER JOIN dbo.SysGroup sg ON sg.GroupId = a.GroupId
WHERE s.menuId = @RootMenuId OR s.menu_name_eng IN (SELECT MenuKey FROM @Menus)
ORDER BY sg.GroupName, s.OrderNo;
