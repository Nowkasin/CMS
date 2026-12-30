# meters/views/download.py
import datetime
import io
from urllib.parse import quote

from django.http import HttpResponse
from django.shortcuts import render, redirect

from .. import services
from ..permissions import owner_scope
from ..scan_guard import limit_downloads
from ..utils import THAI_MONTHS, THAI_MONTHS_SHORT, current_year_be, safe_int, year_options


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


def _fill_before_from_previous(rows, all_rows, year_be, month):
    """
    รอบที่ยังไม่มีเลขอ่านเลย: เติมเลขก่อนด้วยเลขหลังของรอบล่าสุดก่อนหน้า (ผู้ใช้สั่ง 2026-12-25)
    ให้กรอกแค่เลขหลังในไฟล์ (all_rows = ก่อนตัดแถวซ้ำ เลขอาจอยู่ที่ Meter_id ของแถวที่ถูกตัด)
    รอบที่มีเลขแล้วแม้ข้างเดียวไม่แตะ จะได้ไม่ทับค่าที่ผู้ใช้บันทึก
    """
    empty = [r for r in rows
             if r.get('Contract_read_number_before') is None and r.get('Contract_read_number_after') is None]
    if not empty:
        return
    keys = {services.same_meter_key(r) for r in empty}
    meters = {}      # Meter_id -> คีย์ทุกสัญญาที่ใช้เครื่องนี้
    for r in all_rows:
        if services.same_meter_key(r) in keys:
            meters.setdefault(int(r['Meter_id']), set()).add(services.same_meter_key(r))
    history = services.fetch_reading_history(list(meters), year_be, month, periods=1)
    latest = {}   # คีย์มิเตอร์ -> (ปี, เดือน, เลขหลัง) ของรอบล่าสุดที่มีเลขหลัง
    for meter_id, info in history.items():
        if info['last_after'] is not None:
            last_month, last_year = info['last_period']
            for key in meters[meter_id]:
                latest[key] = max(latest.get(key, (0, 0, 0)), (last_year, last_month, info['last_after']))
    # เปลี่ยนผู้เช่ากลางรอบ: ผู้เช่าใหม่เริ่มต่อจากเลขหลังของสัญญาก่อนหน้าในรอบเดียวกัน
    for r in all_rows:
        after = r.get('Contract_read_number_after')
        if after is not None:
            for key in keys:
                if key[1:] == services.same_meter_key(r)[1:] and r['Contract_id'] < key[0]:
                    latest[key] = max(latest.get(key, (0, 0, 0)), (year_be, month, after))
    for r in empty:
        if services.same_meter_key(r) in latest:
            r['Contract_read_number_before'] = latest[services.same_meter_key(r)][2]


def _prepare_rows(meter_type_cd, year_be, month, owner_units=None):
    """
    ดึงข้อมูล -> ตัดแถวซ้ำ -> ใส่ _slot และ _seq ให้ "ทั้งชุด" ก่อนจะมีการกรองตามที่ผู้ใช้เลือก

    ต้องคำนวณก่อนกรองเสมอ ทั้งสองค่าเป็นของตำแหน่งในชุดเต็ม:
      - _slot ใช้ประกอบ row_key ที่หน้าจอกับตอน export ต้องได้ค่าเดียวกัน
      - _seq คือลำดับมิเตอร์ WW_seq/EE_seq ต่อสัญญา (สมมติฐานชั่วคราว ดูคอมเมนต์ใน services/download.py)
        เดิมนับหลังกรอง ถ้าติ๊กเลือกเฉพาะมิเตอร์ตัวที่ 2 ของสัญญา มันจะกลายเป็น seq = 1 ในไฟล์
    """
    all_rows = services.fetch_contracts_for_download(meter_type_cd, year_be, month)
    rows = _dedupe_meter_rows(all_rows)
    # เฉพาะมิเตอร์ของหน่วยงานผู้ใช้ (permissions.owner_scope) -- กรองก่อนนับ _seq ไฟล์แต่ละฝ่ายจึงเริ่มที่ 1
    if owner_units is not None:
        rows = [r for r in rows if services.owner_unit_of(r.get('Owner_unit')) in owner_units]
    _fill_before_from_previous(rows, all_rows, year_be, month)
    slot_counters = {}
    seq_counters = {}
    for r in rows:
        slot_key = (r['Contract_id'], r['SubArea_id'])
        slot_counters[slot_key] = slot_counters.get(slot_key, 0) + 1
        r['_slot'] = slot_counters[slot_key]
        seq_counters[r['Contract_id']] = seq_counters.get(r['Contract_id'], 0) + 1
        r['_seq'] = seq_counters[r['Contract_id']]
    return rows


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
        rows = services.merge_water_electric(_prepare_rows(9, year_be, month, scope), _prepare_rows(8, year_be, month, scope))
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


@limit_downloads
def download_excel(request):
    """
    สร้างไฟล์ Excel จากแถวที่ผู้ใช้ติ๊กเลือกในหน้าเว็บเท่านั้น (POST) -- query ข้อมูลเต็มใหม่อีกรอบ
    ด้วย month/year เดิม แล้วกรองเอาเฉพาะแถวที่ key รวม (Contract_id|SubArea_id|slot) ตรงกับที่ติ๊กมา
    (ไม่เชื่อข้อมูลที่ POST มาตรงๆ เพราะ client ส่งอะไรมาก็ได้ -- query ใหม่จาก DB เสมอ ปลอดภัยกว่า)

    หน้าจอเลือกข้อมูลรวมน้ำ+ไฟเป็นแถวเดียว แต่ไฟล์ Excel ที่ export ออกมาแยกชีทน้ำ/ไฟ
    เพราะโครงสร้างคอลัมน์ตั้งต้นของแต่ละประเภทไม่เหมือนกัน และมีชีทคำนวณรวมไฟ+น้ำต่อท้าย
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
    water_rows = [r for r in _prepare_rows(9, year_be, month, scope) if services.combined_key(r) in selected_keys]
    electric_rows = [r for r in _prepare_rows(8, year_be, month, scope) if services.combined_key(r) in selected_keys]

    # ติ๊กมาแต่ไม่ตรงกับรายการไหนเลย (เช่น หน้าค้างจากเวอร์ชันก่อนที่ key ยังไม่มี slot
    # หรือข้อมูลเปลี่ยนไประหว่างนั้น) -- บอกผู้ใช้ให้ค้นหาใหม่ ไม่ส่งไฟล์ที่มีแต่หัวตาราง
    if not water_rows and not electric_rows:
        return _form_with_errors(
            request, month, year_be,
            ['ไม่พบรายการที่เลือกในรอบบิลนี้ -- ข้อมูลอาจเปลี่ยนไปแล้ว ตารางด้านล่างเป็นข้อมูลล่าสุด กรุณาเลือกอีกครั้ง'],
        )

    wb = services.build_download_workbook(water_rows, electric_rows, year_be, month)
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