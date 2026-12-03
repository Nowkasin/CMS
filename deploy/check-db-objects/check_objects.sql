/*
  ตรวจว่า Table / View / Stored Procedure ที่ CMS ใช้มีอยู่ครบในฐานข้อมูลปัจจุบัน
  อ่านอย่างเดียว: ไม่สร้าง ไม่แก้ ไม่ลบอะไร
  รายชื่อรวบรวมจาก SQL ใน meters/services/ (ปรับเมื่อ Service อ้าง Object ใหม่)

  วิธีใช้: เปิดใน SSMS แล้วเลือกฐานข้อมูลเดียวกับ DB_NAME ใน .env ก่อนรัน
*/
SET NOCOUNT ON;

DECLARE @expected TABLE (obj_name sysname PRIMARY KEY, expected_type varchar(10), used_by nvarchar(200));

INSERT INTO @expected (obj_name, expected_type, used_by) VALUES
-- สัญญา / ลูกค้า
('Contract_hrd_tr',                     'TABLE', N'สัญญา (หลัก)'),
('Contract_tr',                         'TABLE', N'สัญญา'),
('Contract_customer_tr',                'TABLE', N'ลูกค้า'),
('Contract_Customer_SAP_ms',            'TABLE', N'ลูกค้า SAP'),
('Contract_status_ms',                  'TABLE', N'สถานะสัญญา'),
('Contract_workflow_status_ms',         'TABLE', N'สถานะ Workflow'),
('Contract_price_tr',                   'TABLE', N'ราคา / ใบแจ้งหนี้'),
('Contract_type_price_ms',              'TABLE', N'ประเภทราคา'),
('Contract_type_contract_bi_ms',        'TABLE', N'ประเภทสัญญา BI'),
('Contract_objective_bi_ms',            'TABLE', N'วัตถุประสงค์ BI'),
('Contract_debt_ms',                    'TABLE', N'ประเภทหนี้'),
('Contract_Installment_tr',             'TABLE', N'งวดชำระ'),
('Contract_Installment_tr_dt',          'TABLE', N'รายละเอียดงวด'),
-- พื้นที่
('Contract_location_ms',                'TABLE', N'สถานที่'),
('Contract_location_area_ms',           'TABLE', N'พื้นที่'),
('Contract_location_subarea_ms',        'TABLE', N'SubArea'),
('Contract_Location_area_tr',           'TABLE', N'พื้นที่ของสัญญา'),
('Contract_Location_Period',            'TABLE', N'รอบข้อมูลพื้นที่'),
('Contract_Location_Snapshot',          'TABLE', N'Snapshot รอบที่ปิด'),
('Contract_Location_Input',             'TABLE', N'ข้อมูลกรอกพื้นที่'),
-- มิเตอร์
('Contract_meter_ms',                   'TABLE', N'ทะเบียนมิเตอร์'),
('Contract_meter_tr',                   'TABLE', N'มิเตอร์ของสัญญา'),
('Contract_meter_phase_ms',             'TABLE', N'เฟสมิเตอร์'),
('Contract_meter_reading_tr',           'TABLE', N'เลขอ่านมิเตอร์'),
-- ค่าล้างจาน / ยกเลิกสัญญา
('Contract_dishwash_tr',                'TABLE', N'ค่าล้างจาน'),
('Contract_termination_tr',             'TABLE', N'ยกเลิกสัญญา'),
('Contract_termination_tr_log',         'TABLE', N'ประวัติยกเลิกสัญญา'),
('Contract_termination_installment_dt', 'TABLE', N'งวดที่เลือกตอนยกเลิก'),
-- สิทธิ์ / Log
('Sysmenu',                             'TABLE', N'เมนู'),
('SysGroup',                            'TABLE', N'กลุ่มผู้ใช้'),
('SysUserGroupAssiciate',               'TABLE', N'ผู้ใช้-กลุ่ม'),
('SysMenuGroupAssociate',               'TABLE', N'กลุ่ม-เมนู'),
('Contract_activity_log',               'TABLE', N'Activity log'),
-- View
('v_Contract_Location_forBI_history',   'VIEW',  N'ประวัติรายงานพื้นที่ (deploy/space-dashboard/04)'),
('v_contact_for_pdf',                   'VIEW',  N'ใบแจ้งหนี้ PDF'),
-- Stored Procedure
('sp_Contract_Meter_Save',                         'PROC', N'บันทึกมิเตอร์'),
('sp_Contract_Meter_BindToContract',               'PROC', N'ผูกมิเตอร์กับสัญญา'),
('sp_Contract_Meter_SelectByContract',             'PROC', N'มิเตอร์ตามสัญญา'),
('sp_Contract_Meter_Reading_Save',                 'PROC', N'บันทึกเลขอ่าน'),
('sp_Contract_Termination_Save',                   'PROC', N'บันทึกยกเลิกสัญญา'),
('sp_Contract_Termination_Delete',                 'PROC', N'ลบยกเลิกสัญญา'),
('sp_Contract_Termination_SelectByContract',       'PROC', N'อ่านยกเลิกสัญญา'),
('sp_Contract_Termination_SetInstallmentSelection','PROC', N'เลือกงวดตอนยกเลิก'),
('sp_Contract_Termination_CloseMeterBilling',      'PROC', N'ปิดบิลมิเตอร์'),
('sp_Contract_Activity_Log_Add',                   'PROC', N'เขียน Activity log'),
('sp_6000_Contact_Doc_invoice',                    'PROC', N'ใบแจ้งหนี้'),
('SP_Contract_Location_SubArea_Test',              'PROC', N'ข้อมูลพื้นที่รายวัน');

-- 1) สถานะของแต่ละ Object: OK / MISSING / WRONG TYPE
SELECT
    e.expected_type,
    e.obj_name,
    e.used_by,
    CASE
        WHEN o.object_id IS NULL THEN 'MISSING'
        WHEN (e.expected_type = 'TABLE' AND o.type <> 'U')
          OR (e.expected_type = 'VIEW'  AND o.type <> 'V')
          OR (e.expected_type = 'PROC'  AND o.type <> 'P') THEN 'WRONG TYPE (' + RTRIM(o.type) + ')'
        ELSE 'OK'
    END AS status,
    o.modify_date
FROM @expected AS e
LEFT JOIN sys.objects AS o
    ON o.name = e.obj_name AND o.schema_id = SCHEMA_ID('dbo')
ORDER BY CASE WHEN o.object_id IS NULL THEN 0 ELSE 1 END, e.expected_type, e.obj_name;

-- 2) จำนวนแถวของแต่ละ Table (จาก metadata ไม่ต้องสแกนตาราง)
SELECT e.obj_name, SUM(p.rows) AS row_count
FROM @expected AS e
JOIN sys.tables AS t ON t.name = e.obj_name AND t.schema_id = SCHEMA_ID('dbo')
JOIN sys.partitions AS p ON p.object_id = t.object_id AND p.index_id IN (0, 1)
GROUP BY e.obj_name
ORDER BY e.obj_name;

-- 3) View บุคลากรบน Linked Server ที่ใช้ตอนล็อกอิน (ถ้ารันไม่ผ่าน = Linked Server หรือสิทธิ์มีปัญหา)
SELECT TOP (1) 'v_sarabun_ess_Person OK' AS linked_server_check
FROM [EMPLOYEE].[SAP_FI].[dbo].[v_sarabun_ess_Person];
