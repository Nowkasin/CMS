# meters/views/download.py
import datetime
import io
from decimal import Decimal
from urllib.parse import quote

from django.http import HttpResponse
from django.shortcuts import render, redirect
from openpyxl import Workbook
from openpyxl.styles import Font

from .. import services
from ..permissions import owner_scope
from ..utils import THAI_MONTHS, THAI_MONTHS_SHORT, current_year_be, period_label, safe_int, thai_date, year_options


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


def _combined_key(r):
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


def _merge_water_electric(water_rows, electric_rows):
    """
    รวมแถวน้ำ+ไฟที่เป็นสัญญา/พื้นที่ย่อย/slot เดียวกันเข้าด้วยกัน เพื่อโชว์เป็นแถวเดียวในหน้าจอเลือก
    (เหมือนการ์ดรวมน้ำ-ไฟใน edit_meter.html) -- แต่ตอน export Excel ยังคงแยก 2 ชีทเหมือนเดิม
    """
    combined = {}

    for kind, rows in (('water', water_rows), ('electric', electric_rows)):
        for r in rows:
            key = _combined_key(r)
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


def _dedupe_meter_rows(rows):
    """
    ตัดแถวซ้ำก่อนเขียนลง Excel -- query จาก services.fetch_contracts_for_download บางครั้งคืน
    แถวซ้ำสำหรับมิเตอร์เดียวกัน (ข้อมูลที่จะแสดงในไฟล์เหมือนกันทุกอย่าง) เข้าใจว่าเกิดจาก JOIN
    ตารางงวดเดิม (Contract_Installment_tr_dt) ที่ผูกด้วยสัญญา+ประเภทค่าใช้จ่าย+เดือน ไม่ผูกกับมิเตอร์
    จึง fan-out ซ้ำ ควรตามไปแก้ที่ต้นตอใน SQL query ด้วย

    ตั้งใจ dedupe ด้วยค่าที่ "แสดงผลจริง" ในไฟล์ (Meter_no ที่โชว์ + เลขอ่าน/จำนวนเงิน) แทนที่จะ
    ใช้ Meter_id ภายใน เพราะพบว่าบางครั้งแถวซ้ำมี Meter_id คนละค่ากัน (2 เรคคอร์ดในฐานข้อมูลที่ชี้
    ไปมิเตอร์คนละตัวแต่ Meter_no ที่แสดงเหมือนกัน) -- dedupe แบบเดิมที่ใช้ Meter_id จึงจับไม่ได้
    """
    seen = set()
    result = []
    for r in rows:
        key = (
            r['Contract_id'],
            r['SubArea_id'],
            r.get('Meter_no'),
            r.get('Contract_read_number_before'),
            r.get('Contract_read_number_after'),
            r.get('Contract_effective_date'),
            r.get('Contract_Installment_amt'),
        )
        if key in seen:
            continue
        seen.add(key)
        result.append(r)
    return result


def _prepare_rows(meter_type_cd, year_be, month, owner_units=None):
    """
    ดึงข้อมูล -> ตัดแถวซ้ำ -> ใส่ _slot และ _seq ให้ "ทั้งชุด" ก่อนจะมีการกรองตามที่ผู้ใช้เลือก

    ต้องคำนวณก่อนกรองเสมอ ทั้งสองค่าเป็นของตำแหน่งในชุดเต็ม:
      - _slot ใช้ประกอบ row_key ที่หน้าจอกับตอน export ต้องได้ค่าเดียวกัน
      - _seq คือลำดับมิเตอร์ WW_seq/EE_seq ต่อสัญญา (สมมติฐานชั่วคราว ดูคอมเมนต์ใน services/download.py)
        เดิมนับหลังกรอง ถ้าติ๊กเลือกเฉพาะมิเตอร์ตัวที่ 2 ของสัญญา มันจะกลายเป็น seq = 1 ในไฟล์
    """
    rows = _dedupe_meter_rows(services.fetch_contracts_for_download(meter_type_cd, year_be, month))
    # เฉพาะมิเตอร์ของหน่วยงานผู้ใช้ (permissions.owner_scope) -- กรองก่อนนับ _seq ไฟล์แต่ละฝ่ายจึงเริ่มที่ 1
    if owner_units is not None:
        rows = [r for r in rows if services.owner_unit_of(r.get('Owner_unit')) in owner_units]
    slot_counters = {}
    seq_counters = {}
    for r in rows:
        slot_key = (r['Contract_id'], r['SubArea_id'])
        slot_counters[slot_key] = slot_counters.get(slot_key, 0) + 1
        r['_slot'] = slot_counters[slot_key]
        seq_counters[r['Contract_id']] = seq_counters.get(r['Contract_id'], 0) + 1
        r['_seq'] = seq_counters[r['Contract_id']]
    return rows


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
            None, None, r.get('Rd_doc_type') or services.doc_type_of(r.get('Owner_unit')), r['Contract_duedate'], None, None, None,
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
            r['Meter_no'], r['Phase_type'], *services.ct_loss_columns(r), r['Contract_read_number_after'],
            r['Contract_read_number_before'], r['Contract_effective_date'],
            r['Contract_Installment_amt'], None, None, r.get('Rd_doc_type') or services.doc_type_of(r.get('Owner_unit')),
            r['Contract_duedate'],
            None, None, None,
        ])


def _render_form(request, month, year_be, period_errors, load_rows):
    """
    แสดงหน้าเลือกรายการ -- load_rows=False เมื่อรอบบิลที่ส่งมาไม่ถูกต้อง ไม่ query ข้อมูลเลย
    เพราะไม่ควรโชว์ตารางของรอบบิลอื่นให้ผู้ใช้ติ๊กแล้วดาวน์โหลดไป ทั้งที่เขาคิดว่าเป็นรอบที่ตัวเองเลือก
    """
    # ปุ่ม ‹ › ข้ามปีให้เอง (ม.ค. กด ‹ ไป ธ.ค. ปีก่อน) -- งานส่วนใหญ่ดูเดือนนี้กับเดือนก่อน
    prev_year, prev_month = (year_be - 1, 12) if month == 1 else (year_be, month - 1)
    next_year, next_month = (year_be + 1, 1) if month == 12 else (year_be, month + 1)
    context = {
        'thai_months': THAI_MONTHS,
        'month_choices': [(i + 1, short, THAI_MONTHS[i]) for i, short in enumerate(THAI_MONTHS_SHORT)],
        'billing_month': month,
        'billing_month_name': THAI_MONTHS[month - 1],
        'billing_month_short': THAI_MONTHS_SHORT[month - 1],
        'prev_period': {'year': prev_year, 'month': prev_month,
                        'label': f'{THAI_MONTHS[prev_month - 1]} {prev_year}'},
        'next_period': {'year': next_year, 'month': next_month,
                        'label': f'{THAI_MONTHS[next_month - 1]} {next_year}'},
        'billing_year': year_be,
        'year_options': year_options(),
        'searched': False,
        'period_errors': period_errors,
    }
    if load_rows:
        scope = owner_scope(request.session)
        rows = _merge_water_electric(_prepare_rows(9, year_be, month, scope), _prepare_rows(8, year_be, month, scope))
        incomplete = sum(1 for r in rows if r['issues'])
        grace = sum(1 for r in rows if r['in_grace'])
        # (key, ป้าย, จำนวนเริ่มต้น, โทนสีตอนกด) -- key ต้องตรงกับ matches() ใน download_form.js
        # ตัวเลขถูก JS นับใหม่ตามคำค้น "เลือกแล้ว" ไว้ตรวจทวนแถวที่ติ๊กก่อนกดดาวน์โหลด
        chips = [('all', 'ทั้งหมด', len(rows), 'brand'),
                 ('complete', 'ข้อมูลครบ', len(rows) - incomplete, 'brand'),
                 ('incomplete', 'ยังไม่ครบ', incomplete, 'amber')]
        if grace:
            chips.append(('grace', 'ช่วงผ่อนผัน', grace, 'amber'))
        chips.append(('selected', 'เลือกแล้ว', 0, 'brand'))
        context.update({
            'filter_chips': chips,
            'searched': True,
            'combined_rows': rows,
            'complete_count': len(rows) - incomplete,
            'incomplete_count': incomplete,
            'grace_count': sum(1 for r in rows if r['in_grace']),
        })
    return render(request, 'meters/download_form.html', context)


def download_form(request):
    """
    หน้าเลือกรอบบิล + ติ๊กรายการ -- เปิดหน้ามาจะโหลดรอบบิลเดือนปัจจุบันทันที (เดิมต้องกด "ค้นหา" ก่อน)
    ?month=&year= มาจากแถบเดือน/ปีบนหน้า ตารางรวมน้ำ+ไฟต่อสัญญา/พื้นที่ย่อยเป็นแถวเดียว
    พร้อม checkbox ให้ติ๊กก่อนกดดาวน์โหลด (submit ไป download_excel แยกต่างหาก)
    """
    # ส่ง ?year=abc มาต้องแจ้ง ไม่ fallback เงียบๆ เป็นปีปัจจุบัน (ผู้ใช้จะได้ข้อมูลของรอบบิลที่ไม่ได้ขอ)
    # เทียบ `is None` ไม่ใช้ `or` เพราะ 0 เป็น falsy จะถูกกลืนเป็น fallback เงียบๆ
    period_errors = []
    year_be = safe_int(request.GET.get('year'), 'ปี', period_errors, min_value=2400, max_value=2700)
    month = safe_int(request.GET.get('month'), 'เดือน', period_errors, min_value=1, max_value=12)
    return _render_form(
        request,
        month if month is not None else datetime.date.today().month,
        year_be if year_be is not None else current_year_be(),
        period_errors,
        load_rows=not period_errors,
    )


def _form_with_errors(request, month, year_be, errors):
    """
    กลับไปหน้าเลือกพร้อมข้อความ แทนที่จะส่งไฟล์เปล่า/ไฟล์ของรอบบิลที่ผู้ใช้ไม่ได้ขอ
    ถ้ารอบบิลถูกต้อง (เช่น แค่ไม่ได้ติ๊กอะไรมา) แสดงตารางของรอบนั้นต่อเลย ผู้ใช้ไม่ต้องเลือกเดือนใหม่
    """
    period_ok = month is not None and year_be is not None
    return _render_form(
        request,
        month if month is not None else datetime.date.today().month,
        year_be if year_be is not None else current_year_be(),
        errors,
        load_rows=period_ok,
    )


def download_excel(request):
    """
    สร้างไฟล์ Excel จากแถวที่ผู้ใช้ติ๊กเลือกในหน้าเว็บเท่านั้น (POST) -- query ข้อมูลเต็มใหม่อีกรอบ
    ด้วย month/year เดิม แล้วกรองเอาเฉพาะแถวที่ key รวม (Contract_id|SubArea_id|slot) ตรงกับที่ติ๊กมา
    (ไม่เชื่อข้อมูลที่ POST มาตรงๆ เพราะ client ส่งอะไรมาก็ได้ -- query ใหม่จาก DB เสมอ ปลอดภัยกว่า)

    หน้าจอเลือกข้อมูลรวมน้ำ+ไฟเป็นแถวเดียว แต่ไฟล์ Excel ที่ export ออกมายังคงแยก 2 ชีท
    (น้ำ/ไฟ) เหมือนเดิม เพราะโครงสร้างคอลัมน์ตั้งต้นของแต่ละประเภทไม่เหมือนกัน
    """
    # ต้องเป็น POST เท่านั้น -- เดิมเข้าด้วย GET ได้ แล้ว request.POST ว่าง ทำให้
    # selected_rows ว่าง ได้ไฟล์ Excel ที่มีแต่หัวตาราง ผู้ใช้เข้าใจว่า "ไม่มีข้อมูล"
    # ทั้งที่จริงคือเข้ามาผิดทาง จึงเด้งกลับไปหน้าเลือกรอบบิลแทน
    if request.method != 'POST':
        return redirect('download_form')

    period_errors = []
    year_be = safe_int(request.POST.get('year'), 'ปี', period_errors,
                        min_value=2400, max_value=2700)
    month = safe_int(request.POST.get('month'), 'เดือน', period_errors,
                      min_value=1, max_value=12)

    selected_keys = set(request.POST.getlist('selected_rows'))

    # รอบบิลเพี้ยนหรือไม่ได้ติ๊กอะไรมา -- กลับไปหน้าเลือกพร้อมข้อความ ดีกว่าส่งไฟล์เปล่า
    # หรือไฟล์ของรอบบิลที่ผู้ใช้ไม่ได้ขอ ให้ผู้ใช้เอาไปตั้งหนี้ต่อ
    if period_errors or not selected_keys:
        if not selected_keys:
            period_errors.append('ยังไม่ได้เลือกรายการที่ต้องการดาวน์โหลด -- กรุณาติ๊กอย่างน้อย 1 รายการ')
        return _form_with_errors(request, month, year_be, period_errors)

    scope = owner_scope(request.session)
    water_rows = [r for r in _prepare_rows(9, year_be, month, scope) if _combined_key(r) in selected_keys]
    electric_rows = [r for r in _prepare_rows(8, year_be, month, scope) if _combined_key(r) in selected_keys]

    # ติ๊กมาแต่ไม่ตรงกับรายการไหนเลย (เช่น หน้าค้างจากเวอร์ชันก่อนที่ key ยังไม่มี slot
    # หรือข้อมูลเปลี่ยนไประหว่างนั้น) -- บอกผู้ใช้ให้ค้นหาใหม่ ไม่ส่งไฟล์ที่มีแต่หัวตาราง
    if not water_rows and not electric_rows:
        return _form_with_errors(
            request, month, year_be,
            ['ไม่พบรายการที่เลือกในรอบบิลนี้ -- ข้อมูลอาจเปลี่ยนไปแล้ว ตารางด้านล่างเป็นข้อมูลล่าสุด กรุณาเลือกอีกครั้ง'],
        )

    wb = Workbook()
    ws1 = wb.active
    ws1.title = f"สัญญาปี{year_be}_น้ำประปา"[:31]
    _write_water_sheet(ws1, water_rows)

    ws2 = wb.create_sheet(title=f"สัญญาปี{year_be}_ไฟฟ้า"[:31])
    _write_electric_sheet(ws2, electric_rows)

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)

    filename = f"สัญญาน้ำ-ไฟ_{month:02d}-{year_be}.xlsx"
    # ชื่อไฟล์มีอักขระไทย -- HTTP header ต้องเป็น ASCII เท่านั้น ถ้าใส่ภาษาไทยดิบๆ ลงไป
    # เบราว์เซอร์บางตัว (เช่น Chrome) จะอ่าน header ไม่ออกแล้ว fallback ไปใช้ชื่อ default
    # ("ดาวน์โหลด.xlsx" ตาม locale) แทน จึงต้อง encode ตาม RFC 5987 (filename*=UTF-8''...)
    # ควบคู่กับ filename="..." แบบ ASCII fallback (เผื่อเบราว์เซอร์เก่าที่ไม่รองรับ filename*)
    ascii_fallback = f"download_{month:02d}-{year_be}.xlsx"
    encoded_filename = quote(filename)
    response = HttpResponse(
        buf.read(),
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )
    response['Content-Disposition'] = (
        f'attachment; filename="{ascii_fallback}"; '
        f"filename*=UTF-8''{encoded_filename}"
    )
    return response