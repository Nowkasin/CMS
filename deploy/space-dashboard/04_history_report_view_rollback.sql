-- คืน View รายงานก่อนกรอง; ต้องย้อนโค้ด CMS ที่ใช้คอลัมน์อังกฤษด้วย
-- ไม่ลบ/เปลี่ยนข้อมูล Snapshot; ใช้เมื่อได้รับคำสั่งให้ rollback เท่านั้น
ALTER VIEW dbo.v_Contract_Location_forBI_history AS
SELECT Snapshot_date AS [วันที่ข้อมูล],
    YEAR(Snapshot_date) + 543 + CASE WHEN MONTH(Snapshot_date) >= 10 THEN 1 ELSE 0 END AS [ปีงบประมาณ],
    SubArea_id AS [รหัสพื้นที่ย่อย], SubArea_name AS [อาคาร], Floor_BI AS [ชั้น],
    SubArea_size_meters AS [ขนาดพื้นที่ย่อย], Memo_Location AS [สถานที่ตั้ง],
    Status_Area AS [สถานะพื้นที่ย่อย], CompanyName AS [ผู้เช่า], Shop_Sell_BI AS [ขายอะไร],
    Business_Types_BI AS [ประเภทธุรกิจ], Shop_name_BI AS [ชื่อร้านค้า],
    Objective_Desc_BI AS [วัตถุประสงค์], Status_contract_Desc AS [สถานะสัญญา],
    Start_contract AS [วันเริ่มสัญญา], End_contract AS [วันที่สิ้นสุดสัญญา],
    1 AS [พื้นที่เช่าทั้งหมด],
    CASE WHEN Status_Area = N'เช่าอยู่' THEN 1 ELSE 0 END AS [เช่าอยู่],
    CASE WHEN Status_Area = N'ว่าง' THEN 1 ELSE 0 END AS [ว่าง]
FROM dbo.Contract_Location_Snapshot;
