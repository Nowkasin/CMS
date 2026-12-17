-- CT ไฟฟ้า และราคาต่อหน่วยของมิเตอร์ (ผู้ใช้กำหนดสเปก 2026-12-01)
--   1) Contract_meter_ms: Ct_flag / Ct_primary / Unit_price
--      ตัวคูณ CT = Ct_primary / 5 (ทุติยภูมิ 5 A เสมอ) เช่น 800/5 = x160
--      Unit_price ว่าง = ใช้ราคาเริ่มต้นตามประเภทในโปรแกรม (น้ำ 20, ไฟ 6 บาท/หน่วย)
--   2) Contract_meter_reading_tr: Dial_diff / Ct_multiplier / Units_used / Unit_price
--      เก็บค่าที่ใช้คิดเงิน ณ ตอนบันทึกเลขอ่าน -- แก้ CT/ราคาภายหลัง ยอดรอบเก่าไม่เปลี่ยน
-- มิเตอร์เดิมทุกตัวได้ Ct_flag = 0 (ไม่มี CT, ตัวคูณ 1) ยอดเดิมไม่เปลี่ยน
-- ไม่แก้ SP / view / ข้อมูลเดิม -- CMS คำนวณแล้ว UPDATE แถวเลขอ่านเองในทรานแซกชันเดียวกับ SP
-- ไม่มี GO -- รันเป็น batch เดียวได้ทั้งใน SSMS และจากโปรแกรม (ALTER ใช้ dynamic SQL) รันซ้ำได้
USE [SWU_contract];
SET NOCOUNT ON;
SET XACT_ABORT ON;

BEGIN TRY
    BEGIN TRANSACTION;

    -- ---------- Contract_meter_ms ----------
    IF COL_LENGTH('dbo.Contract_meter_ms', 'Ct_flag') IS NULL
        EXEC sys.sp_executesql N'ALTER TABLE dbo.Contract_meter_ms ADD Ct_flag bit NOT NULL
            CONSTRAINT DF_Contract_meter_ms_Ct_flag DEFAULT (0);';
    IF COL_LENGTH('dbo.Contract_meter_ms', 'Ct_primary') IS NULL
        EXEC sys.sp_executesql N'ALTER TABLE dbo.Contract_meter_ms ADD Ct_primary int NULL;';
    IF COL_LENGTH('dbo.Contract_meter_ms', 'Unit_price') IS NULL
        EXEC sys.sp_executesql N'ALTER TABLE dbo.Contract_meter_ms ADD Unit_price decimal(18, 2) NULL;';

    -- มี CT ต้องมีอัตราปฐมภูมิมากกว่า 5 (ไม่งั้นตัวคูณ <= 1)
    IF OBJECT_ID(N'dbo.CK_Contract_meter_ms_Ct', N'C') IS NULL
        EXEC sys.sp_executesql N'ALTER TABLE dbo.Contract_meter_ms WITH CHECK ADD CONSTRAINT CK_Contract_meter_ms_Ct
            CHECK (Ct_flag = 0 OR Ct_primary > 5);';
    IF OBJECT_ID(N'dbo.CK_Contract_meter_ms_Unit_price', N'C') IS NULL
        EXEC sys.sp_executesql N'ALTER TABLE dbo.Contract_meter_ms WITH CHECK ADD CONSTRAINT CK_Contract_meter_ms_Unit_price
            CHECK (Unit_price IS NULL OR Unit_price >= 0);';

    -- ---------- Contract_meter_reading_tr ----------
    IF COL_LENGTH('dbo.Contract_meter_reading_tr', 'Dial_diff') IS NULL
        EXEC sys.sp_executesql N'ALTER TABLE dbo.Contract_meter_reading_tr ADD Dial_diff int NULL;';
    IF COL_LENGTH('dbo.Contract_meter_reading_tr', 'Ct_multiplier') IS NULL
        EXEC sys.sp_executesql N'ALTER TABLE dbo.Contract_meter_reading_tr ADD Ct_multiplier decimal(10, 2) NULL;';
    IF COL_LENGTH('dbo.Contract_meter_reading_tr', 'Units_used') IS NULL
        EXEC sys.sp_executesql N'ALTER TABLE dbo.Contract_meter_reading_tr ADD Units_used decimal(18, 2) NULL;';
    IF COL_LENGTH('dbo.Contract_meter_reading_tr', 'Unit_price') IS NULL
        EXEC sys.sp_executesql N'ALTER TABLE dbo.Contract_meter_reading_tr ADD Unit_price decimal(18, 2) NULL;';

    -- ---------- คำอธิบายคอลัมน์ (MS_Description) มีแล้วแก้ ไม่มีเพิ่ม ----------
    DECLARE @Desc table (Tbl sysname NOT NULL, Col sysname NOT NULL, Txt nvarchar(500) NOT NULL);
    INSERT INTO @Desc (Tbl, Col, Txt) VALUES
        (N'Contract_meter_ms', N'Ct_flag', N'มีหม้อแปลงกระแส (CT) หรือไม่ 1 = มี CT, 0 = ไม่มี CT (ตัวคูณ 1)'),
        (N'Contract_meter_ms', N'Ct_primary', N'อัตรา CT ด้านปฐมภูมิ (ทุติยภูมิ 5 A เสมอ) เช่น 800 = 800/5 ตัวคูณ = Ct_primary / 5'),
        (N'Contract_meter_ms', N'Unit_price', N'ราคาต่อหน่วย (บาท) ว่าง = ใช้ราคาเริ่มต้นตามประเภทของ CMS (น้ำ 20, ไฟ 6)'),
        (N'Contract_meter_reading_tr', N'Dial_diff', N'ผลต่างหน้าปัด = Reading_after - Reading_before'),
        (N'Contract_meter_reading_tr', N'Ct_multiplier', N'ตัวคูณ CT ที่ใช้คิดรอบนี้ (ไม่มี CT = 1) เก็บ ณ ตอนบันทึก'),
        (N'Contract_meter_reading_tr', N'Units_used', N'หน่วยที่ใช้จริง = Dial_diff x Ct_multiplier'),
        (N'Contract_meter_reading_tr', N'Unit_price', N'ราคาต่อหน่วยที่ใช้คิดรอบนี้ (บาท) เก็บ ณ ตอนบันทึก -- Amount = Units_used x Unit_price');

    DECLARE @Tbl sysname, @Col sysname, @Txt nvarchar(500);
    DECLARE desc_cursor CURSOR LOCAL FAST_FORWARD FOR SELECT Tbl, Col, Txt FROM @Desc;
    OPEN desc_cursor;
    FETCH NEXT FROM desc_cursor INTO @Tbl, @Col, @Txt;
    WHILE @@FETCH_STATUS = 0
    BEGIN
        IF EXISTS (
            SELECT 1 FROM sys.extended_properties ep
            WHERE ep.major_id = OBJECT_ID(N'dbo.' + @Tbl) AND ep.name = N'MS_Description'
              AND ep.minor_id = COLUMNPROPERTY(OBJECT_ID(N'dbo.' + @Tbl), @Col, 'ColumnId')
        )
            EXEC sys.sp_updateextendedproperty @name = N'MS_Description', @value = @Txt,
                @level0type = N'SCHEMA', @level0name = N'dbo',
                @level1type = N'TABLE', @level1name = @Tbl,
                @level2type = N'COLUMN', @level2name = @Col;
        ELSE
            EXEC sys.sp_addextendedproperty @name = N'MS_Description', @value = @Txt,
                @level0type = N'SCHEMA', @level0name = N'dbo',
                @level1type = N'TABLE', @level1name = @Tbl,
                @level2type = N'COLUMN', @level2name = @Col;
        FETCH NEXT FROM desc_cursor INTO @Tbl, @Col, @Txt;
    END;
    CLOSE desc_cursor;
    DEALLOCATE desc_cursor;

    COMMIT TRANSACTION;
END TRY
BEGIN CATCH
    IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
    THROW;
END CATCH;

-- ผลตรวจ
SELECT t.name AS TableName, c.name AS ColumnName, TYPE_NAME(c.user_type_id) AS DataType, c.is_nullable
FROM sys.columns c JOIN sys.tables t ON t.object_id = c.object_id
WHERE t.name IN (N'Contract_meter_ms', N'Contract_meter_reading_tr')
  AND c.name IN (N'Ct_flag', N'Ct_primary', N'Unit_price', N'Dial_diff', N'Ct_multiplier', N'Units_used')
ORDER BY t.name, c.column_id;
