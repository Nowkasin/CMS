-- Master อัตรา CT (ผู้ใช้สั่ง 2026-12-02) -- ตัวเลือก "อัตรา CT" ในหน้าจัดการมิเตอร์มาจากตารางนี้แทนค่าในโค้ด
--   dbo.Contract_meter_ct_ms: 1 แถวต่ออัตราปฐมภูมิ (ทุติยภูมิ 5 A เสมอ เช่น 800 = 800/5 ตัวคูณ ×160)
--   ปิดใช้งาน = ไม่ขึ้นให้เลือกใหม่ มิเตอร์ที่ใช้อยู่ไม่เปลี่ยน (Contract_meter_ms.Ct_primary เก็บตัวเลขเอง ไม่มี FK)
-- ใส่ค่าเริ่มต้น 500, 600, 800, 1600 + อัตราที่มิเตอร์ใช้อยู่แล้ว ต้องรัน deploy/2026-12-meter-ct ก่อน
-- ไม่มี GO -- รันเป็น batch เดียวได้ รันซ้ำได้
USE [SWU_contract];
SET NOCOUNT ON;
SET XACT_ABORT ON;

IF COL_LENGTH('dbo.Contract_meter_ms', 'Ct_primary') IS NULL
    THROW 50021, N'ไม่พบคอลัมน์ Ct_primary -- ต้องรัน deploy/2026-12-meter-ct ก่อน', 1;

BEGIN TRY
    BEGIN TRANSACTION;

    IF OBJECT_ID(N'dbo.Contract_meter_ct_ms', N'U') IS NULL
        EXEC sys.sp_executesql N'
        CREATE TABLE dbo.Contract_meter_ct_ms (
            Ct_id       int IDENTITY(1,1) NOT NULL CONSTRAINT PK_Contract_meter_ct_ms PRIMARY KEY,
            Ct_primary  int NOT NULL CONSTRAINT UQ_Contract_meter_ct_ms_primary UNIQUE
                        CONSTRAINT CK_Contract_meter_ct_ms_primary CHECK (Ct_primary > 5),
            UseOrNot    bit NOT NULL CONSTRAINT DF_Contract_meter_ct_ms_UseOrNot DEFAULT (1),
            UserEntry   nvarchar(100) NULL,
            DateEntry   datetime NOT NULL CONSTRAINT DF_Contract_meter_ct_ms_DateEntry DEFAULT (GETDATE()),
            UserUpdate  nvarchar(100) NULL,
            DateUpdate  datetime NULL
        );';

    EXEC sys.sp_executesql N'
    INSERT INTO dbo.Contract_meter_ct_ms (Ct_primary, UserEntry)
    SELECT v.p, SUSER_SNAME()
    FROM (SELECT p FROM (VALUES (500), (600), (800), (1600)) d(p)
          UNION
          SELECT DISTINCT Ct_primary FROM dbo.Contract_meter_ms WHERE Ct_flag = 1 AND Ct_primary > 5) v
    WHERE NOT EXISTS (SELECT 1 FROM dbo.Contract_meter_ct_ms c WHERE c.Ct_primary = v.p);';

    DECLARE @Desc table (Col sysname NULL, Txt nvarchar(400) NOT NULL);
    INSERT INTO @Desc (Col, Txt) VALUES
        (NULL, N'Master อัตรา CT ไฟฟ้า ตัวเลือกในหน้าจัดการมิเตอร์ของ CMS (ทุติยภูมิ 5 A เสมอ)'),
        (N'Ct_id', N'รหัสรายการ (Identity)'),
        (N'Ct_primary', N'อัตราด้านปฐมภูมิ เช่น 800 = 800/5 ตัวคูณ = Ct_primary / 5'),
        (N'UseOrNot', N'1 = ให้เลือกได้, 0 = ปิดใช้งาน (มิเตอร์ที่ใช้อยู่ไม่เปลี่ยน)'),
        (N'UserEntry', N'ผู้บันทึก'), (N'DateEntry', N'วันเวลาที่บันทึก'),
        (N'UserUpdate', N'ผู้แก้ไขล่าสุด'), (N'DateUpdate', N'วันเวลาที่แก้ไขล่าสุด');
    DECLARE @Col sysname, @Txt nvarchar(400), @L2 varchar(10);
    DECLARE c CURSOR LOCAL FAST_FORWARD FOR SELECT Col, Txt FROM @Desc;
    OPEN c; FETCH NEXT FROM c INTO @Col, @Txt;
    WHILE @@FETCH_STATUS = 0
    BEGIN
        SET @L2 = CASE WHEN @Col IS NULL THEN NULL ELSE 'COLUMN' END;
        IF EXISTS (SELECT 1 FROM sys.extended_properties ep
                   WHERE ep.major_id = OBJECT_ID(N'dbo.Contract_meter_ct_ms') AND ep.name = N'MS_Description'
                     AND ep.minor_id = ISNULL(COLUMNPROPERTY(OBJECT_ID(N'dbo.Contract_meter_ct_ms'), @Col, 'ColumnId'), 0))
            EXEC sys.sp_updateextendedproperty @name = N'MS_Description', @value = @Txt,
                @level0type = N'SCHEMA', @level0name = N'dbo', @level1type = N'TABLE', @level1name = N'Contract_meter_ct_ms',
                @level2type = @L2, @level2name = @Col;
        ELSE
            EXEC sys.sp_addextendedproperty @name = N'MS_Description', @value = @Txt,
                @level0type = N'SCHEMA', @level0name = N'dbo', @level1type = N'TABLE', @level1name = N'Contract_meter_ct_ms',
                @level2type = @L2, @level2name = @Col;
        FETCH NEXT FROM c INTO @Col, @Txt;
    END;
    CLOSE c; DEALLOCATE c;

    COMMIT TRANSACTION;
END TRY
BEGIN CATCH
    IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
    THROW;
END CATCH;

EXEC sys.sp_executesql N'SELECT Ct_id, Ct_primary, UseOrNot FROM dbo.Contract_meter_ct_ms ORDER BY Ct_primary';
