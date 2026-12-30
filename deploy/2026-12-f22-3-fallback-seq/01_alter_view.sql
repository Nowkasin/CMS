/* view F22_3 (นิยามจาก DEV 2026-12-24)
   1) seq ไม่ว่างสำหรับสัญญาที่ไม่มีค่าเช่ารายเดือน
   2) ใช้ Meter_type_cd เป็นรหัสค่าใช้จ่ายตรง ๆ: 8 = ค่าไฟฟ้า, 9 = ค่าน้ำ (ตาม PRD)
   3) (2026-12-25) ออกค่าน้ำ-ไฟที่จดหลังงวดค่าเช่าสุดท้ายด้วย (เดือนสุดท้ายของผู้เช่าที่ออก) วันที่ = วันที่ 1 ของเดือนถัดไป
   ก่อนรันบน PRD: สำรองนิยาม view เดิม และตรวจ Contract_mapping_gl ว่า GL ค่าไฟอยู่กับ 8, GL ค่าน้ำอยู่กับ 9 */
USE [SWU_contract]
GO
IF NOT EXISTS (SELECT 1 FROM dbo.Contract_type_price_ms WHERE Contract_type_price_id = '8' AND Contract_type_price_desc LIKE N'ค่าไฟ%')
   OR NOT EXISTS (SELECT 1 FROM dbo.Contract_type_price_ms WHERE Contract_type_price_id = '9' AND Contract_type_price_desc LIKE N'ค่าน้ำ%')
BEGIN
    RAISERROR(N'หยุด: รหัสต้องเป็น 8 = ค่าไฟ และ 9 = ค่าน้ำ', 16, 1);
    SET NOEXEC ON;   -- ข้ามทุก batch ที่เหลือ
END
GO
ALTER VIEW [dbo].[v_contract_price_tr_F22_3]
AS
    WITH contract AS
    (/*------ (0) ข้อมูลระดับสัญญา (จากทุกประเภทราคา) + ธงว่าสัญญานี้มีค่าใช้พื้นที่รายเดือนไหม --------*/
     SELECT Contract_code, Contract_year, Contract_id,
            MAX(Start_contract) AS Start_contract, MAX(End_contract) AS End_contract,
            MAX(Customer_id) AS Customer_id, MAX(SAPVendor_Id) AS SAPVendor_Id,
            MAX(GroupCustomerId) AS GroupCustomerId, MAX(UserEntry) AS UserEntry,
            MAX(Contract_grouping) AS Contract_grouping, MAX(Status_workflow__id) AS Status_workflow__id,
            MAX(Status_contract_id) AS Status_contract_id, MAX(Objective_id) AS Objective_id,
            MAX(CASE WHEN RTRIM(Contract_type_price_desc) = N'ค่าใช้พื้นที่รายเดือน' THEN 1 ELSE 0 END) AS has_monthly,
            MAX(CASE WHEN RTRIM(Contract_type_price_desc) = N'ค่าใช้พื้นที่รายเดือน' THEN LEFT(Contract_Installment_month_year, 6) END) AS last_rent_month
     FROM   dbo.v_contract_price_tr
     WHERE  SAPVendor_Id IS NOT NULL AND Status_workflow__id = '40'
     GROUP BY Contract_code, Contract_year, Contract_id
    ),
rent AS
    (/*------ (1) ต้นแบบ : ค่าใช้พื้นที่รายเดือน (เดือน N) --------*/
     SELECT Contract_code, Contract_id, Contract_Installment_seq, Contract_Installment_month_year, Contract_duedate
     FROM   dbo.v_contract_price_tr
     WHERE  RTRIM(Contract_type_price_desc) = N'ค่าใช้พื้นที่รายเดือน'
            AND SUBSTRING(Contract_debt_cd, 1, 1) = '1'
            AND SAPVendor_Id IS NOT NULL AND Status_workflow__id = '40'
     GROUP BY Contract_code, Contract_id, Contract_Installment_seq, Contract_Installment_month_year, Contract_duedate
    ),
meter AS
    (/*------ (2) ค่าน้ำ-ไฟ ต่อสัญญา(id+code) × ประเภท × เดือนที่จด × Document_type --------*/
     SELECT rd.Contract_id, rd.Contract_code,
            CAST(ms.Meter_type_cd AS int) AS Contract_type_price_id,
            rd.Billing_year_be, rd.Billing_month,
            CONCAT(CAST(rd.Billing_year_be AS int) - 543,
                   RIGHT('0' + CAST(CAST(rd.Billing_month AS int) AS varchar(2)), 2)) AS Billing_month_year,
            /* วันที่ 1 ของเดือนถัดจากเดือนที่จด ใช้เป็นวันที่ตั้งหนี้เมื่อสัญญาไม่มีค่าเช่ารายเดือน */
            DATEADD(MONTH, 1, DATEFROMPARTS(CAST(rd.Billing_year_be AS int) - 543, CAST(rd.Billing_month AS int), 1)) AS fallback_due,
            ISNULL(NULLIF(LTRIM(RTRIM(rd.Document_type)), ''), '61') AS Document_type,
            COUNT(*) AS meter_count,
            SUM(rd.Reading_after - rd.Reading_before) AS total_units,
            SUM(rd.amount) AS meter_amount
     FROM      dbo.Contract_meter_reading_tr rd
     INNER JOIN dbo.Contract_meter_ms ms ON ms.Meter_id = rd.Meter_id
     WHERE   ms.Meter_type_cd IN ('8', '9') AND rd.amount IS NOT NULL AND rd.Contract_fi_date IS NULL -- ดึงเฉพาะที่ยังไม่ตั้งหนี้
             AND EXISTS (SELECT 1 FROM dbo.Contract_meter_tr ct
                         WHERE ct.Contract_id = rd.Contract_id AND ct.Meter_id = rd.Meter_id AND ct.UseOrNot = 1)
     GROUP BY rd.Contract_id, rd.Contract_code, ms.Meter_type_cd, rd.Billing_year_be, rd.Billing_month,
              ISNULL(NULLIF(LTRIM(RTRIM(rd.Document_type)), ''), '61')
    ),
map AS
    (/*------ (3) Mapping GL ของ F22_3 --------*/
     SELECT a.GroupCustomerId, a.Contract_type_price_id, a.GL_number, a.GL_number_desc, a.GL_Program, b.GroupCustomerName
     FROM      dbo.Contract_mapping_gl a LEFT JOIN
               dbo.Contract_group_customer_ms b ON b.GroupCustomerId = a.GroupCustomerId
     WHERE   a.UseOrNot = 1 AND a.GL_Program = '[sp_6000_Contract_F22_3]'
    )
SELECT c.Contract_code, c.Contract_year, c.Contract_id,
       /* สัญญาไม่มีค่าเช่ารายเดือน: ใช้เลขเดือนนับจากวันเริ่มสัญญา (สูตรเดียวกับงวดค่าเช่า)
          ห้ามเป็น NULL เพราะ sp_6000_Contract_F22_3 จับคู่ด้วย seq = @seq ถ้า NULL แถวจะไม่มีข้อมูล*/
       COALESCE(r.Contract_Installment_seq, DATEDIFF(MONTH, c.Start_contract, m.fallback_due) + 1) AS Contract_Installment_seq,
       COALESCE(r.Contract_Installment_month_year, CONVERT(char(6), m.fallback_due, 112)) AS Contract_Installment_month_year,
       COALESCE(r.Contract_duedate, m.fallback_due) AS Contract_duedate,
       m.Contract_type_price_id, RTRIM(tp.Contract_type_price_desc) AS Contract_type_price_desc,
       c.SAPVendor_Id, c.GroupCustomerId, d.GroupCustomerName, c.UserEntry AS buasri, c.Contract_grouping,
       c.Start_contract, c.End_contract, c.Customer_id, c.Status_workflow__id, c.Status_contract_id, c.Objective_id,
       d.GL_number, d.GL_number_desc, d.GL_Program,
       m.Billing_year_be, m.Billing_month, m.Billing_month_year, m.meter_count, m.total_units,
       CAST(ROUND(m.meter_amount, 2) AS numeric(18, 2)) AS sum_amount,
       '1000' AS Company_Code,
       m.Document_type AS Document_Type,
       'THB' AS Currency, '0000' AS Branch_number, 'OX' AS Tax_Code, '0000' AS Business_place, 'R003' AS Payment_Term,
       CONCAT(RTRIM(tp.Contract_type_price_desc), N' : ',
              LTRIM(RTRIM(dbo.ChangeMonthToTHAIShort(SUBSTRING(m.Billing_month_year, 5, 2)))), N' ',  /* ฟังก์ชันคืนค่ามีช่องว่างหัวท้าย */
              CAST(CAST(LEFT(m.Billing_month_year, 4) AS int) + 543 AS nvarchar(4))) AS Doc_Text,
       CONVERT(nvarchar(10), COALESCE(r.Contract_duedate, m.fallback_due), 104) AS Posting_Date,
       CONVERT(nvarchar(10), COALESCE(r.Contract_duedate, m.fallback_due), 104) AS Doc_Date,
       CONVERT(nvarchar(10), COALESCE(r.Contract_duedate, m.fallback_due), 104) AS Base_Line_Date
FROM   meter m
INNER JOIN contract c ON c.Contract_id = m.Contract_id AND c.Contract_code = m.Contract_code
LEFT  JOIN rent r ON r.Contract_id = m.Contract_id AND r.Contract_code = m.Contract_code
                 AND LEFT(r.Contract_Installment_month_year, 6) = CONVERT(char(6), m.fallback_due, 112)  /* ค่าเช่างวดเดือนถัดจากเดือนที่จด */
INNER JOIN dbo.Contract_type_price_ms tp ON tp.Contract_type_price_id = m.Contract_type_price_id
INNER JOIN map d ON d.Contract_type_price_id = m.Contract_type_price_id
                AND ((c.GroupCustomerId = 3  AND SUBSTRING(c.SAPVendor_Id, 1, 2) =  '21' AND d.GroupCustomerId = 3) OR
                     (c.GroupCustomerId <> 3 AND SUBSTRING(c.SAPVendor_Id, 1, 2) <> '21' AND d.GroupCustomerId = 0))
WHERE  m.meter_amount > 0
  AND (r.Contract_id IS NOT NULL      /* สัญญามีค่าเช่างวดนั้น: ออกตามเดิม */
       OR c.has_monthly = 0        /* สัญญาไม่มีค่าเช่ารายเดือนเลย (เช่น ตู้หยอดเหรียญ): ออกด้วยวันที่ fallback */
       OR CONVERT(char(6), m.fallback_due, 112) > c.last_rent_month);  /* พ้นงวดค่าเช่าสุดท้าย (ผู้เช่าออก): ค่าน้ำ-ไฟเดือนสุดท้ายยังต้องตั้งหนี้ */
GO
SET NOEXEC OFF;
GO
