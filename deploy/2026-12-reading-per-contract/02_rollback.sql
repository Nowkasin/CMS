/* ย้อน 01_apply.sql: กลับเป็น 1 แถวต่อ มิเตอร์ + รอบบิล
   ถ้ามีรอบที่ใช้ 2 สัญญาแล้ว สคริปต์หยุดโดยไม่เปลี่ยนอะไร (ต้องตัดสินใจก่อนว่าจะเก็บแถวไหน) */
SET XACT_ABORT ON;
SET ANSI_NULLS ON;
SET QUOTED_IDENTIFIER ON;
BEGIN TRANSACTION;

IF EXISTS (SELECT 1 FROM dbo.Contract_meter_reading_tr WITH (TABLOCKX, HOLDLOCK)
           GROUP BY Meter_id, Billing_year_be, Billing_month HAVING COUNT(*) > 1)
    THROW 50001, N'มีรอบบิลที่มิเตอร์เดียวมีหลายสัญญา ย้อนกลับไม่ได้', 1;

IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE object_id = OBJECT_ID(N'dbo.Contract_meter_reading_tr')
               AND name = N'UQ_Contract_meter_reading_tr_MeterPeriod')
    ALTER TABLE dbo.Contract_meter_reading_tr ADD CONSTRAINT UQ_Contract_meter_reading_tr_MeterPeriod
        UNIQUE (Meter_id, Billing_year_be, Billing_month);

IF EXISTS (SELECT 1 FROM sys.indexes WHERE object_id = OBJECT_ID(N'dbo.Contract_meter_reading_tr')
           AND name = N'UQ_Contract_meter_reading_tr_MeterPeriodContract')
    ALTER TABLE dbo.Contract_meter_reading_tr DROP CONSTRAINT UQ_Contract_meter_reading_tr_MeterPeriodContract;

EXEC(N'ALTER PROCEDURE dbo.sp_Contract_Meter_Reading_Save
    @Meter_id        INT,
    @Billing_year_be INT,
    @Billing_month   TINYINT,
    @Reading_before  INT = NULL,
    @Reading_after   INT = NULL,
    @UserId          NVARCHAR(100),
    @Contract_id     INT = NULL,
    @Contract_code   NVARCHAR(30) = NULL
AS
BEGIN
    SET NOCOUNT ON;

    DECLARE @Reading_id INT;

    SELECT @Reading_id = Reading_id
    FROM dbo.Contract_meter_reading_tr
    WHERE Meter_id = @Meter_id
      AND Billing_year_be = @Billing_year_be
      AND Billing_month = @Billing_month;

    IF @Reading_id IS NULL
    BEGIN
        INSERT INTO dbo.Contract_meter_reading_tr
            (Meter_id, Billing_year_be, Billing_month, Reading_before, Reading_after,
             Contract_id, Contract_code, UserEntry, DateEntry)
        VALUES
            (@Meter_id, @Billing_year_be, @Billing_month, @Reading_before, @Reading_after,
             @Contract_id, @Contract_code, @UserId, GETDATE());

        SET @Reading_id = SCOPE_IDENTITY();
    END
    ELSE
    BEGIN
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
