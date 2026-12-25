// static/meters/js/tour.js -- ทัวร์พาคลิกทีละขั้นในแต่ละหน้า (โหลดจาก base.html)
//
// วิธีทำงาน
//   - หน้าไหนมีทัวร์ ดูจาก <body data-page="url_name"> เทียบกับ TOURS ข้างล่าง
//   - แต่ละขั้นชี้ element ด้วย CSS selector (ส่วนใหญ่เป็น [data-tour="..."] ที่ติดไว้ใน template)
//     ใส่ได้หลายตัวเลือก ใช้ตัวแรกที่มองเห็นอยู่ -- เช่นตารางบนจอใหญ่ / การ์ดบนมือถือ
//     ขั้นที่หา element ไม่เจอหรือถูกซ่อนจะถูกข้ามเอง (ไม่ทำให้ทัวร์พัง)
//   - เปิดทัวร์: ปุ่ม "พาชมหน้านี้" บนแถบบน, ลิงก์ในหน้าคู่มือ (?tour=1) หรือการ์ดชวนที่โผล่
//     ครั้งแรกที่เข้าหน้านั้น (จำใน localStorage ต่อเบราว์เซอร์ -- ถ้าเก็บไม่ได้ก็แค่ชวนซ้ำ)
//   - คีย์ลัด: → / Enter ถัดไป, ← ย้อนกลับ, Esc ปิด
//
// เพิ่มทัวร์หน้าใหม่: ติด data-tour="ชื่อ" ที่ element ใน template แล้วเพิ่ม TOURS['url_name']
// รักษาชื่อ data-tour เดิมไว้ ถ้าเปลี่ยนต้องแก้ที่นี่พร้อมกัน (ดู AGENTS.md)
(function () {
  'use strict';

  var TOURS = {
    help: [
      { target: ['[data-tour="sidebar"]'], title: 'เมนูหลัก',
        body: 'เมนูทางซ้ายแสดงเฉพาะงานที่บัญชีของคุณได้รับสิทธิ์ บนมือถือกดปุ่มขีด 3 ขีดมุมซ้ายบนเพื่อเปิดเมนู' },
      { target: ['[data-tour="tour-button"]'], title: 'ปุ่ม "พาชมหน้านี้"',
        body: 'เปิดหน้าไหนแล้วไม่แน่ใจ กดปุ่มนี้ ระบบจะพาชี้ทีละจุดของหน้านั้นเหมือนตอนนี้' },
      { target: ['[data-tour="help-link"]'], title: 'กลับมาที่คู่มือได้ทุกเมื่อ',
        body: 'ไอคอนเครื่องหมายคำถามพากลับมาหน้าคู่มือนี้ ซึ่งมีภาพเคลื่อนไหวสาธิตทุกขั้นตอน' },
      { target: ['[data-tour="help-sections"]'], title: 'เลือกหัวข้อที่ต้องการ',
        body: 'แต่ละหัวข้อมีขั้นตอนเป็นข้อๆ และปุ่ม "ลองทำในหน้าจริง" ที่พาไปหน้านั้นพร้อมเปิดทัวร์ให้' },
    ],

    dashboard: [
      { target: ['[data-tour="stats"]'], title: 'ภาพรวมมิเตอร์',
        body: 'จำนวนมิเตอร์น้ำ ไฟฟ้า และสัญญาที่ผูกอยู่ การ์ด "รอ Gen เลข" เป็นสีส้มเมื่อมีมิเตอร์ที่ยังไม่มีเลข' },
      { target: ['[data-tour="type-tabs"]'], title: 'กรองตามประเภท',
        body: 'สลับดูเฉพาะพื้นที่ที่มีมิเตอร์น้ำหรือมิเตอร์ไฟฟ้า ตัวเลขในวงเล็บคือจำนวนพื้นที่ในตาราง' },
      { target: ['[data-tour="search"]'], title: 'ค้นหา',
        body: 'พิมพ์รหัสสัญญา ชื่อลูกหนี้ หรือเลขมิเตอร์ แล้วกดค้นหา (กดปุ่ม / บนคีย์บอร์ดเพื่อมาที่ช่องนี้ได้ทันที)' },
      { target: ['[data-tour="table"]', '[data-tour="table-mobile"]'], title: 'รายการพื้นที่',
        body: 'หนึ่งแถวคือหนึ่งพื้นที่ย่อย กดไอคอนดินสอเพื่อแก้เลขมิเตอร์และบันทึกเลขอ่านรายเดือนของพื้นที่นั้น' },
      { target: ['[data-tour="export"]'], title: 'ส่งออก Excel',
        body: 'ได้ไฟล์ Excel ตามตัวกรองและคำค้นที่เห็นบนจอตอนนี้' },
    ],

    edit_meter: [
      { target: ['form[method="get"]'], title: 'เลือกรอบบิลก่อน',
        body: 'แสดงเฉพาะเดือนที่มีเลขอ่านแล้ว กดเพื่อดูหรือแก้ ถ้าจะบันทึกเดือนถัดไป กดปุ่ม + กรอกรอบ หรือกด เลือกเดือนอื่น' },
      { target: ['#waterEnable'], title: 'มิเตอร์น้ำ',
        body: 'ติ๊กเพื่อแก้ไขมิเตอร์น้ำ แล้วกรอกเลขหลังของรอบนี้ ระบบคิดหน่วยและยอดเงินให้ใต้ช่อง เลขเครื่องวัดอยู่ใน ข้อมูลเครื่อง (ถ้าเว้นว่าง เลขเดิมจะถูกลบ)' },
      { target: ['#electricEnable'], title: 'มิเตอร์ไฟฟ้า',
        body: 'เหมือนน้ำ มิเตอร์ที่มี CT จะคูณตัวคูณให้เอง ระบบไฟฟ้า 1 เฟส / 3 เฟส เลือกได้ใน ข้อมูลเครื่อง' },
      { target: ['form[data-confirm-submit] button[type="submit"]'], title: 'บันทึก',
        body: 'แถบนี้แสดงยอดรวมน้ำ-ไฟ กดบันทึกแล้วระบบจะสรุปค่าที่กรอกให้ตรวจอีกครั้ง เลขหลังต้องไม่น้อยกว่าเลขก่อน' },
    ],

    meter_list: [
      { target: ['[data-tour="add"]'], title: 'เพิ่มมิเตอร์ใหม่',
        body: 'ลงทะเบียนมิเตอร์ให้พื้นที่ย่อย ถ้าเป็นมิเตอร์น้ำและยังไม่มีเลข ระบบจะ Gen เลข (W001...) ให้' },
      { target: ['[data-tour="filters"]'], title: 'กรองและค้นหา',
        body: 'ดูเฉพาะมิเตอร์ที่ใช้งาน/ปิดใช้งาน เลือกประเภท หรือค้นจากสถานที่ เลขมิเตอร์ รหัสสัญญา' },
      { target: ['[data-tour="table"]'], title: 'รายการมิเตอร์',
        body: 'เลขมิเตอร์อยู่ซ้ายสุด ชี้เมาส์ที่แถวจะมีปุ่มคัดลอกเลข กดดินสอทางขวาเพื่อแก้ไขหรือปิดใช้งาน' },
    ],

    meter_new: [
      { target: ['#subareaCombo', '#subareaSelect'], title: 'เลือกพื้นที่ย่อย',
        body: 'พิมพ์ค้นหาชื่อหรือรหัสพื้นที่ แล้วเลือกจากรายการ สถานที่และพื้นที่จะถูกเติมให้อัตโนมัติ' },
      { target: ['#meterTypeSelect'], title: 'ประเภทมิเตอร์',
        body: 'เลือกน้ำหรือไฟฟ้า (แก้ภายหลังไม่ได้)' },
      { target: ['#meterNoInput'], title: 'เลขประจำเครื่องวัด',
        body: 'มิเตอร์น้ำเว้นว่างได้ ระบบจะ Gen เลขให้ มิเตอร์ไฟฟ้าใส่เลขจริงจากการไฟฟ้า' },
      { target: ['#meterForm button[type="submit"]'], title: 'บันทึก',
        body: 'ระบบจะสรุปค่าที่กรอกให้ตรวจก่อนบันทึก' },
    ],

    meter_edit: [
      { target: ['#meterNoInput'], title: 'แก้เลขมิเตอร์',
        body: 'ถ้าจะเปลี่ยนเลขให้พิมพ์เลขใหม่ ห้ามเว้นว่าง เพราะเลขเดิมจะหายถาวร' },
      { target: ['#openDisableBtn', '#enableBtn'], title: 'เปิด/ปิดใช้งาน',
        body: 'เลิกใช้มิเตอร์ตัวนี้ให้กดปิดใช้งานมิเตอร์นี้ ข้อมูลยังอยู่และเปิดกลับได้' },
      { target: ['#meterForm button[type="submit"]'], title: 'บันทึก',
        body: 'แถบนี้บอกว่าแก้ช่องไหนไปแล้ว กดบันทึกแล้วระบบจะสรุปค่าให้ตรวจก่อนบันทึกจริง' },
    ],

    step1: [
      { target: ['#billing-month'], title: '1. เลือกรอบบิล',
        body: 'เลือกเดือนและปี พ.ศ. ของค่าน้ำ-ค่าไฟที่จะนำเข้า ค่าเริ่มต้นคือเดือนที่แล้ว' },
      { target: ['#dropzone'], title: '2. เลือกไฟล์ Excel',
        body: 'ลากไฟล์ .xlsx มาวาง หรือกดเพื่อเลือกไฟล์ ต้องมีชีทชื่อขึ้นต้นด้วย "สัญญาปี" และคำว่า น้ำ / ไฟ' },
      { target: ['#btnSubmit'], title: '3. ไปตรวจสอบข้อมูล',
        body: 'ขั้นนี้ยังไม่บันทึกอะไรลงระบบ ระบบจะอ่านไฟล์แล้วพาไปหน้าตรวจสอบ' },
      // เล่าล่วงหน้าว่าหน้าขั้น 2–4 จะเจออะไร -- หน้าเหล่านั้นเปิดได้เฉพาะหลังอัปโหลดไฟล์จริง (stepper.html data-tour="stepper")
      { target: ['[data-tour="stepper"] > :nth-child(2)'], title: 'จากนั้น: ตรวจสอบข้อมูล',
        body: 'ระบบแสดงทุกแถวในไฟล์แยกตามสถานะ "มีปัญหา" บอกเลขแถวใน Excel ที่ต้องแก้ "มีในระบบแล้ว" จะอัปเดตมิเตอร์ตัวเดิม ถ้ามีแถวที่มีปัญหาให้แก้ไฟล์แล้วอัปโหลดใหม่ ยังไม่มีอะไรถูกบันทึก' },
      { target: ['[data-tour="stepper"] > :nth-child(3)'], title: 'จากนั้น: ยืนยันนำเข้า',
        body: 'สรุปสิ่งที่จะนำเข้าให้ดูอีกครั้ง ติ๊กยืนยันแล้วกดบันทึก ระบบบันทึกทั้งไฟล์ในครั้งเดียว ถ้าแถวใดล้มจะไม่บันทึกอะไรเลยและบอกว่าแถวไหนมีปัญหา' },
      { target: ['[data-tour="stepper"] > :nth-child(4)'], title: 'สุดท้าย: เสร็จสิ้น',
        body: 'แสดงผลการนำเข้า ดาวน์โหลดเป็นไฟล์ CSV เก็บไว้ได้ และดูย้อนหลังได้ที่เมนูประวัติการใช้งาน แต่ละหน้ากดปุ่มพาชมเพื่อดูรายละเอียดของหน้านั้นได้อีก' },
      // โหมดสาธิต (steppage.py upload_demo): กดแล้วไปหน้าตรวจสอบจริงด้วยข้อมูลตัวอย่าง ทัวร์เปิดต่อเองทุกหน้า
      { target: ['[data-tour="demo"]'], title: 'ลองกับข้อมูลตัวอย่าง',
        body: 'อยากเห็นหน้าจริงของขั้น 2–4? กด "ลองเลย" ระบบใส่ข้อมูลตัวอย่างแล้วพาเดินทีละหน้า ไม่บันทึกอะไรลงระบบ',
        action: { label: 'ลองเลย', run: function () { clickEl('#btnDemo'); } } },
    ],

    step2: [
      { target: ['[data-tour="status-tabs"]'], title: 'ดูทีละสถานะ',
        body: 'ถ้ามีแถวที่ผิดพลาด หน้าจะเปิดแท็บ "มีปัญหา" ให้ก่อน แต่ละแถวบอกเลขแถวใน Excel ที่ต้องกลับไปแก้' },
      { target: ['[data-tour="table"]'], title: 'ตรวจรายละเอียด',
        body: '"มีในระบบแล้ว" = จะอัปเดตมิเตอร์ตัวเดิม ไม่สร้างซ้ำ  "ข้าม" = พื้นที่ที่ไม่คิดค่า' },
      { target: ['[data-tour="next"]'], title: 'ถัดไป',
        body: 'ไปต่อได้เมื่อไม่มีแถวที่มีปัญหา ถ้ามี ให้แก้ในไฟล์ Excel แล้วอัปโหลดใหม่',
        demoAction: { label: 'ไปขั้นที่ 3', run: function () { clickEl('a[data-tour="next"]'); } } },
    ],

    step3: [
      { target: ['#confirmCheckbox'], title: 'ยืนยันว่าตรวจแล้ว',
        body: 'ติ๊กยืนยันก่อน ปุ่มบันทึกจึงจะกดได้' },
      { target: ['#btnConfirm'], title: 'บันทึกลงระบบ',
        body: 'บันทึกทั้งไฟล์ในครั้งเดียว ถ้าแถวใดล้ม ระบบจะไม่บันทึกอะไรเลยและบอกว่าแถวไหนมีปัญหา',
        // สาธิต: ติ๊กยืนยันให้ แล้วกดปุ่มจริง -- หน้าต่างยืนยันยังขึ้นให้ผู้ใช้กดเองเหมือนใช้งานจริง
        demoAction: { label: 'ลองกดยืนยัน', run: function () {
          var box = document.getElementById('confirmCheckbox');
          if (box && !box.checked) box.click();
          clickEl('#btnConfirm');
        } } },
    ],

    step4: [
      { target: ['[data-tour="csv"]'], title: 'เก็บผลไว้อ้างอิง',
        body: 'ดาวน์โหลดผลการนำเข้าเป็นไฟล์ CSV ได้ ประวัติการนำเข้าทุกครั้งดูย้อนหลังได้ที่เมนูประวัติการใช้งาน' },
      // แถบนี้มีเฉพาะโหมดสาธิต (stepper.html) -- ใช้งานจริงขั้นนี้ถูกข้ามเอง
      { target: ['[data-upload-demo]'], title: 'จบการสาธิต',
        body: 'นี่คือหน้าตาหลังนำเข้าเสร็จ ข้อมูลตัวอย่างไม่ได้ถูกบันทึกจริง กด "ออกจากโหมดสาธิต" แล้วอัปโหลดไฟล์จริงได้เลย' },
    ],

    download_form: [
      { target: ['[data-tour="period"]'], title: 'เลือกรอบบิล',
        body: 'เปิดหน้ามาเป็นเดือนปัจจุบัน กด ‹ › เพื่อไปเดือนก่อน/ถัดไป หรือเลือกเดือนและปีเอง' },
      { target: ['#rowSearch', '#selectAllRows'], title: 'ค้นหาและกรอง',
        body: 'พิมพ์รหัสสัญญา ชื่อผู้เช่า SubArea หรือเลขมิเตอร์ กด "ยังไม่ครบ" ดูแถวที่ยังไม่มีเลขอ่านหรือยอดเงิน และ "เลือกแล้ว" ทวนแถวที่ติ๊กไว้' },
      { target: ['#selectAllRows'], title: 'เลือกรายการ',
        body: 'ติ๊กทีละแถว หรือเลือกทั้งหมดของแถวที่กำลังแสดง' },
      { target: ['[data-tour="download"]'], title: 'ดาวน์โหลด',
        body: 'แถบนี้บอกจำนวนและยอดรวมที่เลือก ได้ไฟล์ Excel แยกชีทน้ำประปาและไฟฟ้า พร้อมชีทคำนวณยอดรวม' },
    ],

    phase_list: [
      { target: ['[data-tour="add"]'], title: 'เพิ่มระบบไฟฟ้า',
        body: 'ตัวเลือกนี้จะไปโผล่ใน dropdown "ระบบไฟฟ้า" ของหน้ามิเตอร์' },
      { target: ['[data-tour="status-tabs"]'], title: 'ใช้งาน / ปิดใช้งาน',
        body: 'ปิดใช้งานแทนการลบ มิเตอร์ที่ใช้ค่านั้นอยู่จะไม่ได้รับผลกระทบ' },
    ],

    termination_search: [
      { target: ['[data-tour="tabs"]'], title: 'คิวงาน',
        body: 'แท็บ "หมดอายุแล้ว รอบันทึกยกเลิก" คืองานที่ต้องทำ เรียงจากสัญญาที่หมดอายุนานที่สุด' },
      { target: ['[data-tour="filters"]'], title: 'กรองและค้นหา',
        body: 'ค่าเริ่มต้นแสดงเฉพาะสัญญาจริง สลับดูฉบับร่างได้จากช่องซ้ายสุด' },
      { target: ['[data-tour="table"]', '[data-tour="table-mobile"]'], title: 'เลือกสัญญา',
        body: 'กด "บันทึกยกเลิก" ที่แถวของสัญญาเพื่อเข้าไปกรอกข้อมูลการยกเลิก' },
    ],

    termination_detail: [
      { target: ['#terminationCase'], title: 'เลือกกรณีการยกเลิก',
        body: 'ยกเลิกก่อนครบอายุ = จัดการต่อได้ 2 เดือน (ต้องระบุวันที่แจ้งยกเลิก)  สิ้นสุดและไม่ต่อ = 1 เดือน' },
      { target: ['#openConfirmBtn'], title: 'บันทึก',
        body: 'ระบบจะสรุปงวดสุดท้ายที่จัดการได้ให้ดูก่อนยืนยัน บันทึกแล้วแก้ไม่ได้ ถ้าผิดให้ลบแล้วบันทึกใหม่' },
      { target: ['#openDeleteBtn'], title: 'ลบรายการยกเลิก',
        body: 'ใช้เมื่อบันทึกผิด ระบบจะคืนสถานะสัญญาเดิมให้' },
    ],

    invoice_search: [
      { target: ['[data-tour="filters"]'], title: 'ค้นหาช่องเดียว',
        body: 'พิมพ์รหัสสัญญา ชื่อผู้เช่า เลขเอกสาร SAP หรือรหัสผู้เช่า ก็เจอ เลือกเดือนที่ตั้งหนี้จากรายการหรือปุ่มลัด ตัวกรองอื่นอยู่ใน "ตัวกรองเพิ่มเติม"' },
      { target: ['[data-tour="table"]'], title: 'หนึ่งแถว = หนึ่งใบแจ้งหนี้',
        body: 'หนึ่งใบรวมทุกเลขเอกสาร SAP ของสัญญาที่ตั้งหนี้วันเดียวกัน พร้อมยอดรวม คำที่ค้นจะถูกไฮไลต์ ติ๊กใบที่ต้องการพิมพ์' },
      { target: ['[data-tour="print"]'], title: 'พิมพ์ใบแจ้งหนี้',
        body: 'เปิดหน้าใบแจ้งหนี้ขนาด A4 หน้าละหนึ่งใบ แล้วสั่งพิมพ์หรือบันทึกเป็น PDF จากหน้านั้น' },
    ],

    invoice_print: [
      { target: ['[data-tour="print-btn"]'], title: 'พิมพ์ / บันทึก PDF',
        body: 'สั่งพิมพ์ทุกใบในหน้านี้ หรือเลือกเครื่องพิมพ์เป็น "บันทึกเป็น PDF" หนึ่งใบต่อหนึ่งหน้า A4' },
      { target: ['.invoice-sheet .inv-items'], title: 'รายการในใบแจ้งหนี้',
        body: 'ค่าน้ำ/ค่าไฟมีเลขมิเตอร์ต่อท้าย ถ้ามีหลายมิเตอร์ประเภทเดียวกันจะมีบรรทัดรวมยอดแล้วแยกรายมิเตอร์ใต้บรรทัดนั้น มิเตอร์ที่มี CT แสดงตัวคูณและหน่วยจริง' },
    ],

    dishwash: [
      { target: ['[data-tour="dw-filters"]'], title: 'เลือกรอบบิลและค้นหา',
        body: 'เลือกเดือนและปี พ.ศ. ของรอบบิล ค้นหาสัญญาด้วยรหัสหรือชื่อผู้เช่าได้ ระบบบันทึกเฉพาะสัญญาที่แสดงอยู่' },
      { target: ['[data-tour="dw-table"]'], title: 'กรอกยอดค่าล้างจาน',
        body: 'กรอกยอดเงินและหมายเหตุของแต่ละสัญญา ล้างช่องยอดเพื่อลบรายการของรอบนั้น รายการที่ตั้งหนี้ SAP แล้วแก้ไม่ได้' },
      { target: ['[data-tour="dw-save"]'], title: 'บันทึก',
        body: 'ระบบถามยืนยันก่อนบันทึกทั้งตารางในครั้งเดียว' },
    ],

    phase_new: [
      { target: ['#phaseTypeInput'], title: 'รหัสระบบไฟฟ้า',
        body: 'ค่านี้ถูกบันทึกลงมิเตอร์แต่ละตัว ห้ามซ้ำกับรายการอื่น ระบบตรวจให้ทันทีขณะพิมพ์ (ต่างกันแค่ช่องว่างก็ถือว่าซ้ำ)' },
      { target: ['#phaseDescInput'], title: 'ชื่อที่แสดง',
        body: 'ใช้แสดงในตัวเลือกของหน้าจัดการมิเตอร์เท่านั้น ด้านล่างช่องมีตัวอย่างให้ดู' },
      { target: ['#phaseSaveBtn'], title: 'บันทึก',
        body: 'ระบบสรุปค่าที่กรอกให้ตรวจอีกครั้งก่อนบันทึกจริง' },
    ],

    phase_edit: [
      { target: ['#phaseTypeInput'], title: 'รหัสถูกล็อก',
        body: 'รหัสที่มีมิเตอร์ใช้อยู่จะถูกล็อก กด "แก้รหัส" ถ้าจำเป็นจริง มิเตอร์เดิมจะยังเก็บรหัสเก่า ระบบไม่แก้ตามให้' },
      { target: ['#phaseDescInput'], title: 'ชื่อที่แสดง',
        body: 'แก้ได้อิสระ ไม่กระทบข้อมูลมิเตอร์' },
      { target: ['[data-tour="phase-impact"]'], title: 'ผลกระทบ',
        body: 'จำนวนมิเตอร์ที่ใช้รหัสนี้ และกี่ตัวต่อผ่าน CT' },
      { target: ['#phaseMetersList'], title: 'มิเตอร์ที่ใช้รหัสนี้',
        body: 'ดูพื้นที่ย่อย CT สัญญา และสถานะ กดดินสอเพื่อไปแก้มิเตอร์ตัวนั้น' },
      { target: ['#phaseSaveBtn'], title: 'แถบด้านล่าง',
        body: 'บอกว่าแก้อะไรไปแล้วก่อนกดบันทึก ถ้าเลิกใช้รายการนี้กด "ปิดใช้งานรายการนี้" ทางซ้าย' },
    ],

    // หน้าของเมนูพื้นที่เช่า -- อ้าง ID/โครงที่มีอยู่แล้วในเทมเพลต ไม่เพิ่ม data-tour เพื่อไม่ชนงานที่แก้คู่กัน
    space_dashboard: [
      { target: ['[data-dashboard-period-form]', '#dashboard-period'], title: 'เลือกเดือนและปี',
        body: 'ข้อมูลทั้งหน้าเปลี่ยนตามเดือนและปี พ.ศ. ที่เลือก กราฟรายเดือนเรียงตามปีงบประมาณ ตุลาคม–กันยายน' },
      { target: ['svg[aria-labelledby="occupancy-chart-title"]'], title: 'อัตราการเช่ารายเดือน',
        body: 'เทียบกับเป้าหมาย 95% สีบอกระดับ: แดงต่ำกว่า 80% ส้มต่ำกว่าเป้า ฟ้าตามเป้า เขียวสูงกว่าเป้า' },
      { target: ['main table'], title: 'ตารางสรุป',
        body: 'รายละเอียดการใช้พื้นที่ของเดือนที่เลือก รายการที่ทั้ง 4 ช่องเป็น "ยกเลิก" ไม่นับรวม' },
    ],

    space_profile_preview: [
      { target: ['#period-title'], title: 'รอบข้อมูล',
        body: 'รอบที่กำลังจัดทำ กรอกได้จนกว่าจะปิดรอบ เมื่อถึงสิ้นเดือนกด "ปิดรอบข้อมูล" ที่นี่' },
      { target: ['#history-period'], title: 'ประวัติรายเดือน',
        body: 'เลือกเดือนที่ปิดรอบแล้วเพื่อดูข้อมูลย้อนหลัง (อ่านอย่างเดียว)' },
      { target: ['#filter-q'], title: 'ค้นหาและกรอง',
        body: 'พิมพ์รหัสพื้นที่ ชื่อพื้นที่ รหัสสัญญา ผู้เช่า หรือรายละเอียดร้านค้า คั่นหลายคำด้วยช่องว่าง' },
      { target: ['main table'], title: 'รายการพื้นที่',
        body: 'กดไอคอนจัดการเพื่อเปิดรายละเอียดและกรอกข้อมูลร้านค้า' },
    ],

    space_profile_detail: [
      { target: ['#space-info-title'], title: 'ข้อมูลพื้นที่',
        body: 'ข้อมูลพื้นที่และสัญญาจากระบบ แก้จากหน้านี้ไม่ได้' },
      { target: ['#shop-name'], title: 'รายละเอียดร้านค้า',
        body: 'กรอกชื่อร้าน สินค้าที่ขาย ประเภทธุรกิจ และวัตถุประสงค์ เลือก "รายวัน/ชั่วคราว" หรือ "ยกเลิก" ได้เมื่อพื้นที่ไม่ได้เช่าประจำ' },
      { target: ['#space-purpose'], title: 'ประเภทธุรกิจและวัตถุประสงค์',
        body: 'พิมพ์เพื่อค้นหาจากค่าที่เคยกรอก หรือพิมพ์ค่าใหม่ได้ ถ้ามีค่าใกล้เคียงระบบจะเสนอให้เลือกแทน เพื่อไม่ให้ชื่อซ้ำกันใน Dashboard' },
    ],

    space_period_comparison: [
      { target: ['nav[aria-label="ประเภทข้อมูลพื้นที่"]'], title: 'แท็บข้อมูลพื้นที่',
        body: 'สลับไปจัดทำข้อมูลรอบปัจจุบัน ดูประวัติรายเดือน หรือเปรียบเทียบรอบได้จากแท็บนี้' },
      { target: ['#comparison-title'], title: 'เปลี่ยนแปลงจากรอบก่อน',
        body: 'เทียบรอบที่ปิดล่าสุดกับรอบที่ปิดก่อนหน้าโดยอัตโนมัติ ต้องปิดรอบแล้วอย่างน้อย 2 รอบจึงจะมีผลเปรียบเทียบ' },
      { target: ['[aria-label="กรองตามการเปลี่ยนแปลง"]'], title: 'การ์ดประเภทการเปลี่ยนแปลง',
        body: 'กดการ์ดเพื่อกรองรายการ: เพิ่มใหม่ ข้อมูลเปลี่ยน ยกเลิกในรอบล่าสุด ไม่พบในรอบล่าสุด หรือไม่เปลี่ยนแปลง ตัวเลขบนการ์ดเป็นยอดทั้งรอบ' },
      { target: ['#comparison-search'], title: 'ค้นหาพื้นที่',
        body: 'พิมพ์รหัสพื้นที่หรือชื่อพื้นที่ย่อย ใช้ร่วมกับการ์ดที่เลือกอยู่ได้' },
      { target: ['[aria-label="รายการเปรียบเทียบรอบ"] table'], title: 'รายการเปลี่ยนแปลง',
        body: 'กดปุ่มดูการเปลี่ยนแปลงท้ายแถวเพื่อเปิดหน้าต่างค่าเดิม → ค่าใหม่ของแต่ละช่อง' },
    ],

    system_settings: [
      { target: ['#space-periods'], title: 'รอบข้อมูลพื้นที่และร้านค้า',
        body: 'เปิด ปิด หรือปิดก่อนกำหนดได้จากปุ่มในแต่ละแถว ระบบให้กรอกเหตุผลในหน้าต่างยืนยันทุกครั้ง' },
    ],

    ct_master: [
      { target: ['[data-tour="ct-add"]'], title: 'เพิ่มอัตรา CT',
        body: 'พิมพ์อัตราด้านปฐมภูมิ เช่น 1000 (หมายถึง 1000/5 ตัวคูณ ×200) แล้วกดเพิ่ม อัตรานี้จะขึ้นให้เลือกในหน้าจัดการมิเตอร์ทันที' },
      { target: ['[data-tour="ct-table"]'], title: 'อัตราที่มี',
        body: 'ดูตัวคูณและจำนวนมิเตอร์ที่ใช้แต่ละอัตรา ปิดใช้งานแล้วอัตรานั้นไม่ขึ้นให้เลือกใหม่ แต่มิเตอร์ที่ใช้อยู่ไม่เปลี่ยน' },
    ],

    group_permissions: [
      { target: ['[data-tour="perm-table"]'], title: 'ตารางสิทธิ์',
        body: 'แถวคือเมนูเรียงตามแถบด้านข้าง คอลัมน์คือกลุ่ม K2 ติ๊กเพื่อให้สิทธิ์ เอาติ๊กออกเพื่อถอนสิทธิ์ ช่องที่แก้จะมีกรอบสีส้ม จุดแดง ! คือเมนูที่กลุ่มยังไม่มีสิทธิ์กลุ่มเมนูแม่ จึงยังไม่ขึ้นให้ผู้ใช้เห็น' },
      { target: ['[data-tour="perm-add"]'], title: 'เพิ่มกลุ่ม',
        body: 'เลือกกลุ่มจาก K2 ที่ยังไม่มีสิทธิ์เมนู CMS เพื่อเพิ่มเป็นคอลัมน์ แล้วติ๊กเมนูที่ต้องการ การเพิ่มคนเข้ากลุ่มยังทำที่ K2' },
      { target: ['[data-tour="perm-save"]'], title: 'บันทึก',
        body: 'ระบบสรุปทุกจุดที่ให้หรือถอนสิทธิ์ให้ตรวจก่อนบันทึกลง K2 ถอนสิทธิ์คือปิดใช้งาน ไม่ลบข้อมูล ผู้ใช้เห็นผลภายใน 10 นาที' },
    ],

    activity_log: [
      { target: ['[data-tour="tabs"]'], title: 'เลือกประเภทเหตุการณ์',
        body: 'ดูเฉพาะการนำเข้าไฟล์ การแก้มิเตอร์ การยกเลิกสัญญา ฯลฯ' },
      { target: ['[data-tour="filters"]'], title: 'กรองผู้ทำรายการและช่วงวันที่',
        body: 'ใช้ปุ่มช่วงลัด วันนี้ / 7 วัน / 30 วัน / เดือนนี้ ได้ วันที่แสดงเป็น พ.ศ. ใต้ช่อง' },
      { target: ['[data-tour="table"]', '[data-tour="table-mobile"]'], title: 'รายการเหตุการณ์',
        body: 'ล่าสุดอยู่บนสุด มีรายการใหม่ระหว่างเปิดหน้า ระบบจะขึ้นแถบแจ้งให้โหลดใหม่' },
    ],
  };

  var STORE_PREFIX = 'cms-tour-seen:';
  var reduceMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var page = document.body ? document.body.getAttribute('data-page') : '';

  function storeGet(key) { try { return window.localStorage.getItem(key); } catch (e) { return null; } }
  function storeSet(key, value) { try { window.localStorage.setItem(key, value); } catch (e) { /* โหมดส่วนตัว */ } }

  function isVisible(el) {
    if (!el) return false;
    var r = el.getBoundingClientRect();
    if (r.width === 0 && r.height === 0) return false;
    var style = window.getComputedStyle(el);
    return style.visibility !== 'hidden' && style.display !== 'none';
  }

  function resolve(step) {
    for (var i = 0; i < step.target.length; i++) {
      var list = document.querySelectorAll(step.target[i]);
      for (var j = 0; j < list.length; j++) {
        var node = list[j];
        // <select data-custom-select> ถูกซ่อน แล้ว custom_select.js แสดงปุ่ม #<id>-custom-button แทน -- ชี้ปุ่มนั้น
        // (เดิมขั้น "เลือกรอบบิล" หน้าอัปโหลดถูกข้ามเงียบๆ เพราะ #billing-month มองไม่เห็น)
        if (node.tagName === 'SELECT' && node.dataset.customSelectReady === '1') {
          node = document.getElementById(node.id + '-custom-button') || node;
        }
        if (isVisible(node)) return node;
      }
    }
    return null;
  }

  // แนะนำเมนูด้านข้างทีละกลุ่ม (sidebar.html data-tour="menu-*") -- ต่อหน้าทัวร์ของหน้าแรกที่ผู้ใช้เปิดทัวร์
  // ครั้งเดียวต่อเบราว์เซอร์ และอยู่ในทัวร์หน้าคู่มือเสมอ กลุ่มที่ผู้ใช้ไม่มีสิทธิ์ไม่มีในหน้า จึงถูกข้ามเอง
  // มือถือเมนูซ่อนในลิ้นชัก -- ขั้นกลุ่มเมนูมองไม่เห็นจะถูกข้าม เหลือขั้นชี้ปุ่มเปิดเมนูแทน
  var MENU_STEPS = [
    { target: ['#sidebarOpen'], title: 'เมนูหลัก',
      body: 'กดปุ่มนี้เพื่อเปิดเมนู เมนูแสดงเฉพาะงานที่บัญชีของคุณได้รับสิทธิ์ เรียงตามขั้นตอนงานจากบนลงล่าง' },
    { target: ['[data-tour="menu-overview"]'], title: 'ภาพรวม',
      body: 'แดชบอร์ดข้อมูลมิเตอร์และภาพรวมพื้นที่เช่า ใช้ดูสถานะก่อนเริ่มงาน และแก้เลขอ่านทีละพื้นที่' },
    { target: ['[data-tour="menu-monthly"]'], title: 'งานประจำเดือน',
      body: 'เรียงตามรอบบิล: อัปโหลดไฟล์เลขอ่าน → กรอกค่าล้างจาน → ดาวน์โหลด Excel ไปตั้งหนี้ SAP → พิมพ์ใบแจ้งหนี้' },
    { target: ['[data-tour="menu-contracts"]'], title: 'สัญญาและพื้นที่',
      body: 'งานที่ทำเมื่อมีเหตุการณ์ เช่น กรอกข้อมูลร้านค้าตามรอบ หรือบันทึกยกเลิกสัญญา' },
    { target: ['[data-tour="menu-settings"]'], title: 'ตั้งค่าและข้อมูลหลัก',
      body: 'จัดการมิเตอร์ (ตั้ง CT ราคาต่อหน่วย) ระบบไฟฟ้า รอบข้อมูล และประวัติการใช้งาน พับไว้เพราะใช้นานๆ ครั้ง กดหัวข้อเพื่อเปิด' },
    { target: ['[data-tour="menu-help"]'], title: 'คู่มือการใช้งาน',
      body: 'ขั้นตอนทุกเมนูพร้อมภาพสาธิต กลับมาดูได้ทุกเมื่อ' },
    { target: ['#sidebarCollapse'], title: 'ย่อเมนู',
      body: 'ย่อแถบเหลือไอคอนเมื่อต้องการพื้นที่ทำงานกว้างขึ้น ชี้ที่ไอคอนเพื่อดูชื่อเมนู' },
  ];
  var MENU_SEEN_KEY = 'cms-tour-seen:menu';
  var includesMenu = false;

  // โหมดสาธิตการนำเข้า (stepper.html แสดงแถบ [data-upload-demo]) -- ทัวร์เปิดเอง ไม่แทรกขั้นแนะนำเมนู
  // และขั้นที่มี demoAction ใช้ปุ่มสุดท้ายพาไปหน้าถัดไปแทน "เข้าใจแล้ว"
  function isDemo() { return !!document.querySelector('[data-upload-demo]'); }
  function clickEl(sel) {
    var node = document.querySelector(sel);
    if (node) node.click();
  }
  function actionOf(step) {
    return step.action || (isDemo() && step.demoAction) || null;
  }

  function stepsForPage() {
    var own = TOURS[page] || [];
    var menu = [];
    if (own.length && !isDemo() && (page === 'help' || !storeGet(MENU_SEEN_KEY))) menu = MENU_STEPS;
    if (page === 'help') {
      // ทัวร์หน้าคู่มือมีขั้น "เมนูหลัก" แบบรวมอยู่แล้ว -- แทนด้วยขั้นแนะนำทีละกลุ่ม
      own = own.filter(function (s) { return s.target[0] !== '[data-tour="sidebar"]'; });
    }
    var menuSteps = menu.filter(function (s) { return resolve(s); });
    includesMenu = menuSteps.length > 0;
    return menuSteps.concat(own.filter(function (s) { return resolve(s); }));
  }

  // ---------------------------------------------------------------- UI
  var overlay, spot, card, steps = [], index = 0, current = null, lastFocus = null;

  function el(tag, cls, html) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (html) n.innerHTML = html;
    return n;
  }

  function build() {
    overlay = el('div', 'fixed inset-0 z-[80] print:hidden');
    overlay.setAttribute('aria-hidden', 'true');
    overlay.addEventListener('click', end);

    // ช่องส่องไฟ -- เงาขนาดใหญ่รอบกรอบทำให้ส่วนอื่นของจอมืดลง และเลื่อนตามขั้นแบบนุ่มนวล
    // ห้ามใช้ class ring-* ของ Tailwind ที่ตัวนี้ -- ring เขียน box-shadow ทับเงามืดรอบกรอบ
    spot = el('div', 'pointer-events-none fixed z-[81] rounded-xl print:hidden');
    spot.style.border = '2px solid #006767';
    spot.style.boxShadow = '0 0 0 9999px rgba(15, 23, 42, 0.55)';
    if (!reduceMotion) spot.style.transition = 'top .35s ease, left .35s ease, width .35s ease, height .35s ease';
    var pulse = el('span', 'absolute inset-0 rounded-xl ring-4 ring-brand-500/40');
    if (!reduceMotion) pulse.style.animation = 'cmsTourPulse 1.6s ease-out infinite';
    spot.appendChild(pulse);

    card = el('div', 'print:hidden fixed z-[82] w-[min(22rem,calc(100vw-2rem))] rounded-2xl bg-white p-5 shadow-2xl ring-1 ring-gray-900/10');
    card.setAttribute('role', 'dialog');
    card.setAttribute('aria-modal', 'true');
    card.setAttribute('aria-labelledby', 'cmsTourTitle');
    card.setAttribute('aria-describedby', 'cmsTourBody');
    if (!reduceMotion) card.style.transition = 'top .35s ease, left .35s ease, opacity .2s ease';

    if (!document.getElementById('cmsTourStyle')) {
      var style = el('style');
      style.id = 'cmsTourStyle';
      style.textContent = '@keyframes cmsTourPulse{0%{opacity:.9;transform:scale(1)}100%{opacity:0;transform:scale(1.08)}}';
      document.head.appendChild(style);
    }
    document.body.appendChild(overlay);
    document.body.appendChild(spot);
    document.body.appendChild(card);
  }

  function render() {
    var step = steps[index];
    var total = steps.length;
    var dots = '';
    for (var i = 0; i < total; i++) {
      dots += '<span class="h-1.5 rounded-full transition-all ' +
        (i === index ? 'w-5 bg-brand-500' : 'w-1.5 bg-gray-200') + '"></span>';
    }
    // ไกด์ "มิเตอร์จิ๋ว" (loader_mascot.js): หัวเล็กในวงกลมทุกขั้น ขั้นสุดท้ายตัวเต็มชูแขน -- ไม่มีสคริปต์นั้นก็แสดงการ์ดแบบเดิม
    var guide = window.cmsGuideMascot;
    var last = index === total - 1;
    card.innerHTML =
      (guide && last ? '<div class="-mt-1 mb-1 flex justify-center">' + guide('cheer', 'cms-guide-bounce h-24 w-[4.2rem]') + '</div>' : '') +
      '<div class="mb-2 flex items-center justify-between gap-3">' +
        '<div class="flex items-center gap-2">' +
          (guide && !last ? '<span class="flex h-9 w-9 shrink-0 items-end justify-center overflow-hidden rounded-full bg-brand-50 ring-2 ring-inset ring-brand-100">' + guide('head', 'h-9 w-8') + '</span>' : '') +
          '<span class="rounded-full bg-brand-50 px-2 py-0.5 text-xs font-semibold text-brand-700">ขั้นที่ ' + (index + 1) + ' / ' + total + '</span>' +
        '</div>' +
        '<button type="button" data-tour-close class="rounded-lg p-1 text-gray-500 hover:bg-gray-100 hover:text-gray-600" aria-label="ปิดทัวร์">' +
          '<svg class="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" stroke-width="2" aria-hidden="true"><path stroke-linecap="round" stroke-linejoin="round" d="M6 18 18 6M6 6l12 12"/></svg>' +
        '</button>' +
      '</div>' +
      '<h2 id="cmsTourTitle" class="text-base font-bold text-gray-900"></h2>' +
      '<p id="cmsTourBody" class="mt-1 text-sm leading-6 text-gray-600"></p>' +
      '<div class="mt-4 flex items-center justify-between gap-3">' +
        '<div class="flex items-center gap-1" aria-hidden="true">' + dots + '</div>' +
        '<div class="flex gap-2">' +
          (index > 0 ? '<button type="button" data-tour-prev class="rounded-lg border border-gray-200 px-3 py-1.5 text-sm font-medium text-gray-600 hover:bg-gray-50">ย้อนกลับ</button>' : '') +
          '<button type="button" data-tour-next class="rounded-lg bg-brand-500 px-4 py-1.5 text-sm font-semibold text-white hover:bg-brand-600">' +
            (actionOf(step) ? actionOf(step).label : (index === total - 1 ? 'เข้าใจแล้ว' : 'ถัดไป')) + '</button>' +
        '</div>' +
      '</div>';
    // ข้อความใส่ผ่าน textContent -- กันกรณีมีคนใส่ HTML ลงในข้อความทัวร์ภายหลัง
    card.querySelector('#cmsTourTitle').textContent = step.title;
    card.querySelector('#cmsTourBody').textContent = step.body;
    card.querySelector('[data-tour-close]').addEventListener('click', end);
    card.querySelector('[data-tour-next]').addEventListener('click', next);
    var prevBtn = card.querySelector('[data-tour-prev]');
    if (prevBtn) prevBtn.addEventListener('click', prev);

    current = resolve(step);
    if (!current) { next(); return; }
    // เป้าที่สูงกว่าครึ่งจอ (เช่นรายการมิเตอร์บนมือถือ ยาวหลายพัน px) เลื่อนให้หัวอยู่บนจอแทนจัดกึ่งกลาง
    // ไม่งั้นจอไปอยู่กลางรายการ ไม่เห็นหัวข้อ และกรอบ/พื้นมืดหลุดนอกจอทั้งหมด
    var tall = current.getBoundingClientRect().height > window.innerHeight * 0.5;
    if (tall) {
      window.scrollTo({ top: Math.max(0, current.getBoundingClientRect().top + window.scrollY - TALL_TOP),
        behavior: reduceMotion ? 'auto' : 'smooth' });
    } else {
      current.scrollIntoView({ block: 'center', behavior: reduceMotion ? 'auto' : 'smooth' });
    }
    // รอการเลื่อนจอจบก่อนวางกรอบ (smooth scroll ไม่มี event จบที่ใช้ได้ทุกเบราว์เซอร์)
    setTimeout(place, reduceMotion ? 0 : 350);
    place();
    card.querySelector('[data-tour-next]').focus();
  }

  // เว้นให้ Top Nav ที่ติดบนจอ ตอนเลื่อนหาเป้าที่สูงมาก
  var TALL_TOP = 88;
  // กรอบของเป้าที่สูงเกินครึ่งจอครอบแค่ส่วนบน (สูงสุดราวครึ่งจอ) ให้มีที่วางการ์ดคำอธิบายข้างใต้
  // และไม่เกินขอบจอ -- กรอบสูงเท่าเป้า (หลายพัน px) ทำให้กรอบและเงามืดรอบกรอบอยู่นอกจอหมด
  function visiblePart(r) {
    var vh = window.innerHeight;
    if (r.height <= vh * 0.5) return r;
    var top = Math.max(r.top, 8);
    var bottom = Math.min(r.bottom, top + vh * 0.45);
    if (bottom <= top) return r;   // เป้าเลื่อนพ้นจอไปแล้ว ใช้ตำแหน่งจริง
    return { top: top, bottom: bottom, left: r.left, right: r.right, width: r.width, height: bottom - top };
  }

  function place() {
    if (!current || !card) return;
    var pad = 6;
    var r = visiblePart(current.getBoundingClientRect());
    spot.style.top = (r.top - pad) + 'px';
    spot.style.left = (r.left - pad) + 'px';
    spot.style.width = (r.width + pad * 2) + 'px';
    spot.style.height = (r.height + pad * 2) + 'px';

    var vw = window.innerWidth, vh = window.innerHeight;
    var cw = card.offsetWidth, ch = card.offsetHeight, gap = 14;
    var top, left;
    if (r.bottom + gap + ch <= vh) {          // ใต้ element
      top = r.bottom + gap;
    } else if (r.top - gap - ch >= 0) {       // เหนือ element
      top = r.top - gap - ch;
    } else {                                   // element สูงเต็มจอ -- วางมุมล่าง
      top = vh - ch - 16;
    }
    left = Math.min(Math.max(16, r.left), vw - cw - 16);
    card.style.top = Math.max(16, top) + 'px';
    card.style.left = left + 'px';
  }

  function next() {
    var act = actionOf(steps[index]);
    if (act) { end(); act.run(); return; }   // ปุ่มทำงานจริง (เริ่มสาธิต / ไปหน้าถัดไป) ปิดทัวร์ก่อนแล้วค่อยกด
    if (index < steps.length - 1) { index++; render(); } else { end(); }
  }
  function prev() {
    if (index > 0) { index--; render(); }
  }

  function onKey(e) {
    if (e.key === 'Escape') { e.preventDefault(); end(); }
    else if (e.key === 'ArrowRight') { e.preventDefault(); next(); }
    else if (e.key === 'ArrowLeft') { e.preventDefault(); prev(); }
  }

  function start() {
    steps = stepsForPage();
    if (!steps.length) return;
    dismissOffer();
    lastFocus = document.activeElement;
    index = 0;
    build();
    document.addEventListener('keydown', onKey, true);
    window.addEventListener('resize', place);
    window.addEventListener('scroll', place, true);
    render();
  }

  function end() {
    storeSet(STORE_PREFIX + page, '1');
    if (includesMenu) storeSet(MENU_SEEN_KEY, '1');
    document.removeEventListener('keydown', onKey, true);
    window.removeEventListener('resize', place);
    window.removeEventListener('scroll', place, true);
    [overlay, spot, card].forEach(function (n) { if (n) n.remove(); });
    overlay = spot = card = current = null;
    if (lastFocus && lastFocus.focus) lastFocus.focus();
  }
  window.cmsStartTour = start;

  // ---------------------------------------------------------------- การ์ดชวนดูทัวร์ครั้งแรก
  var offer = null;
  function dismissOffer() {
    if (offer) { offer.remove(); offer = null; }
  }

  function showOffer() {
    if (overlay) return;   // ทัวร์เปิดอยู่แล้ว (เช่นกดปุ่มก่อนการ์ดชวนโผล่) ไม่ต้องชวนซ้อน
    offer = el('div', 'print:hidden fixed bottom-4 left-4 z-[60] w-[min(20rem,calc(100vw-2rem))] rounded-2xl border border-brand-100 bg-white p-4 shadow-xl transition duration-300 translate-y-3 opacity-0');
    offer.setAttribute('role', 'status');
    offer.setAttribute('data-tour-offer', ''); // base.html ซ่อนไว้ระหว่างเปิดลิ้นชักเมนูบนมือถือ ไม่ให้ทับเมนู
    offer.innerHTML =
      '<div class="flex items-end gap-3">' +
        (window.cmsGuideMascot
          ? '<span class="-my-1 -mt-12 shrink-0">' + window.cmsGuideMascot('wave', 'h-[5.5rem] w-16') + '</span>'
          : '<span class="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-brand-50 text-lg" aria-hidden="true">👋</span>') +
        '<div class="min-w-0">' +
          '<p class="text-sm font-semibold text-gray-900">เข้าหน้านี้ครั้งแรก?</p>' +
          '<p class="mt-0.5 text-xs leading-5 text-gray-500">ให้ระบบพาชมจุดสำคัญของหน้านี้ ใช้เวลาไม่ถึงนาที</p>' +
          '<div class="mt-3 flex gap-2">' +
            '<button type="button" data-offer-start class="rounded-lg bg-brand-500 px-3 py-1.5 text-xs font-semibold text-white hover:bg-brand-600">เริ่มทัวร์</button>' +
            '<button type="button" data-offer-skip class="rounded-lg px-3 py-1.5 text-xs font-medium text-gray-500 hover:bg-gray-50">ไม่ต้อง</button>' +
          '</div>' +
        '</div>' +
      '</div>';
    document.body.appendChild(offer);
    offer.querySelector('[data-offer-start]').addEventListener('click', start);
    offer.querySelector('[data-offer-skip]').addEventListener('click', function () {
      storeSet(STORE_PREFIX + page, '1');
      dismissOffer();
    });
    requestAnimationFrame(function () {
      if (offer) offer.classList.remove('translate-y-3', 'opacity-0');
    });
  }

  // ---------------------------------------------------------------- init
  function init() {
    if (!TOURS[page] || !stepsForPage().length) return;
    var button = document.getElementById('tourStart');
    if (button) {
      // ต้องเอา class hidden ออกด้วย -- attribute hidden อย่างเดียวแพ้ class inline-flex ของ Tailwind
      button.hidden = false;
      button.classList.remove('hidden');
      button.addEventListener('click', start);
    }
    var params = new URLSearchParams(window.location.search);
    if (isDemo()) {
      setTimeout(start, 400);   // โหมดสาธิตมีไว้ให้ทัวร์พาเดิน เปิดเองทุกหน้า
    } else if (params.get('tour') === '1') {
      setTimeout(start, 300);
    } else if (!storeGet(STORE_PREFIX + page)) {
      setTimeout(showOffer, 1200);
    }
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
