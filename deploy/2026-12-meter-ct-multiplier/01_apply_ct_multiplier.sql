-- ตัวคูณ CT ที่ผู้ใช้กรอกเอง และตัวหารของอัตรา CT (ผู้ใช้สั่ง 2026-12-29)
--   Contract_meter_ms.Ct_multiplier = ตัวคูณที่ใช้คิดเงิน (ว่าง = 1 หรือ Ct_primary / 5 ถ้าเป็นมิเตอร์เดิมที่ยังไม่ได้เติม)
--   Contract_meter_ms.Ct_secondary  = ตัวหารของอัตรา CT เช่น 5 ใน 800/5 -- เก็บไว้อ้างอิงคู่กับ Ct_primary ไม่ใช้คิดเงิน
-- มิเตอร์เดิมที่มี CT ได้ตัวหาร 5 และตัวคูณ = Ct_primary / 5 (ค่าที่ใช้คิดอยู่แล้ว) ยอดจึงไม่เปลี่ยน
-- ไม่แก้ SP / view / แถวเลขอ่าน -- ต้องรัน deploy/2026-12-meter-ct ก่อน -- ไม่มี GO รันซ้ำได้
USE [SWU_contract];
SET NOCOUNT ON;
SET XACT_ABORT ON;

IF COL_LENGTH('dbo.Contract_meter_ms', 'Ct_primary') IS NULL
    THROW 50031, N'ยังไม่ได้รัน deploy/2026-12-meter-ct (ไม่มีคอลัมน์ Ct_primary)', 1;

BEGIN TRY
    BEGIN TRANSACTION;

    IF COL_LENGTH('dbo.Contract_meter_ms', 'Ct_secondary') IS NULL
        EXEC sys.sp_executesql N'ALTER TABLE dbo.Contract_meter_ms ADD Ct_secondary int NULL;';
    IF COL_LENGTH('dbo.Contract_meter_ms', 'Ct_multiplier') IS NULL
        EXEC sys.sp_executesql N'ALTER TABLE dbo.Contract_meter_ms ADD Ct_multiplier decimal(10, 2) NULL;';

    IF OBJECT_ID(N'dbo.CK_Contract_meter_ms_Ct_secondary', N'C') IS NULL
        EXEC sys.sp_executesql N'ALTER TABLE dbo.Contract_meter_ms WITH CHECK ADD CONSTRAINT CK_Contract_meter_ms_Ct_secondary
            CHECK (Ct_secondary IS NULL OR Ct_secondary > 0);';
    IF OBJECT_ID(N'dbo.CK_Contract_meter_ms_Ct_multiplier', N'C') IS NULL
        EXEC sys.sp_executesql N'ALTER TABLE dbo.Contract_meter_ms WITH CHECK ADD CONSTRAINT CK_Contract_meter_ms_Ct_multiplier
            CHECK (Ct_multiplier IS NULL OR Ct_multiplier >= 1);';

    -- มิเตอร์เดิมที่มี CT: เติมค่าที่ใช้คิดอยู่แล้ว
    EXEC sys.sp_executesql N'UPDATE dbo.Contract_meter_ms
        SET Ct_secondary = 5, Ct_multiplier = ROUND(Ct_primary / 5.0, 2)
        WHERE Ct_flag = 1 AND Ct_primary > 5 AND Ct_multiplier IS NULL;';

    -- ---------- คำอธิบายคอลัมน์ (MS_Description) มีแล้วแก้ ไม่มีเพิ่ม ----------
    DECLARE @Desc table (Col sysname NOT NULL, Txt nvarchar(500) NOT NULL);
    INSERT INTO @Desc (Col, Txt) VALUES
        (N'Ct_flag', N'1 = ระบุอัตรา CT ไว้อ้างอิง 0 = ไม่ได้ระบุ (ตัวคูณที่ใช้คิดเงินดูที่ Ct_multiplier)'),
        (N'Ct_primary', N'ค่า CT ด้านปฐมภูมิ เช่น 800 ใน 800/5 เก็บไว้อ้างอิง'),
        (N'Ct_secondary', N'ตัวหารของอัตรา CT เช่น 5 ใน 800/5 เก็บไว้อ้างอิง ไม่ใช้คิดเงิน'),
        (N'Ct_multiplier', N'ตัวคูณหน่วยไฟที่ผู้ใช้กรอก ใช้คิดเงินจริง ว่าง = 1 (มิเตอร์เก่าที่มีอัตราแต่ยังไม่เติม = Ct_primary / 5)');

    DECLARE @Col sysname, @Txt nvarchar(500);
    DECLARE desc_cursor CURSOR LOCAL FAST_FORWARD FOR SELECT Col, Txt FROM @Desc;
    OPEN desc_cursor;
    FETCH NEXT FROM desc_cursor INTO @Col, @Txt;
    WHILE @@FETCH_STATUS = 0
    BEGIN
        IF EXISTS (
            SELECT 1 FROM sys.extended_properties ep
            WHERE ep.major_id = OBJECT_ID(N'dbo.Contract_meter_ms') AND ep.name = N'MS_Description'
              AND ep.minor_id = COLUMNPROPERTY(OBJECT_ID(N'dbo.Contract_meter_ms'), @Col, 'ColumnId')
        )
            EXEC sys.sp_updateextendedproperty @name = N'MS_Description', @value = @Txt,
                @level0type = N'SCHEMA', @level0name = N'dbo',
                @level1type = N'TABLE', @level1name = N'Contract_meter_ms',
                @level2type = N'COLUMN', @level2name = @Col;
        ELSE
            EXEC sys.sp_addextendedproperty @name = N'MS_Description', @value = @Txt,
                @level0type = N'SCHEMA', @level0name = N'dbo',
                @level1type = N'TABLE', @level1name = N'Contract_meter_ms',
                @level2type = N'COLUMN', @level2name = @Col;
        FETCH NEXT FROM desc_cursor INTO @Col, @Txt;
    END;
    CLOSE desc_cursor;
    DEALLOCATE desc_cursor;

    COMMIT TRANSACTION;
END TRY
BEGIN CATCH
    IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
    THROW;
END CATCH;

-- ผลตรวจ: มิเตอร์ที่มีอัตรา CT หรือมีตัวคูณ
EXEC sys.sp_executesql N'SELECT Meter_id, Ct_flag, Ct_primary, Ct_secondary, Ct_multiplier
    FROM dbo.Contract_meter_ms WHERE Ct_flag = 1 OR Ct_multiplier IS NOT NULL ORDER BY Meter_id;';
