-- ไม่นับพื้นที่ "รายวัน/ชั่วคราว" ในรายงานประวัติและ Dashboard แบบเดียวกับ "ยกเลิก" (ผู้ใช้กำหนด 2026-12-06)
-- ALTER เฉพาะ View รายงาน ไม่แก้ Table/ข้อมูล/สิทธิ์ ผู้ดูแลฐานข้อมูลเป็นผู้รัน
-- สำรองนิยามปัจจุบันก่อนรัน: SELECT OBJECT_DEFINITION(OBJECT_ID(N'dbo.v_Contract_Location_forBI_history'));
-- ย้อนกลับด้วย 02_rollback_view_temporary.sql (นิยามเดียวกับ deploy/space-dashboard/04_history_report_view.sql)
USE [SWU_contract];
GO
ALTER VIEW dbo.v_Contract_Location_forBI_history AS
SELECT
    s.Snapshot_date AS [วันที่ข้อมูล],
    YEAR(s.Snapshot_date) + 543 + CASE WHEN MONTH(s.Snapshot_date) >= 10 THEN 1 ELSE 0 END AS [ปีงบประมาณ],
    s.SubArea_id AS [รหัสพื้นที่ย่อย], s.SubArea_name AS [อาคาร],
    s.Floor_BI AS [ชั้น], s.SubArea_size_meters AS [ขนาดพื้นที่ย่อย],
    s.Memo_Location AS [สถานที่ตั้ง], s.Status_Area AS [สถานะพื้นที่ย่อย],
    s.CompanyName AS [ผู้เช่า], s.Shop_Sell_BI AS [ขายอะไร],
    s.Business_Types_BI AS [ประเภทธุรกิจ], s.Shop_name_BI AS [ชื่อร้านค้า],
    s.Objective_Desc_BI AS [วัตถุประสงค์], s.Status_contract_Desc AS [สถานะสัญญา],
    s.Start_contract AS [วันเริ่มสัญญา], s.End_contract AS [วันที่สิ้นสุดสัญญา],
    1 AS [พื้นที่เช่าทั้งหมด],
    CASE WHEN n.area_status = N'เช่าอยู่' THEN 1 ELSE 0 END AS [เช่าอยู่],
    CASE WHEN n.area_status = N'ว่าง' THEN 1 ELSE 0 END AS [ว่าง],
    CASE WHEN n.area_status NOT IN (N'เช่าอยู่', N'ว่าง') THEN 1 ELSE 0 END AS [อื่น / ไม่ระบุ],
    s.Snapshot_date, s.SubArea_id, s.Location_id, s.Area_id, s.SubArea_name,
    s.SubArea_size_meters, s.Status_Area, s.Contract_id, s.Contract_code,
    s.Contract_year, s.Memo_Location, s.CompanyName, s.Type_contract_name,
    s.Start_contract, s.End_contract, s.Status_contract_Desc,
    s.Floor_BI, s.Shop_Sell_BI, s.Business_Types_BI, s.Shop_name_BI, s.Objective_Desc_BI
FROM dbo.Contract_Location_Snapshot s
-- ชุด whitespace เดียวกับ Python str.strip() รวม tab/newline/NBSP
CROSS APPLY (VALUES (
    NCHAR(9)+NCHAR(10)+NCHAR(11)+NCHAR(12)+NCHAR(13)+NCHAR(28)+NCHAR(29)+NCHAR(30)+NCHAR(31)+NCHAR(32)
    +NCHAR(133)+NCHAR(160)+NCHAR(5760)+NCHAR(8192)+NCHAR(8193)+NCHAR(8194)+NCHAR(8195)+NCHAR(8196)
    +NCHAR(8197)+NCHAR(8198)+NCHAR(8199)+NCHAR(8200)+NCHAR(8201)+NCHAR(8202)+NCHAR(8232)+NCHAR(8233)
    +NCHAR(8239)+NCHAR(8287)+NCHAR(12288)
)) w(chars)
CROSS APPLY (VALUES (
    TRIM(w.chars FROM COALESCE(s.Shop_Sell_BI, N'')) COLLATE Latin1_General_100_BIN2,
    TRIM(w.chars FROM COALESCE(s.Business_Types_BI, N'')) COLLATE Latin1_General_100_BIN2,
    TRIM(w.chars FROM COALESCE(s.Shop_name_BI, N'')) COLLATE Latin1_General_100_BIN2,
    TRIM(w.chars FROM COALESCE(s.Objective_Desc_BI, N'')) COLLATE Latin1_General_100_BIN2,
    TRIM(w.chars FROM COALESCE(s.Status_Area, N'')) COLLATE Latin1_General_100_BIN2
)) n(products, business, shop, purpose, area_status)
WHERE EXISTS (
    SELECT 1 FROM dbo.Contract_Location_Period p
    WHERE p.Period_date = s.Snapshot_date AND p.Period_status = 'CLOSED'
)
-- ยกเลิก และรายวัน/ชั่วคราว ไม่นับในรายงาน (กติกาเดียวกับ is_hidden_report_row ใน Django)
AND NOT (n.products = N'ยกเลิก' AND n.business = N'ยกเลิก'
         AND n.shop = N'ยกเลิก' AND n.purpose = N'ยกเลิก')
AND NOT (n.products = N'รายวัน/ชั่วคราว' AND n.business = N'รายวัน/ชั่วคราว'
         AND n.shop = N'รายวัน/ชั่วคราว' AND n.purpose = N'รายวัน/ชั่วคราว');

GO
-- ตรวจผล: ต้องไม่มีแถวรายวัน/ชั่วคราวใน View
SELECT COUNT(*) AS TemporaryRowsInView
FROM dbo.v_Contract_Location_forBI_history
WHERE LTRIM(RTRIM(Business_Types_BI)) = N'รายวัน/ชั่วคราว' AND LTRIM(RTRIM(Shop_name_BI)) = N'รายวัน/ชั่วคราว'
  AND LTRIM(RTRIM(Shop_Sell_BI)) = N'รายวัน/ชั่วคราว' AND LTRIM(RTRIM(Objective_Desc_BI)) = N'รายวัน/ชั่วคราว';
