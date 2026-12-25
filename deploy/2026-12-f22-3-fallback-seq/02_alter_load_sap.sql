/* sp_6000_Contract_load_F22_SAP (นิยามจาก DEV 2026-12-25) -- ต้องรันคู่กับ 01_alter_view.sql
   view เปลี่ยน Doc_Text ให้เว้นวรรคเดียว แต่ SP นี้จับคู่เลขอ่านด้วยข้อความเดียวกัน
   ถ้ารันแค่ view เลขเอกสาร SAP จะไม่ถูกบันทึกกลับที่ค่าน้ำ-ไฟ
   ก่อนรันบน PRD: สำรองนิยามเดิม และเทียบว่า PRD ตรงกับไฟล์นี้นอกเหนือจากจุดที่แก้ */
USE [SWU_contract]
GO
SET ANSI_NULLS ON
GO
SET QUOTED_IDENTIFIER ON
GO
ALTER PROCEDURE [dbo].[sp_6000_Contract_load_F22_SAP]

@p_buasri nvarchar(25), --- budsri 
@ret nvarchar(1) OUTPUT

AS
BEGIN
DELETE [SWU_Contract].[dbo].[Contract_F22_tr_SAP_X];
INSERT INTO [SWU_Contract].[dbo].[Contract_F22_tr_SAP_X]
SELECT * 
FROM OPENROWSET('Microsoft.ACE.OLEDB.12.0',
  'Excel 12.0 Xml; HDR=YES; IMEX=1;
   Database=C:\bp\Contract\export_SAP.xlsx',
   [Data$]);

 DELETE  [dbo].[Contract_F22_tr_SAP];
INSERT INTO [SWU_Contract].[dbo].[Contract_F22_tr_SAP]
SELECT   [Cleared/Open Items Symbol]
      ,[Account]
      ,[Name]
      ,[Reference]
        ,convert(datetime,[dbo].[ChangeDateToEng]([Document Date]),103) as [Document Date] 
	   ,convert(datetime,[dbo].[ChangeDateToEng]([Posting Date]),103) as [Posting Date] --,[Posting Date] 
      ,[Document Type]
      ,[Document Number]
      ,[Special G/L Ind#]
       ,convert(datetime,[dbo].[ChangeDateToEng]([Net Due Date]),103) as [Net Due Date]--,[Net Due Date]
      ,[Amount in Doc# Curr#]
      ,[Document Currency]
      ,[Clearing Document]
      ,[Text]
      ,[Ref#key (header) 1]
  FROM [SWU_contract].[dbo].[Contract_F22_tr_SAP_X]
--WAITFOR DELAY '00:00:30';  

					--select * into [dbo].[Contract_F22_tr_test] from [dbo].[Contract_F22_tr]
					--- ปรับปรุง Contract_F22_tr

					update b 
					set b.[AR_SAP_Installment_no]=a.[Document Number]
					--select convert(date,b.[Posting Date]),a.[Document Number]
					  FROM [SWU_Contract].[dbo].[Contract_F22_tr_SAP] a 
					  inner join [dbo].[Contract_F22_tr] b ON a.[Reference]=rtrim(b.[Assignment]) and rtrim(a.[Text])=rtrim(b.[Text]) and b.[Start Flag]='H'

					----- ปรับปรุง Contract_Installment_tr
					-- 1. ใบเสร็จ เลขที่ อยู่ในDocument Number -- Contract_F22_tr_SAP
					-- 2. ต้องเป็นวัน posting date 
					-- 3. status = 0
					declare @count_ int  --- นับรายการที่จะทำการ ปรับปรุง

					----- ไม่ใช้งาน
					----------select * from [SWU_Contract].[dbo].[Contract_Installment_tr] aa inner join [dbo].[Contract_F22_tr]  bb
					----------On aa.Contract_id=bb.Contract_id and
					----------aa.[Contract_Installment_seq] = bb.[Contract_Installment_seq] and
					----------aa.[Contract_type_price_id]=bb.[Contract_type_price_id]
					---------- and 
					------------convert(date,aa.Contract_fi_date)=convert(date,bb.[Posting Date]) and
					----------bb.[Start Flag]='H'

					select  @count_ =count(*) 
					from [SWU_Contract].[dbo].[Contract_Installment_tr] aa inner join [dbo].[Contract_F22_tr]  bb
					On aa.Contract_id=bb.Contract_id and
					aa.[Contract_Installment_seq] = bb.[Contract_Installment_seq] and
					aa.[Contract_type_price_id]=bb.[Contract_type_price_id]
					 and 
					--convert(date,aa.Contract_fi_date)=convert(date,bb.[Posting Date]) and
					bb.[Start Flag]='H'
					and
					--aa.Contract_debt_to_SAP=0 and
					bb.AR_SAP_Installment_no is not null  --- 

					update aa
					set aa.Contract_debt_to_SAP='1' ,
					aa.[Contract_fi_doc]=bb.AR_SAP_Installment_no,
					aa.Contract_fi_date=convert(date,
					concat(substring(bb.[Posting Date],7,4),'.',substring(bb.[Posting Date],4,2),'.',substring(bb.[Posting Date],1,2)
					),111)
					--select convert(date,bb.[Posting Date]),convert(date,aa.Contract_fi_date),aa.Contract_fi_doc
					--select  convert(date,bb.[Posting Date]),*
					from [SWU_Contract].[dbo].[Contract_Installment_tr] aa inner join [dbo].[Contract_F22_tr]  bb
					On aa.Contract_id=bb.Contract_id and
					aa.[Contract_Installment_seq] = bb.[Contract_Installment_seq] and
					aa.[Contract_type_price_id]=bb.[Contract_type_price_id]
					 and 
					--convert(date,aa.Contract_fi_date)=convert(date,bb.[Posting Date]) and
					bb.[Start Flag]='H'
					 and
					--aa.Contract_debt_to_SAP=0 and
					bb.AR_SAP_Installment_no is not null  --- 
					--WAITFOR DELAY '00:00:30'; 

					if @count_ = 0 set @ret='0' else set @ret= '1' 

					-- ===== ส่วนเพิ่ม: บันทึก FI_Doc / FI_Date ค่าน้ำ-ไฟฟ้า =====
					UPDATE rd
					SET rd.Contract_debt_to_SAP = '1',
						rd.Contract_fi_doc  = f.AR_SAP_Installment_no,
						rd.Contract_fi_date = CONVERT(date, f.[Posting Date], 104)
					FROM dbo.Contract_meter_reading_tr rd
					INNER JOIN dbo.Contract_meter_ms ms
							ON ms.Meter_id = rd.Meter_id
					INNER JOIN dbo.Contract_F22_tr f
							ON  f.Contract_id = rd.Contract_id
							AND f.[Reference] = rd.Contract_code
							AND f.Contract_type_price_id =
								CAST(ms.Meter_type_cd AS int)
							AND RTRIM(f.[Document Type ]) =
								ISNULL(NULLIF(LTRIM(RTRIM(rd.Document_type)), ''), '61')
					INNER JOIN dbo.Contract_type_price_ms tp
							ON tp.Contract_type_price_id = f.Contract_type_price_id
					WHERE f.[Start Flag] = 'H'
					  AND f.AR_SAP_Installment_no IS NOT NULL
					  AND rd.Contract_fi_date IS NULL
					  AND rd.Amount IS NOT NULL
					  AND ms.Meter_type_cd IN ('8', '9')
					  AND EXISTS (SELECT 1 FROM dbo.Contract_meter_tr ct
								  WHERE ct.Contract_id = rd.Contract_id
									AND ct.Meter_id = rd.Meter_id
									AND ct.UseOrNot = 1)
					  -- ประเภท + เดือนที่จด ต้องตรงกับ Text (Doc_Text ใน view) เทียบแบบตัดช่องว่าง: รองรับทั้งข้อความเดิม (เว้น 2 วรรค) และใหม่
					  AND REPLACE(f.[Text], N' ', N'') =
						  REPLACE(CONCAT(RTRIM(tp.Contract_type_price_desc), N' : ',
								 dbo.ChangeMonthToTHAIShort(
									 RIGHT('0' + CAST(CAST(rd.Billing_month AS int) AS varchar(2)), 2)),
								 N' ',
								 CAST(CAST(rd.Billing_year_be AS int) AS nvarchar(4))), N' ', N'');

					IF @@ROWCOUNT > 0 SET @ret = '1';

					--EXEC  [dbo].[sp_6000_Contract_Confirm_F22]
					--		@p_buasri = @p_buasri

					 --,[Contract_id]
						  --,[Contract_Installment_seq]
						  --,[Contract_type_price_id]
						  --,[AR_SAP_Installment_no]
						  --,[Sysdate]
						  --,[Buasri_Id]


					--  INSERT INTO [dbo].[Contract_F22_tr_SAP]
					--SELECT * 
					--FROM OPENROWSET('Microsoft.ACE.OLEDB.12.0',
					--  'Excel 12.0 Xml; HDR=YES; IMEX=1;
					--   Database=C:\bp\Contract\export_SAP.xlsx',
					--   [Sheet1$]);

return  @ret

END
GO
