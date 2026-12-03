-- หน่วยงานเจ้าของมิเตอร์ และค่าสูญเสียไฟฟ้า (ผู้ใช้กำหนด 2026-12-02 จากไฟล์ "การคิดหน่วยที่ใช้ไป.xlsx")
--   1) Contract_meter_ms: Owner_unit / Loss_pct
--      Owner_unit 'PHY' = ส่วนพัฒนากายภาพ (Document Type DR), 'SUS' = ส่วนพัฒนาความยั่งยืน (61)
--      ว่าง = กายภาพ (พฤติกรรมเดิม) -- Loss_pct ว่าง/0 = ไม่คิดค่าสูญเสีย
--   2) Contract_meter_reading_tr: Loss_pct / Loss_units -- เก็บค่า ณ ตอนบันทึกเลขอ่าน
--      หน่วยจริง = (Dial_diff + Loss_units) x Ct_multiplier, Loss_units = Dial_diff x Loss_pct / 100
-- มิเตอร์เดิมทุกตัวได้ค่าว่าง (กายภาพ ไม่คิดค่าสูญเสีย) ยอดเดิมไม่เปลี่ยน
-- ไม่แก้ SP / view / ข้อมูลเดิม -- CMS คำนวณแล้ว UPDATE แถวเลขอ่านเองในทรานแซกชันเดียวกับ SP
-- ต้องรัน deploy/2026-12-meter-ct ก่อน -- ไม่มี GO รันซ้ำได้
USE [SWU_contract];
SET NOCOUNT ON;
SET XACT_ABORT ON;

IF COL_LENGTH('dbo.Contract_meter_reading_tr', 'Units_used') IS NULL
    THROW 50021, N'ยังไม่ได้รัน deploy/2026-12-meter-ct (ไม่มีคอลัมน์ Units_used)', 1;

BEGIN TRY
    BEGIN TRANSACTION;

    -- ---------- Contract_meter_ms ----------
    IF COL_LENGTH('dbo.Contract_meter_ms', 'Owner_unit') IS NULL
        EXEC sys.sp_executesql N'ALTER TABLE dbo.Contract_meter_ms ADD Owner_unit varchar(3) NULL;';
    IF COL_LENGTH('dbo.Contract_meter_ms', 'Loss_pct') IS NULL
        EXEC sys.sp_executesql N'ALTER TABLE dbo.Contract_meter_ms ADD Loss_pct decimal(5, 2) NULL;';

    IF OBJECT_ID(N'dbo.CK_Contract_meter_ms_Owner_unit', N'C') IS NULL
        EXEC sys.sp_executesql N'ALTER TABLE dbo.Contract_meter_ms WITH CHECK ADD CONSTRAINT CK_Contract_meter_ms_Owner_unit
            CHECK (Owner_unit IS NULL OR Owner_unit IN (''PHY'', ''SUS''));';
    IF OBJECT_ID(N'dbo.CK_Contract_meter_ms_Loss_pct', N'C') IS NULL
        EXEC sys.sp_executesql N'ALTER TABLE dbo.Contract_meter_ms WITH CHECK ADD CONSTRAINT CK_Contract_meter_ms_Loss_pct
            CHECK (Loss_pct IS NULL OR (Loss_pct >= 0 AND Loss_pct <= 20));';

    -- ---------- Contract_meter_reading_tr ----------
    IF COL_LENGTH('dbo.Contract_meter_reading_tr', 'Loss_pct') IS NULL
        EXEC sys.sp_executesql N'ALTER TABLE dbo.Contract_meter_reading_tr ADD Loss_pct decimal(5, 2) NULL;';
    IF COL_LENGTH('dbo.Contract_meter_reading_tr', 'Loss_units') IS NULL
        EXEC sys.sp_executesql N'ALTER TABLE dbo.Contract_meter_reading_tr ADD Loss_units decimal(18, 2) NULL;';

    -- ---------- คำอธิบายคอลัมน์ (MS_Description) มีแล้วแก้ ไม่มีเพิ่ม ----------
    DECLARE @Desc table (Tbl sysname NOT NULL, Col sysname NOT NULL, Txt nvarchar(500) NOT NULL);
    INSERT INTO @Desc (Tbl, Col, Txt) VALUES
        (N'Contract_meter_ms', N'Owner_unit', N'หน่วยงานเจ้าของมิเตอร์ PHY = ส่วนพัฒนากายภาพ (Document Type DR), SUS = ส่วนพัฒนาความยั่งยืน (61) ว่าง = กายภาพ'),
        (N'Contract_meter_ms', N'Loss_pct', N'ค่าสูญเสียไฟฟ้า (%) ที่บวกเพิ่มจากผลต่างหน้าปัด เช่น 2.00 ว่างหรือ 0 = ไม่คิด'),
        (N'Contract_meter_reading_tr', N'Loss_pct', N'ค่าสูญเสีย (%) ที่ใช้คิดรอบนี้ เก็บ ณ ตอนบันทึก'),
        (N'Contract_meter_reading_tr', N'Loss_units', N'หน่วยสูญเสีย = Dial_diff x Loss_pct / 100 -- Units_used = (Dial_diff + Loss_units) x Ct_multiplier');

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

    -- Units_used มีความหมายใหม่ (รวมค่าสูญเสีย) -- ปรับคำอธิบายเดิมให้ตรง
    IF EXISTS (
        SELECT 1 FROM sys.extended_properties ep
        WHERE ep.major_id = OBJECT_ID(N'dbo.Contract_meter_reading_tr') AND ep.name = N'MS_Description'
          AND ep.minor_id = COLUMNPROPERTY(OBJECT_ID(N'dbo.Contract_meter_reading_tr'), 'Units_used', 'ColumnId')
    )
        EXEC sys.sp_updateextendedproperty @name = N'MS_Description',
            @value = N'หน่วยที่ใช้จริง = (Dial_diff + Loss_units) x Ct_multiplier',
            @level0type = N'SCHEMA', @level0name = N'dbo',
            @level1type = N'TABLE', @level1name = N'Contract_meter_reading_tr',
            @level2type = N'COLUMN', @level2name = N'Units_used';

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
  AND c.name IN (N'Owner_unit', N'Loss_pct', N'Loss_units')
ORDER BY t.name, c.column_id;
