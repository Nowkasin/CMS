/* ตรวจผลการแก้ช่องว่างข้อความค่าน้ำ-ไฟ (อ่านอย่างเดียว ไม่แก้ข้อมูล) */
USE [SWU_contract]
GO
-- 1) สรุป: ทุกบรรทัดต้องขึ้น "ผ่าน"
SELECT N'view: ข้อความเว้นวรรคเดียว' AS รายการตรวจ,
       CASE WHEN COUNT(*) = 0 THEN N'ผ่าน' ELSE N'ไม่ผ่าน' END AS ผล, COUNT(*) AS จำนวนที่ผิด
FROM dbo.v_contract_price_tr_F22_3 WHERE Doc_Text LIKE N'%  %'
UNION ALL
SELECT N'Contract_F22_tr: ค่าน้ำ-ไฟเว้นวรรคเดียว',
       CASE WHEN COUNT(*) = 0 THEN N'ผ่าน' ELSE N'ไม่ผ่าน' END, COUNT(*)
FROM dbo.Contract_F22_tr
WHERE Contract_type_price_id IN (8, 9) AND ([Text] LIKE N'%  %' OR [Doc Header Text] LIKE N'%  %')
UNION ALL
SELECT N'Contract_F22_tr: Doc Header Text ตรงกับ Text',
       CASE WHEN COUNT(*) = 0 THEN N'ผ่าน' ELSE N'ไม่ผ่าน' END, COUNT(*)
FROM dbo.Contract_F22_tr
WHERE Contract_type_price_id IN (8, 9) AND [Start Flag] = 'H' AND ISNULL([Doc Header Text], N'') <> ISNULL([Text], N'')
UNION ALL
SELECT N'SP โหลดผล SAP: แก้แล้ว',
       CASE WHEN COUNT(*) = 1 THEN N'ผ่าน' ELSE N'ไม่ผ่าน' END, 1 - COUNT(*)
FROM sys.sql_modules
WHERE object_id = OBJECT_ID('dbo.sp_6000_Contract_load_F22_SAP')
  AND CHARINDEX(N'REPLACE(f.[Text], N'' '', N'''')', definition) > 0;

-- 2) ดูข้อความจริงใน F22 (ค่าน้ำ-ไฟ)
SELECT Contract_type_price_id, [Doc Header Text], [Text], COUNT(*) AS จำนวน
FROM dbo.Contract_F22_tr
WHERE Contract_type_price_id IN (8, 9) AND [Start Flag] = 'H'
GROUP BY Contract_type_price_id, [Doc Header Text], [Text]
ORDER BY Contract_type_price_id;

-- 3) ข้อความที่ view จะสร้างในการโหลดรอบถัดไป
SELECT DISTINCT Contract_type_price_id, Doc_Text
FROM dbo.v_contract_price_tr_F22_3
ORDER BY Contract_type_price_id, Doc_Text;
