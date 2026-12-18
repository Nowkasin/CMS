-- Document Type ของแถวเลขอ่าน (ผู้ใช้สั่ง 2026-12-18): DR = ส่วนพัฒนากายภาพ, 61 = ส่วนพัฒนาความยั่งยืน
--   Contract_meter_reading_tr.Document_type -- เก็บ ณ ตอนบันทึกเลขอ่าน จาก Contract_meter_ms.Owner_unit
--   (เหมือน Ct_multiplier / Loss_pct) เปลี่ยนหน่วยงานของมิเตอร์ภายหลัง รอบที่บันทึกแล้วไม่เปลี่ยน
--   ให้ SP F22 อ่าน rd.Document_type แทนค่า '61' ที่เขียนตายตัวใน v_contract_price_tr_F22_3
-- เติมค่าแถวเดิมเฉพาะที่ยังไม่ตั้งหนี้ SAP (Contract_fi_doc IS NULL) -- แถวที่ส่ง SAP แล้วปล่อยว่าง
--   เพราะไม่รู้ว่าตอนส่งใช้ Document Type อะไร (view เดิมส่ง '61' ทุกแถว)
-- ไม่แก้ SP / view -- ต้องรัน deploy/2026-12-meter-loss ก่อน (ใช้ Owner_unit) -- ไม่มี GO รันซ้ำได้
USE [SWU_contract];
SET NOCOUNT ON;
SET XACT_ABORT ON;

IF COL_LENGTH('dbo.Contract_meter_ms', 'Owner_unit') IS NULL
    THROW 50031, N'ยังไม่ได้รัน deploy/2026-12-meter-loss (ไม่มีคอลัมน์ Contract_meter_ms.Owner_unit)', 1;

BEGIN TRY
    BEGIN TRANSACTION;

    IF COL_LENGTH('dbo.Contract_meter_reading_tr', 'Document_type') IS NULL
        EXEC sys.sp_executesql N'ALTER TABLE dbo.Contract_meter_reading_tr ADD Document_type varchar(2) NULL;';

    IF OBJECT_ID(N'dbo.CK_Contract_meter_reading_tr_Document_type', N'C') IS NULL
        EXEC sys.sp_executesql N'ALTER TABLE dbo.Contract_meter_reading_tr WITH CHECK ADD CONSTRAINT CK_Contract_meter_reading_tr_Document_type
            CHECK (Document_type IS NULL OR Document_type IN (''DR'', ''61''));';

    -- เติมค่าแถวที่ยังไม่ตั้งหนี้ -- กติกาเดียวกับ CMS (billing.doc_type_of): SUS = 61 นอกนั้น (รวมว่าง) = DR
    EXEC sys.sp_executesql N'
        UPDATE rd
        SET Document_type = CASE WHEN UPPER(LTRIM(RTRIM(ISNULL(ms.Owner_unit, '''')))) = ''SUS'' THEN ''61'' ELSE ''DR'' END
        FROM dbo.Contract_meter_reading_tr rd
        INNER JOIN dbo.Contract_meter_ms ms ON ms.Meter_id = rd.Meter_id
        WHERE rd.Document_type IS NULL AND rd.Contract_fi_doc IS NULL;';

    IF EXISTS (
        SELECT 1 FROM sys.extended_properties ep
        WHERE ep.major_id = OBJECT_ID(N'dbo.Contract_meter_reading_tr') AND ep.name = N'MS_Description'
          AND ep.minor_id = COLUMNPROPERTY(OBJECT_ID(N'dbo.Contract_meter_reading_tr'), 'Document_type', 'ColumnId')
    )
        EXEC sys.sp_updateextendedproperty @name = N'MS_Description',
            @value = N'Document Type ที่ส่ง SAP: DR = ส่วนพัฒนากายภาพ, 61 = ส่วนพัฒนาความยั่งยืน เก็บ ณ ตอนบันทึกจาก Contract_meter_ms.Owner_unit',
            @level0type = N'SCHEMA', @level0name = N'dbo',
            @level1type = N'TABLE', @level1name = N'Contract_meter_reading_tr',
            @level2type = N'COLUMN', @level2name = N'Document_type';
    ELSE
        EXEC sys.sp_addextendedproperty @name = N'MS_Description',
            @value = N'Document Type ที่ส่ง SAP: DR = ส่วนพัฒนากายภาพ, 61 = ส่วนพัฒนาความยั่งยืน เก็บ ณ ตอนบันทึกจาก Contract_meter_ms.Owner_unit',
            @level0type = N'SCHEMA', @level0name = N'dbo',
            @level1type = N'TABLE', @level1name = N'Contract_meter_reading_tr',
            @level2type = N'COLUMN', @level2name = N'Document_type';

    COMMIT TRANSACTION;
END TRY
BEGIN CATCH
    IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
    THROW;
END CATCH;

-- ผลตรวจ: จำนวนแถวต่อค่า (ว่าง = แถวที่ตั้งหนี้ SAP ไปแล้วก่อนมีคอลัมน์นี้)
EXEC sys.sp_executesql N'
    SELECT Document_type, CASE WHEN Contract_fi_doc IS NULL THEN N''ยังไม่ตั้งหนี้'' ELSE N''ตั้งหนี้แล้ว'' END AS SAP_status,
           COUNT(*) AS Rows
    FROM dbo.Contract_meter_reading_tr
    GROUP BY Document_type, CASE WHEN Contract_fi_doc IS NULL THEN N''ยังไม่ตั้งหนี้'' ELSE N''ตั้งหนี้แล้ว'' END
    ORDER BY 1, 2;';
