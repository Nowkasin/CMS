/*
  คัดลอกข้อมูลพื้นที่เดือนตุลาคม 2569 จาก dbo.Contract_Location_forBI (ระบบเดิม)
  เข้า dbo.Contract_Location_Snapshot เป็นรอบที่ปิดแล้ว (CLOSED) อ่านต้นทางอย่างเดียว ไม่ลบหรือแก้ Contract_Location_forBI

  ผลที่ได้
  - แท็บประวัติรายเดือนและ Space Dashboard เห็นเดือน ต.ค. 2569
    (ต้องมี View v_Contract_Location_forBI_history ด้วย ดู deploy/space-dashboard/04)
  - รอบที่กำลังจัดทำใช้รายละเอียด (ชั้น/สินค้า/ประเภทธุรกิจ/ชื่อร้าน/วัตถุประสงค์)
    ของ ต.ค. เป็นค่าเริ่มต้น เมื่อพื้นที่นั้นยังไม่มีใน Contract_Location_Input

  ข้อมูลต้นทาง
  - Contract_Location_forBI ไม่มีคอลัมน์วันที่ จึงกำหนด Snapshot_date = 2026-10-31 เอง
  - SWU2-16 และ SWU3-5 มี 2 แถวที่ค่าเหมือนกัน เก็บไว้พื้นที่ละ 1 แถว
    (PK ของ Snapshot คือ Snapshot_date + SubArea_id)
  - Location_id / Floor_BI / Contract_year / Contract_id เป็น float ในตารางเดิม
    แปลงผ่าน int ก่อน เพื่อให้ได้ "1" ไม่ใช่ "1.0"

  วิธีใช้
  1. เปลี่ยน @user เป็น Buasri ID ของผู้คัดลอกข้อมูล
  2. เลือกฐานข้อมูลเดียวกับ DB_NAME ใน .env แล้วรันทั้งไฟล์
  3. ถ้าผิดพลาด ทั้งหมดถูก Rollback ไม่มีอะไรค้าง
  ย้อนกลับได้ด้วย 02_rollback_october_snapshot.sql
*/
SET NOCOUNT ON;
SET XACT_ABORT ON;

DECLARE @user          nvarchar(100) = N'<buasri id>';
DECLARE @snapshot_date date          = '2026-10-31';

IF @user = N'<buasri id>' OR LTRIM(RTRIM(@user)) = N''
BEGIN
    RAISERROR(N'กรุณาเปลี่ยน @user เป็น Buasri ID ก่อนรัน', 16, 1);
    RETURN;
END;

IF EXISTS (SELECT 1 FROM dbo.Contract_Location_Snapshot WHERE Snapshot_date = @snapshot_date)
   OR EXISTS (SELECT 1 FROM dbo.Contract_Location_Period WHERE Period_date = @snapshot_date)
BEGIN
    RAISERROR(N'มีรอบ 2026-10-31 อยู่แล้ว ไม่คัดลอกซ้ำ', 16, 1);
    RETURN;
END;

IF EXISTS (SELECT 1 FROM dbo.Contract_Location_forBI WHERE SubArea_id IS NULL OR LTRIM(RTRIM(SubArea_id)) = N'')
BEGIN
    RAISERROR(N'พบแถวที่ไม่มี SubArea_id ใน Contract_Location_forBI', 16, 1);
    RETURN;
END;

BEGIN TRANSACTION;

INSERT dbo.Contract_Location_Snapshot (
    Snapshot_date, SubArea_id, Location_id, Area_id, SubArea_name, SubArea_size_meters,
    Status_Area, Contract_id, Contract_code, Contract_year, Memo_Location,
    CompanyName, Type_contract_name, Start_contract, End_contract, Status_contract_Desc,
    Floor_BI, Shop_Sell_BI, Business_Types_BI, Shop_name_BI, Objective_Desc_BI,
    Closed_by, Closed_at
)
SELECT
    @snapshot_date,
    LTRIM(RTRIM(b.SubArea_id)),
    CAST(CAST(b.Location_id AS int) AS nvarchar(10)),
    b.Area_id,
    b.SubArea_name,
    CAST(b.SubArea_size_meters AS decimal(18, 2)),
    b.Status_Area,
    CAST(b.Contract_id AS int),
    b.Contract_code,
    CAST(CAST(b.Contract_year AS int) AS nvarchar(4)),
    b.Memo_Location,
    b.CompanyName,
    b.Type_contract_name,
    CAST(b.Start_contract AS date),
    CAST(b.End_contract AS date),
    b.Status_contract_Desc,
    CAST(CAST(b.Floor_BI AS int) AS nvarchar(10)),
    b.Shop_Sell_BI,
    b.Business_Types_BI,
    b.Shop_name_BI,
    b.Objective_Desc_BI,
    @user,
    SYSDATETIME()
FROM (
    SELECT f.*, ROW_NUMBER() OVER (
        PARTITION BY LTRIM(RTRIM(f.SubArea_id))
        ORDER BY f.Contract_id DESC, f.Start_contract DESC
    ) AS rn
    FROM dbo.Contract_Location_forBI f
) AS b
WHERE b.rn = 1;

-- นับจากตารางแทน @@ROWCOUNT เพราะ SSMS ที่ต่อ connection ใหม่เอง (Msg 4083) จะไม่มีค่า rowcount
DECLARE @imported int = (SELECT COUNT(*) FROM dbo.Contract_Location_Snapshot WHERE Snapshot_date = @snapshot_date);

INSERT dbo.Contract_Location_Period
    (Period_date, Period_status, Opened_by, Opened_at, Closed_by, Closed_at, Modified_by)
VALUES
    (@snapshot_date, 'CLOSED', @user, SYSDATETIME(), @user, SYSDATETIME(), @user);

COMMIT TRANSACTION;

PRINT N'คัดลอกข้อมูล ต.ค. 2569 เข้า Snapshot แล้ว ' + CAST(@imported AS nvarchar(10)) + N' แถว';

-- ตรวจผล: ควรได้ 665 แถว และรอบ 2026-10-31 เป็น CLOSED
SELECT COUNT(*) AS snapshot_rows FROM dbo.Contract_Location_Snapshot WHERE Snapshot_date = @snapshot_date;
SELECT Period_date, Period_status, Closed_by, Closed_at FROM dbo.Contract_Location_Period ORDER BY Period_date;
