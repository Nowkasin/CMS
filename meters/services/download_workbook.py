"""ไฟล์ Excel ของเมนูดาวน์โหลด: หัวคอลัมน์ การจับคู่แถวน้ำ+ไฟ และการเขียนชีทน้ำ/ไฟ/คำนวณ (รับแถวที่ view เตรียมแล้ว ไม่ query เอง)"""
from decimal import Decimal

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from ..utils import THAI_MONTHS, THAI_MONTHS_SHORT, period_label, thai_date
from .billing import ct_loss_columns, doc_type_of, effective_unit_price

WATER_HEADERS = [
    'ปีที่สร้างสัญญา', 'รหัสลูกหนี้', 'ชื่อลูกหนี้', 'เลข13หลัก', 'เลขที่สัญญา', 'รหัสสัญญา',
    'ลำดับพื้นที่ย่อย', 'สถานที่ตั้ง', 'Area_id', 'พื้นที่ตามที่ตั้งพื้นที่เช่า', 'SubArea_id',
    'พื้นที่ย่อยตามที่ตั้งพื้นที่เช่า', 'สถานะสัญญา',
    'ยืนยันพื้นที่ที่คิดค่าน้ำ โดยใส่ 1 = มี, 0 = ไม่มี', 'ประเภทค่าใช้จ่าย',
    'ลำดับมิเตอร์WW_seq หากมี > 1เลข ให้ใส่เลขลำดับ เช่น 1, 2, 3…', 'เลขประจำเครื่องวัดน้ำประปา',
    'เลขที่อ่านครั้งหลัง', 'เลขที่อ่านครั้งก่อน', 'วันที่อ่านเลขมิเตอร์น้ำ', 'จำนวนเงินที่ต้องชำระ',
    'Document Date', 'Posting Date',
    'Document Type ส่วนพัฒนากายภาพ = DR, ส่วนพัฒนาความยั่งยืน = 61',
    'Base Line Date', 'วันที่ Upload ข้อมูล', 'ผู้Uploadข้อมูล', 'หมายเหตุ',
]

ELECTRIC_HEADERS = [
    'ปีที่สร้างสัญญา', 'รหัสลูกหนี้', 'ชื่อลูกหนี้', 'เลข13หลัก', 'เลขที่สัญญา', 'รหัสสัญญา',
    'ลำดับพื้นที่ย่อย', 'Location_id', 'สถานที่ตั้ง', 'Area_id',
    'พื้นที่ตามที่ตั้งพื้นที่เช่า', 'SubArea_id', 'พื้นที่ย่อยตามที่ตั้งพื้นที่เช่า', 'สถานะสัญญา',
    'ยืนยันพื้นที่ที่คิดค่าไฟ โดยใส่ 1 = มี, 0 = ไม่มี', 'ประเภทค่าใช้จ่าย',
    'ลำดับมิเตอร์EE_seq หากมี > 1เลข ให้ใส่เลขลำดับ เช่น 1, 2, 3…', 'เลขประจำเครื่องวัดไฟฟ้า',
    'กรอกระบบไฟฟ้า 2 ประเภท คือ ระบบไฟฟ้า 1 เฟส, ระบบไฟฟ้า 3 เฟส',
    # แสดงให้ตรวจยอดเท่านั้น หน้านำเข้าไม่อ่าน (แก้ได้ที่ทะเบียนมิเตอร์) -- ห้ามมีคำที่เป็นคีย์ใน excel_import.COL_KEYS
    'อัตรา CT (แสดงเท่านั้น)', 'ตัวคูณ CT (แสดงเท่านั้น)', 'ค่าสูญเสีย % (แสดงเท่านั้น)',
    'เลขที่อ่านครั้งหลัง', 'เลขที่อ่านครั้งก่อน', 'วันที่อ่านเลขมิเตอร์ไฟฟ้า', 'จำนวนเงินที่ต้องชำระ',
    'Document Date', 'Posting Date',
    'Document Type ส่วนพัฒนากายภาพ = DR, ส่วนพัฒนาความยั่งยืน = 61',
    'Base Line Date', 'วันที่ Upload ข้อมูล', 'ผู้Uploadข้อมูล', 'หมายเหตุ',
]


def combined_key(r):
    """
    key รวมสำหรับ merge แถวน้ำ+ไฟที่เป็นสัญญา/พื้นที่ย่อยเดียวกันให้อยู่แถวเดียวกันในหน้าจอ
    Contract_id + SubArea_id + _slot (ไม่รวม Meter_id เพราะต้องการรวมน้ำ+ไฟของพื้นที่ย่อย
    เดียวกันเข้าด้วยกัน ไม่ใช่แยกตามมิเตอร์เหมือน row_key เดิม)

    _slot คือ "มิเตอร์ตัวที่ n ของประเภทนั้นในสัญญา+พื้นที่ย่อยนี้" (นับจาก 1 ตามลำดับที่ query คืนมา
    ซึ่งเรียงด้วย Meter_id) -- เดิม key ไม่มี slot พื้นที่ที่มีมิเตอร์น้ำ/ไฟประเภทเดียวกันหลายตัว
    (เช่น A10 มีน้ำ 1014 กับ 1038) จะถูกรวมเป็นแถวเดียวแล้วตัวหลังเขียนทับตัวแรกบนหน้าจอ ทั้งที่ตอน
    export ไฟล์ออกครบทุกตัว ตอนนี้ตัวที่ n ของน้ำจับคู่กับตัวที่ n ของไฟ และมิเตอร์ที่เกินมา
    ได้แถวของตัวเอง ทุกตัวจึงเห็นและเลือกได้
    """
    return f"{r['Contract_id']}|{r['SubArea_id']}|{r['_slot']}"


def merge_water_electric(water_rows, electric_rows):
    """
    รวมแถวน้ำ+ไฟที่เป็นสัญญา/พื้นที่ย่อย/slot เดียวกันเข้าด้วยกัน เพื่อโชว์เป็นแถวเดียวในหน้าจอเลือก
    (เหมือนการ์ดรวมน้ำ-ไฟใน edit_meter.html) -- แต่ตอน export Excel ยังคงแยก 2 ชีทเหมือนเดิม
    """
    combined = {}

    for kind, rows in (('water', water_rows), ('electric', electric_rows)):
        for r in rows:
            key = combined_key(r)
            entry = combined.setdefault(key, {
                'row_key': key,
                'Contract_code': r.get('Contract_code'),
                'CompanyName': r.get('CompanyName'),
                'SubArea_id': r.get('SubArea_id'),
                'slot': r['_slot'],
                'water': None,
                'electric': None,
                # สัญญาที่ยกเลิกแล้วแต่ยังอยู่ในช่วงผ่อนผัน -- เทมเพลตใช้แสดงป้ายบอกเหตุผลที่ยังอยู่ในรายการ
                'in_grace': r.get('Last_installment_period') is not None,
                'grace_case': r.get('Termination_case'),
                'grace_notify_label': thai_date(r.get('Notify_date')),
                'grace_until_label': period_label(r.get('Last_installment_period')),
            })
            entry[kind] = r

    for entry in combined.values():
        entry['issues'] = _row_issues(entry)
        # ยอดรวมน้ำ+ไฟของแถว (มุมขวาบนของการ์ดมือถือ) -- None เมื่อข้อมูลยังไม่ครบ จะได้ไม่โชว์ยอดครึ่งเดียว
        amounts = [entry[k]['Contract_Installment_amt'] for k in ('water', 'electric') if entry[k]]
        entry['row_total'] = None if entry['issues'] else sum(amounts, Decimal('0'))

    return sorted(
        combined.values(),
        key=lambda x: (x['Contract_code'] or '', x['SubArea_id'] or '', x['slot']),
    )


def _row_issues(entry):
    """
    สิ่งที่ยังขาดของแถวรวมน้ำ+ไฟ -- หน้าจอติดป้ายเตือนและใช้กรอง "ยังไม่ครบ"
    ไม่ได้ห้ามดาวน์โหลด (ผู้ใช้อาจตั้งใจส่งออกไปกรอกต่อใน Excel) แต่กันการติ๊กส่งไปตั้งหนี้โดยไม่รู้ตัว
    เทียบ `is None` เพราะเลขอ่าน 0 หรือยอด 0 เป็นค่าที่ถูกต้องได้
    """
    issues = []
    for kind, label in (('water', 'น้ำ'), ('electric', 'ไฟ')):
        r = entry.get(kind)
        if r is None:
            continue
        if r.get('Contract_read_number_before') is None or r.get('Contract_read_number_after') is None:
            issues.append(f'{label}ยังไม่มีเลขอ่าน')
        elif r.get('Contract_Installment_amt') is None:
            issues.append(f'{label}ยังไม่มียอดเงิน')
    return issues


def same_meter_key(r):
    # เครื่องเดียวกันลงทะเบียนซ้ำได้หลาย Meter_id (เช่น A1 ไฟ 9416236) จึงเทียบเลขเครื่อง ไม่มีเลขใช้ Meter_id
    return r['Contract_id'], r['SubArea_id'], r['Meter_no'] or r['Meter_id']


def _append_row(ws, values):
    """
    เขียนแถวลงชีท โดยกันข้อความที่ขึ้นต้นด้วย '=' ไม่ให้ openpyxl ตีเป็นสูตร (เช่นชื่อลูกหนี้หรือ
    รหัสที่มาจากข้อมูลภายนอก) -- ถ้าเป็นสูตร Excel จะคำนวณตอนเปิดไฟล์แทนที่จะแสดงข้อความตามที่เก็บไว้
    """
    ws.append(values)
    for cell in ws[ws.max_row]:
        if cell.data_type == 'f':
            cell.data_type = 's'


def _write_water_sheet(ws, rows):
    ws.append(WATER_HEADERS)
    for cell in ws[1]:
        cell.font = Font(bold=True)

    for r in rows:
        _append_row(ws, [
            r['Contract_year'], r['Customer_id'], r['CompanyName'], r['TaxNumber'],
            r['Contract_id'], r['Contract_code'], r['Contract_Location_seq'], r['Location_name'],
            r['Area_id'], r['Area_name'], r['SubArea_id'], r['Contract_area_desc'],
            r['Status_contract_Desc'], 1, 'ค่าน้ำประปา', r['_seq'], r['Meter_no'],
            r['Contract_read_number_after'], r['Contract_read_number_before'],
            r['Contract_effective_date'], r['Contract_Installment_amt'],
            None, None, r.get('Rd_doc_type') or doc_type_of(r.get('Owner_unit')), r['Contract_duedate'], None, None, None,
        ])


def _write_electric_sheet(ws, rows):
    ws.append(ELECTRIC_HEADERS)
    for cell in ws[1]:
        cell.font = Font(bold=True)

    for r in rows:
        _append_row(ws, [
            r['Contract_year'], r['Customer_id'], r['CompanyName'], r['TaxNumber'],
            r['Contract_id'], r['Contract_code'], r['Contract_Location_seq'], r['Location_id'],
            r['Location_name'], r['Area_id'], r['Area_name'], r['SubArea_id'],
            r['Contract_area_desc'], r['Status_contract_Desc'], 1, 'ค่าไฟฟ้า', r['_seq'],
            r['Meter_no'], r['Phase_type'], *ct_loss_columns(r), r['Contract_read_number_after'],
            r['Contract_read_number_before'], r['Contract_effective_date'],
            r['Contract_Installment_amt'], None, None, r.get('Rd_doc_type') or doc_type_of(r.get('Owner_unit')),
            r['Contract_duedate'],
            None, None, None,
        ])


def _calc_rows(rows):
    """
    แถวสำหรับชีทคำนวณ พร้อม _row = แถวของมันในชีทน้ำ/ไฟ
    เครื่องที่ลงทะเบียนซ้ำ (เช่น A1 ไฟ 9416236) ตัดตัวที่ไม่มีเลขหลังเมื่ออีกตัวมี แล้วนับ _slot ใหม่
    ไม่อย่างนั้นตัวว่างจะจับคู่กับน้ำแทนตัวที่มีเลข ร้านเดียวกลายเป็น 2 แถว
    """
    read = {same_meter_key(r) for r in rows if r['Contract_read_number_after'] is not None}
    slots, result = {}, []
    for i, r in enumerate(rows, start=2):
        if r['Contract_read_number_after'] is None and same_meter_key(r) in read:
            continue
        key = (r['Contract_id'], r['SubArea_id'])
        slots[key] = slots.get(key, 0) + 1
        result.append({**r, '_slot': slots[key], '_row': i})
    return result


def _write_calc_sheet(ws, water_rows, electric_rows, water_title, electric_title, period_name):
    """
    ชีท "คำนวณค่าไฟ+น้ำ" ตามไฟล์ที่เจ้าหน้าที่ใช้คิดเงินเดิม (ผู้ใช้สั่ง 2026-12-25): ร้านละแถว ไฟ+น้ำ หน่วย ยอด และผลรวม
    เลขอ่านเป็นสูตรดึงจากชีทน้ำ/ไฟ กรอกเลขหลังที่ชีทนั้นที่เดียวแล้วยอดคิดให้ -- หน้านำเข้าไม่อ่านชีทนี้
    (ชื่อชีทต้องไม่ขึ้นต้นด้วย "สัญญาปี") สูตรต้องตรงกับ billing.compute_reading รวมค่าสูญเสียและ CT
    """
    ws.append([f'มหาวิทยาลัยศรีนครินทรวิโรฒ รายละเอียดค่าไฟฟ้า ค่าน้ำประปา ของร้านค้าผู้ประกอบการ ประจำเดือน {period_name}'])
    ws.append(['เลขที่/รหัสผู้ใช้', 'ชื่อผู้ประกอบกิจการ', 'สถานที่ตั้ง', 'เลขมิเตอร์ไฟฟ้า', None, 'เลขมิเตอร์น้ำประปา', None,
               'จำนวนหน่วย', None, 'จำนวนเงิน (บาท)', None, 'รวมทั้งสิ้น', 'หมายเหตุ'])
    ws.append([None, None, None, 'ก่อน', 'หลัง', 'ก่อน', 'หลัง', 'ไฟฟ้า', 'น้ำประปา', 'ไฟฟ้า', 'น้ำประปา', None, None])
    for area in ('A1:M1', 'A2:A3', 'B2:B3', 'C2:C3', 'D2:E2', 'F2:G2', 'H2:I2', 'J2:K2', 'L2:L3', 'M2:M3'):
        ws.merge_cells(area)

    # (ประเภท, รหัสมิเตอร์, ชีทต้นทาง, หัวคอลัมน์ของชีทนั้น, คอลัมน์ก่อน, หลัง, หน่วย, ยอด)
    kinds = (('electric', 8, electric_title, ELECTRIC_HEADERS, 'D', 'E', 'H', 'J'),
             ('water', 9, water_title, WATER_HEADERS, 'F', 'G', 'I', 'K'))
    for n, entry in enumerate(merge_water_electric(_calc_rows(water_rows), _calc_rows(electric_rows)), start=4):
        info = entry['electric'] or entry['water']
        _append_row(ws, [
            '/'.join(str(v) for v in (info['SubArea_id'], info['Customer_id']) if v), info['CompanyName'],
            info['Contract_area_desc'] or info['Area_name'],
        ])
        notes = []
        for kind, type_cd, title, headers, before, after, units, amount in kinds:
            r = entry[kind]
            if r is None:
                continue
            for col, header in ((before, 'เลขที่อ่านครั้งก่อน'), (after, 'เลขที่อ่านครั้งหลัง')):
                ref = f"'{title}'!{get_column_letter(headers.index(header) + 1)}{r['_row']}"
                ws[f'{col}{n}'] = f'=IF({ref}="","",{ref})'
            used = f'{after}{n}-{before}{n}'
            if type_cd == 8:
                ratio, multiplier, loss = ct_loss_columns(r)
                if loss:
                    used = f'{used}+ROUND(({used})*{loss}/100,2)'
                    notes.append(f'ค่าสูญเสีย {loss.normalize():f}%')
                if multiplier != 1:
                    used = f'ROUND(({used})*{multiplier},2)'
                    notes.append(f'CT ×{multiplier.normalize():f}' + (f' ({ratio})' if '/' in ratio else ''))
            price = effective_unit_price(
                type_cd, r['Rd_unit_price'] if r.get('Rd_unit_price') is not None else r.get('Unit_price'))
            ws[f'{units}{n}'] = (f'=IF(COUNT({before}{n}:{after}{n})<2,"",'
                                 f'IF({after}{n}<{before}{n},"ตรวจเลข",{used}))')
            ws[f'{amount}{n}'] = f'=IF(ISNUMBER({units}{n}),ROUND({units}{n}*{price},2),"")'
        ws[f'L{n}'] = f'=IF(COUNT(J{n}:K{n})=0,"",SUM(J{n}:K{n}))'
        ws[f'M{n}'] = ', '.join(notes) or None

    last, total = ws.max_row, ws.max_row + 1
    ws[f'A{total}'] = 'รวม'
    ws.merge_cells(f'A{total}:G{total}')
    for col in 'HIJKL':
        ws[f'{col}{total}'] = f'=SUM({col}4:{col}{last})'
    _style_calc_sheet(ws, total)


def _style_calc_sheet(ws, total):
    """ฟอนต์ เส้นตาราง ความกว้าง และหน้าพิมพ์ A4 แนวนอนของชีทคำนวณ (total = แถวผลรวม)"""
    font, thin = 'TH SarabunPSK', Side(style='thin')
    box = Border(left=thin, right=thin, top=thin, bottom=thin)
    head_fill = PatternFill('solid', fgColor='D1F5E6')
    for row in ws.iter_rows(min_row=1, max_row=total, max_col=13):
        for cell in row:
            head = cell.row in (2, 3)
            cell.font = Font(name=font, size=18 if cell.row == 1 else 14, bold=head or cell.row in (1, total))
            cell.alignment = Alignment(horizontal='left' if cell.column in (2, 3, 13) and not head and cell.row > 1 else 'center',
                                       vertical='center', wrap_text=head,
                                       shrink_to_fit=not head and cell.row > 1)
            if cell.row > 1:
                cell.border = box
            if head:
                cell.fill = head_fill
            elif cell.column in (10, 11, 12):
                cell.number_format = '#,##0.00'
            elif cell.column in (8, 9):
                cell.number_format = 'General'
    for col, width in zip('ABCDEFGHIJKLM', (20, 34, 34, 11, 11, 11, 11, 12, 12, 15, 15, 16, 26)):
        ws.column_dimensions[col].width = width
    ws.freeze_panes = 'D4'
    ws.print_title_rows = '1:3'
    ws.page_setup.orientation, ws.page_setup.paperSize = 'landscape', ws.PAPERSIZE_A4
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True


def build_download_workbook(water_rows, electric_rows, year_be, month):
    """ชีทน้ำ ชีทไฟฟ้า (หน้านำเข้าอ่านสองชีทนี้) และชีทคำนวณรวมต่อท้าย"""
    wb = Workbook()
    ws1 = wb.active
    month_short = THAI_MONTHS_SHORT[month - 1]
    ws1.title = f"สัญญาปี{year_be}_น้ำประปา_{month_short}"[:31]
    _write_water_sheet(ws1, water_rows)

    ws2 = wb.create_sheet(title=f"สัญญาปี{year_be}_ไฟฟ้า_{month_short}"[:31])
    _write_electric_sheet(ws2, electric_rows)

    # บอกเดือนที่หัวคอลัมน์แบบไฟล์ต้นแบบเดิม ("เลขที่อ่านครั้งหลัง ตย. พ.ค.69") -- หน้านำเข้าหาหัวแบบ "มีคำนี้" จึงอ่านได้
    for ws in (ws1, ws2):
        for cell in ws[1]:
            if cell.value == 'เลขที่อ่านครั้งหลัง':
                cell.value = f'{cell.value} {month_short} {year_be}'

    _write_calc_sheet(wb.create_sheet(title='คำนวณค่าไฟ+น้ำ'), water_rows, electric_rows,
                      ws1.title, ws2.title, f'{THAI_MONTHS[month - 1]} {year_be}')
    return wb
