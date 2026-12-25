/* เลขอ่านมิเตอร์: 1 แถวต่อ มิเตอร์ + รอบบิล + สัญญา (เดิม มิเตอร์ + รอบบิล)
   รองรับผู้เช่าเก่าออกและผู้เช่าใหม่เข้าในรอบบิลเดียวกัน -- ผู้ใช้สั่ง 2026-12-25
   ทรานแซกชันเดียว รันซ้ำได้ ไม่มี GO */
SET XACT_ABORT ON;
SET ANSI_NULLS ON;
SET QUOTED_IDENTIFIER ON;
BEGIN TRANSACTION;

IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE object_id = OBJECT_ID(N'dbo.Contract_meter_reading_tr')
               AND name = N'UQ_Contract_meter_reading_tr_MeterPeriodContract')
    ALTER TABLE dbo.Contract_meter_reading_tr ADD CONSTRAINT UQ_Contract_meter_reading_tr_MeterPeriodContract
        UNIQUE (Meter_id, Billing_year_be, Billing_month, Contract_id);

IF EXISTS (SELECT 1 FROM sys.indexes WHERE object_id = OBJECT_ID(N'dbo.Contract_meter_reading_tr')
           AND name = N'UQ_Contract_meter_reading_tr_MeterPeriod')
    ALTER TABLE dbo.Contract_meter_reading_tr DROP CONSTRAINT UQ_Contract_meter_reading_tr_MeterPeriod;

EXEC(N'ALTER PROCEDURE dbo.sp_Contract_Meter_Reading_Save
    @Meter_id        INT,
    @Billing_year_be INT,
    @Billing_month   TINYINT,
    @Reading_before  INT = NULL,
    @Reading_after   INT = NULL,
    @UserId          NVARCHAR(100),
    @Contract_id     INT = NULL,            -- สัญญาที่เลขอ่านรอบนี้อยู่ภายใต้
    @Contract_code   NVARCHAR(30) = NULL    -- รหัสสัญญา (snapshot ตอนบันทึก)
AS
BEGIN
    SET NOCOUNT ON;

    DECLARE @Reading_id INT;

    /* ผู้เรียกไม่บอกสัญญา แต่รอบนี้มีเลขของหลายสัญญา: ไม่รู้ว่าจะแก้แถวไหน ห้ามเดา */
    IF @Contract_id IS NULL AND
       (SELECT COUNT(*) FROM dbo.Contract_meter_reading_tr
        WHERE Meter_id = @Meter_id AND Billing_year_be = @Billing_year_be AND Billing_month = @Billing_month) > 1
    BEGIN
        RAISERROR(N''มิเตอร์นี้มีเลขอ่านของหลายสัญญาในรอบบิลเดียวกัน ต้องระบุ @Contract_id'', 16, 1);
        RETURN;
    END

    /* แถวของสัญญานี้ก่อน ไม่มีจึงใช้แถวเก่าที่ยังไม่ระบุสัญญา -- แถวของสัญญาอื่นไม่ถูกเขียนทับ */
    SELECT TOP 1 @Reading_id = Reading_id
    FROM dbo.Contract_meter_reading_tr
    WHERE Meter_id = @Meter_id
      AND Billing_year_be = @Billing_year_be
      AND Billing_month = @Billing_month
      AND (@Contract_id IS NULL OR Contract_id = @Contract_id OR Contract_id IS NULL)
    ORDER BY CASE WHEN Contract_id IS NULL THEN 1 ELSE 0 END;

    IF @Reading_id IS NULL
    BEGIN
        INSERT INTO dbo.Contract_meter_reading_tr
            (Meter_id, Billing_year_be, Billing_month, Reading_before, Reading_after,
             Contract_id, Contract_code,
             UserEntry, DateEntry)
        VALUES
            (@Meter_id, @Billing_year_be, @Billing_month, @Reading_before, @Reading_after,
             @Contract_id, @Contract_code,
             @UserId, GETDATE());

        SET @Reading_id = SCOPE_IDENTITY();
    END
    ELSE
    BEGIN
        /* COALESCE: ถ้าผู้เรียกไม่ส่งสัญญามา (NULL) ให้คงค่าเดิมในแถวไว้ */
        UPDATE dbo.Contract_meter_reading_tr
        SET Reading_before = @Reading_before,
            Reading_after  = @Reading_after,
            Contract_id    = COALESCE(@Contract_id, Contract_id),
            Contract_code  = COALESCE(@Contract_code, Contract_code),
            UserUpdate     = @UserId,
            DateUpdate     = GETDATE()
        WHERE Reading_id = @Reading_id;
    END

    SELECT @Reading_id AS Reading_id;
END');

COMMIT TRANSACTION;
