# meters/views/dashboard.py
import datetime
import logging

from django.shortcuts import render, redirect
from django.urls import reverse

from .. import services
from ..permissions import owner_scope
from ..utils import THAI_MONTHS, THAI_MONTHS_SHORT, current_year_be, safe_int, year_options

logger = logging.getLogger(__name__)

def _meter_calc(meter, history):
    """
    ข้อมูลประกอบการคิดหน่วยของมิเตอร์ 1 ตัวบนหน้าแก้ไข (CT/ราคา + รอบก่อนหน้า)
    prev_after = เลขครั้งนี้ของรอบล่าสุดก่อนหน้า ใช้เติมช่อง "เลขอ่านก่อน" เมื่อรอบนี้ยังไม่มีแถว
    """
    if not meter:
        return None
    info = services.meter_billing_info(meter)
    past = history.get(int(meter['Meter_id']), {})
    last = past.get('last_period')
    info.update({
        'prev_after': past.get('last_after'),
        'prev_label': f"{THAI_MONTHS[last[0] - 1]} {last[1]}" if last else None,
        'avg_units': past.get('avg_units'),
    })
    return info


def _reading_inputs(prefix, meter, readings, history, posted):
    """
    ค่าที่จะแสดงในช่องเลขอ่านก่อน/หลัง
      - หน้าที่เด้งกลับจาก POST: คงค่าที่ผู้ใช้กรอก (เดิมหายไป ต้องกรอกใหม่)
      - รอบนี้มีแถวแล้ว: ค่าจากฐานข้อมูล
      - ยังไม่มี: เติมเลขอ่านก่อน = เลขครั้งนี้ของรอบก่อนหน้า (prefilled=True -> หน้าจอล็อกไว้ ปลดได้)
    """
    if not meter:
        return {'before': '', 'after': '', 'prefilled': False}
    current = readings.get(meter['Meter_id'])
    # ตั้งหนี้แล้ว = แสดงเลขจริงและล็อกช่องเสมอ แม้เด้งกลับจาก POST
    locked = bool(current and current.get('Contract_fi_doc'))
    if posted is not None and not locked:
        return {'before': posted.get(f'{prefix}_reading_before', '').strip(),
                'after': posted.get(f'{prefix}_reading_after', '').strip(),
                'prefilled': False}
    if current:
        return {'before': '' if current['Reading_before'] is None else current['Reading_before'],
                'after': '' if current['Reading_after'] is None else current['Reading_after'],
                'prefilled': False, 'locked': locked}
    prev = history.get(int(meter['Meter_id']), {}).get('last_after')
    return {'before': '' if prev is None else prev, 'after': '', 'prefilled': prev is not None}


def _place_label(area_name, subarea_name):
    """
    ชื่อพื้นที่บนหัวหน้า -- ชื่อพื้นที่ย่อยมักมีชื่ออาคารอยู่แล้ว เช่น
    Area "ภายในโรงอาหารโภชนาคารสีเขียว ชั้น 1" / SubArea "โรงอาหารโภชนาคารสีเขียว ชั้น 1 (ล็อคที่ 11)"
    ต่อกันตรงๆ ชื่อเดียวกันขึ้นสองรอบ จึงแสดงเฉพาะพื้นที่ย่อยเมื่อมีชื่ออาคารอยู่ในนั้นแล้ว
    """
    area = (area_name or '').strip()
    sub = (subarea_name or '').strip()
    core = area.removeprefix('ภายใน').strip()
    if sub and (not area or (core and core in sub)):
        return sub
    return ' · '.join(x for x in (area, sub) if x) or '—'


def _edit_meter_context(data, year_be, month, errors, warnings=None, posted=None, periods=()):
    """
    ประกอบ context ของหน้าแก้ไขมิเตอร์ -- แยกออกมาเป็นฟังก์ชันเพราะต้องใช้ 2 ที่
    (ตอนเรนเดอร์ปกติ และตอนเด้งกลับเพราะข้อมูลที่ส่งมาไม่ผ่านการตรวจ) ถ้าปล่อยให้ประกอบ
    ซ้ำสองชุด อีกวันแก้ที่เดียวแล้วลืมที่สองจะได้หน้าจอที่ context ไม่เหมือนกัน
    """
    meter_ids = [data['water']['Meter_id'] if data['water'] else None,
                 data['electric']['Meter_id'] if data['electric'] else None]
    contract_id = data.get('contract_no')
    readings = services.fetch_readings_for_meters(meter_ids, year_be, month, contract_id)
    history = services.fetch_reading_history(meter_ids, year_be, month, contract_id=contract_id)
    water_calc = _meter_calc(data['water'], history)
    electric_calc = _meter_calc(data['electric'], history)
    # ปุ่ม "กรอกรอบ …": เดือนถัดจากรอบล่าสุดที่มีเลข (ยังไม่เคยมีเลขเลย = รอบที่เปิดอยู่ ปุ่มจึงไม่แสดง)
    new_year, new_month = year_be, month
    if periods:
        last_year, last_month = periods[-1]
        new_year, new_month = (last_year + 1, 1) if last_month == 12 else (last_year, last_month + 1)
    shown = sorted({*periods, (year_be, month)})
    return {
        'subarea': data,
        'place_label': _place_label(data.get('Area_name'), data.get('SubArea_name')),
        # หมายเหตุใต้แถบรอบบิล: รอบนี้มีแถวเลขอ่านแล้ว (บันทึกซ้ำ = เขียนทับ) หรือยัง
        # ถ้ายัง บอกว่าเลขก่อนดึงมาจากรอบไหน (เอาของมิเตอร์ตัวแรกที่มีประวัติ)
        'period_saved': any(readings.get(mid) for mid in meter_ids if mid),
        'prev_period_label': next(
            (c['prev_label'] for c in (water_calc, electric_calc) if c and c.get('prev_label')), None),
        # เดือนที่มีเลขอ่านจริง (นำเข้า Excel หรือกรอกเอง) + เดือนที่เปิดอยู่ ปีล่าสุดอยู่บน
        'saved_years': [(year, [(m, THAI_MONTHS_SHORT[m - 1], THAI_MONTHS[m - 1], (y, m) in periods)
                                for y, m in shown if y == year])
                        for year in sorted({y for y, _m in shown}, reverse=True)],
        'new_year': new_year,
        'new_month': new_month,
        'new_month_name': THAI_MONTHS[new_month - 1],
        'water_reading': readings.get(data['water']['Meter_id']) if data['water'] else None,
        'electric_reading': readings.get(data['electric']['Meter_id']) if data['electric'] else None,
        'water_calc': water_calc,
        'electric_calc': electric_calc,
        'water_inputs': _reading_inputs('water', data['water'], readings, history, posted),
        'electric_inputs': _reading_inputs('electric', data['electric'], readings, history, posted),
        'unusual_warnings': warnings or [],
        'thai_months': THAI_MONTHS,
        'billing_month': month,
        'billing_month_name': THAI_MONTHS[month - 1],
        'billing_year': year_be,
        'year_options': sorted({*year_options(), new_year}),
        'reading_errors': errors,
        # ตัวเลือกระบบไฟฟ้าดึงจาก Master (Contract_meter_phase_ms) ไม่ hardcode ในเทมเพลตแล้ว
        # ส่งค่าปัจจุบันของมิเตอร์ไฟไปด้วย เผื่อค่านั้นถูกปิดใช้งานใน master ภายหลัง
        'phase_options': services.fetch_phase_options(
            (data['electric'] or {}).get('Phase_type')
        ),
    }


def edit_meter(request, subarea_id):
    """
    หน้าแก้ไขมิเตอร์น้ำ/ไฟของ SubArea หนึ่งๆ จาก dashboard -- เป็นการ update ข้อมูลจริงใน DB
    ทันทีที่กดบันทึก (ไม่มีหน้ายืนยันเพิ่ม ต่างจาก wizard นำเข้า Excel ที่ staged ไว้ใน session ก่อน)

    ทะเบียนมิเตอร์ (เลขเครื่อง/เฟส) เขียนที่ Contract_meter_ms ผ่าน sp_Contract_Meter_Save
    ส่วนเลขอ่านก่อน-หลังอ่าน/เขียนที่ Contract_meter_reading_tr โดยจับคู่ด้วย
    Meter_id + Billing_year_be (พ.ศ.) + Billing_month + Contract_id และเป็น upsert -- ถ้ายังไม่มีแถวของรอบบิลนั้น
    ระบบจะสร้างให้ใหม่เอง จึงบันทึกได้เสมอ ป้องกัน error 2 ชั้น:
      1) safe_int() ที่ view นี้ ดักค่าที่ไม่ใช่ตัวเลขก่อนแปลง
      2) save_subarea_meters() บันทึกมิเตอร์+เลขอ่านใน transaction เดียว ครอบ try/except กันหลุดเป็น 500
    """
    # พื้นที่ที่มีมิเตอร์ของหน่วยงานอื่น = ไม่พบ (permissions.owner_scope)
    data = services.fetch_subarea_meters(subarea_id, owner_scope(request.session))
    if not data:
        return redirect('dashboard')

    # error จากการแปลงปี/เดือน -- ต้องเอาไปแสดงบนหน้าจอด้วย (รวมกับ reading_errors ตอนส่ง context)
    # ไม่งั้นถ้าผู้ใช้ส่งปี/เดือนที่ไม่ใช่ตัวเลขมา ระบบจะ fallback เป็นรอบบิลปัจจุบันแบบเงียบๆ
    # ผู้ใช้จะเห็นเลขอ่านของอีกรอบบิลโดยไม่รู้ว่าค่าที่กรอกไปถูกทิ้ง
    #
    # หมายเหตุเรื่องการ fallback: ต้องเทียบ `is None` ไม่ใช่ใช้ `or` เพราะ 0 เป็นค่า falsy
    # -- ?month=0 จะถูก `or` กลืนไปเป็นเดือนปัจจุบันแบบเงียบๆ ทั้งที่ควรฟ้องว่าเดือนไม่ถูกต้อง
    meter_ids = [m['Meter_id'] for m in (data['water'], data['electric']) if m]
    periods = services.fetch_reading_periods(meter_ids)
    period_errors = []
    year_raw = request.GET.get('year') or request.POST.get('billing_year')
    month_raw = request.GET.get('month') or request.POST.get('billing_month')
    # ช่วงปีกว้างๆ พอให้กันค่าเพี้ยน (ปีเป็น พ.ศ.) ไม่ล็อกแคบ เพราะอาจต้องย้อนดูรอบบิลเก่า
    # เปิดจากปุ่มแก้ไข (ไม่ระบุรอบ) = รอบล่าสุดที่มีเลขจริง ไม่ใช่เดือนปัจจุบันที่ยังว่าง
    if request.method == 'GET' and not year_raw and not month_raw and periods:
        year_raw, month_raw = periods[-1]
    year_be = safe_int(year_raw, 'ปี', period_errors, min_value=2400, max_value=2700)
    if year_be is None:
        year_be = current_year_be()
    month = safe_int(month_raw, 'เดือน', period_errors, min_value=1, max_value=12)
    if month is None:
        month = datetime.date.today().month
    reading_errors = []

    # เปลี่ยนผู้เช่ากลางรอบ: พื้นที่เดียวมีได้หลายสัญญาในรอบเดียวกัน เลือกด้วย ?contract= (POST ส่งช่อง contract)
    contracts = services.fetch_period_contracts(subarea_id, year_be, month)
    contract_raw = (request.POST if request.method == 'POST' else request.GET).get('contract')
    chosen = next((c for c in contracts if str(c['contract_no']) == contract_raw), None)
    if contract_raw and not chosen:
        period_errors.append('ไม่พบสัญญาที่เลือกในพื้นที่นี้ กรุณาเลือกสัญญาอีกครั้ง')
    chosen = chosen or (contracts[0] if contracts else None)
    data = {**data, **(chosen or {}), 'contracts': contracts}

    # สัญญาที่ผูกกับพื้นที่นี้ -- เก็บลงแถวเลขอ่านด้วย ว่ารอบบิลนี้บันทึกใต้สัญญาไหน
    # หมายเหตุ: fetch_subarea_meters() ใส่ Contract_id (int) ไว้ในคีย์ 'contract_no'
    # (ดูคอมเมนต์ในฟังก์ชันนั้น -- Contract_hrd_tr ไม่มีคอลัมน์ "เลขที่สัญญา" แยก)
    reading_contract_id = data.get('contract_no')
    reading_contract_code = data.get('contract_code')

    def page(errors, warnings=None, posted=None):
        return render(request, 'meters/edit_meter.html',
                      _edit_meter_context(data, year_be, month, errors, warnings, posted=posted, periods=periods))

    if request.method == 'POST':
        water_enabled = request.POST.get('water_enable') == 'on'
        electric_enabled = request.POST.get('electric_enable') == 'on'
        water_meter_no = request.POST.get('water_meter_no', '').strip() or None
        electric_meter_no = request.POST.get('electric_meter_no', '').strip() or None

        # ---------- 1) ตรวจทุกอย่างให้ครบก่อน แล้วจึงเขียนฐานข้อมูล ----------
        # เดิมเรียก save_subarea_meters() ทันทีบรรทัดแรก แล้วค่อยไปตรวจเลขอ่านทีหลัง
        # ผลคือถ้าเลขอ่านผิดรูปแบบ ทะเบียนมิเตอร์ถูก commit ไปแล้วแต่หน้าจอขึ้น error
        # ผู้ใช้เข้าใจว่า "ไม่ได้บันทึกอะไรเลย" ทั้งที่ข้อมูลส่วนหนึ่งเปลี่ยนไปแล้ว

        # กันเลขมิเตอร์เดิมหายโดยไม่ตั้งใจ: ถ้ามิเตอร์ตัวนี้มีเลขอยู่แล้ว แต่ส่งช่องว่างมา
        # sp_Contract_Meter_Save จะ UPDATE Meter_no เป็น NULL + สถานะ 'รอ Gen เลข' ทับทันที
        # เลขเดิมหายถาวร กู้ไม่ได้ (Contract_meter_ms ไม่ได้เปิด temporal/CDC จึงไม่มีประวัติให้ย้อน)
        #
        # ข้อควรรู้เรื่องการ Gen เลขอัตโนมัติ (เคยเข้าใจผิดมาแล้ว): SP มี auto-gen อยู่จริง
        # แต่อยู่ใน "สาขา INSERT" และทำเฉพาะมิเตอร์น้ำ (Meter_type_cd = 9) ที่ไม่ส่งเลขมา
        # -> จะได้ W001, W002, ... ให้เอง  ส่วนสาขา UPDATE (ซึ่งหน้านี้ใช้เสมอ เพราะแก้มิเตอร์
        # ที่มีอยู่แล้ว) ทำ SET Meter_no = @Meter_no ตรงๆ ไม่มี auto-gen ใดๆ
        # ดังนั้นในหน้านี้ "เว้นว่าง" = ลบเลขทิ้ง ไม่ใช่ "ให้ระบบ gen ให้"
        for enabled, submitted, existing, label in (
            (water_enabled, water_meter_no, data['water'], 'น้ำ'),
            (electric_enabled, electric_meter_no, data['electric'], 'ไฟฟ้า'),
        ):
            if enabled and not submitted and existing and existing.get('Meter_no'):
                reading_errors.append(
                    f"เลขประจำตัวเครื่องวัด{label}ถูกเว้นว่างไว้ ทั้งที่มิเตอร์ตัวนี้มีเลข "
                    f"'{existing['Meter_no']}' อยู่แล้ว -- ถ้าต้องการเปลี่ยนเลข ให้กรอกเลขใหม่ลงไป "
                    f"ถ้าต้องการเลิกใช้มิเตอร์ตัวนี้ ให้ปิดใช้งานที่เมนูจัดการมิเตอร์แทน "
                    f"(ระบบไม่ได้ Gen เลขใหม่ให้อัตโนมัติ เว้นว่างแล้วเลขเดิมจะหายถาวร)"
                )

        # แปลง/ตรวจเลขอ่านทั้ง 4 ช่องไว้ก่อน ยังไม่เขียนลงฐานข้อมูล
        pending_readings = []
        for prefix, label in (('water', 'น้ำ'), ('electric', 'ไฟ')):
            if not (water_enabled if prefix == 'water' else electric_enabled):
                continue
            before_raw = request.POST.get(f'{prefix}_reading_before', '').strip()
            after_raw = request.POST.get(f'{prefix}_reading_after', '').strip()
            if not (before_raw or after_raw):
                continue
            errors_before_this = len(reading_errors)
            before_val = safe_int(before_raw, f'เลขอ่านก่อน ({label})', reading_errors, min_value=0)
            after_val = safe_int(after_raw, f'เลขอ่านหลัง ({label})', reading_errors, min_value=0)

            # เลขอ่านหลังต้องไม่น้อยกว่าเลขอ่านก่อน -- มิเตอร์เดินไปข้างหน้าเท่านั้น
            # ถ้าหลังน้อยกว่าก่อน หน่วยที่ใช้จะติดลบ ซึ่งจะกลายเป็นยอดเงินติดลบที่ปลายทาง
            # เทียบเฉพาะตอนกรอกมาครบทั้งคู่และแปลงเป็นตัวเลขผ่านแล้ว
            # (กรอกมาช่องเดียวเป็นเรื่องปกติ เช่น ยังไม่ได้ไปจดเลขหลัง จึงไม่ฟ้อง)
            if (len(reading_errors) == errors_before_this
                    and before_val is not None and after_val is not None
                    and after_val < before_val):
                reading_errors.append(
                    f'เลขอ่านหลัง ({label}) คือ {after_val:,} ซึ่งน้อยกว่าเลขอ่านก่อน '
                    f'({label}) คือ {before_val:,} -- มิเตอร์เดินไปข้างหน้าเท่านั้น '
                    f'กรุณาตรวจสอบว่าสลับช่องกันหรือพิมพ์ตัวเลขผิด '
                    f'(ถ้ามิเตอร์ถูกเปลี่ยนเครื่องใหม่หรือหมุนครบรอบ ให้แจ้งผู้ดูแลระบบ)'
                )

            if len(reading_errors) == errors_before_this:
                pending_readings.append((prefix, label, before_val, after_val))

        # หน่วยผิดปกติ (เป็น 0 หรือสูงกว่าค่าเฉลี่ยมาก) -- เตือนแล้วให้ผู้ใช้ติ๊กยืนยันก่อนบันทึก
        # ไม่บล็อกถาวร เพราะอาจเป็นจริง (ร้านปิด / ใช้ไฟมากในเดือนนั้น) แต่ CT ขยายความผิดพลาด
        # จากการพิมพ์เลขผิด 1 หลักให้กลายเป็นยอดเงินหลักแสน จึงต้องให้คนดูอีกรอบ
        unusual = []
        if not (period_errors or reading_errors) and request.POST.get('confirm_unusual') != '1':
            history = services.fetch_reading_history(
                meter_ids, year_be, month, contract_id=reading_contract_id)
            for prefix, label, before_val, after_val in pending_readings:
                meter = data['water'] if prefix == 'water' else data['electric']
                if not meter or before_val is None or after_val is None:
                    continue
                info = services.meter_billing_info(meter)
                calc = services.compute_reading(before_val, after_val, info['multiplier'], info['unit_price'],
                                               info['loss_pct'])
                reason = services.unusual_reason(
                    calc['units'], history.get(int(meter['Meter_id']), {}).get('avg_units'))
                if reason:
                    unusual.append(f'ค่า{label}: {reason}')
        if unusual:
            return page([], unusual, posted=request.POST)

        # period_errors ต้องบล็อกการบันทึกด้วย -- ถ้าปี/เดือนที่ส่งมาไม่ถูกต้อง ระบบจะ fallback
        # ไปรอบบิลปัจจุบัน แล้วเลขอ่านจะถูกเขียนลงรอบบิลที่ผู้ใช้ไม่ได้ตั้งใจ
        if period_errors or reading_errors:
            return page(period_errors + reading_errors, posted=request.POST)

        # ---------- 2) ผ่านการตรวจหมดแล้ว จึงเขียน ----------
        # ทะเบียนมิเตอร์ + เลขอ่าน + ยอดเงิน commit ครั้งเดียว -- ล้มที่ไหนก็ไม่มีอะไรถูกบันทึก
        # มิเตอร์ใหม่ได้หน่วยงานของผู้บันทึก (ผู้ใช้หน่วยงานเดียว) ไม่งั้นนับเป็นกายภาพแล้วยั่งยืนมองไม่เห็น
        scope = owner_scope(request.session)
        try:
            services.save_subarea_meters(
                owner_unit=next(iter(scope)) if scope and len(scope) == 1 else None,
                readings=[(prefix, before_val, after_val) for prefix, _label, before_val, after_val in pending_readings],
                billing_year_be=year_be, billing_month=month,
                contract_id=reading_contract_id, contract_code=reading_contract_code,
                location_id=data['Location_id'], area_id=data['Area_id'], subarea_id=data['SubArea_id'],
                user_id=request.user.get_username(),
                water_enabled=water_enabled,
                water_meter_id=data['water']['Meter_id'] if data['water'] else None,
                water_meter_no=water_meter_no,
                electric_enabled=electric_enabled,
                electric_meter_id=data['electric']['Meter_id'] if data['electric'] else None,
                electric_meter_no=electric_meter_no,
                electric_phase=request.POST.get('electric_phase') or None,
            )
        except (services.ReadingOverlapError, services.ReadingBilledError) as exc:
            return page([str(exc)], posted=request.POST)
        except Exception:
            logger.exception('save_subarea_meters failed subarea_id=%s', subarea_id)
            return page(['บันทึกมิเตอร์และเลขอ่านไม่สำเร็จ -- เกิดข้อผิดพลาดจากระบบฐานข้อมูล '
                         'ยังไม่มีข้อมูลใดถูกบันทึก กรุณาลองใหม่อีกครั้ง'], posted=request.POST)
        contract_query = f'&contract={reading_contract_id}' if len(contracts) > 1 else ''
        return redirect(f"{reverse('edit_meter', args=[subarea_id])}?year={year_be}&month={month}{contract_query}")

    return page(period_errors + reading_errors)


def dashboard(request):
    """
    ตารางบนหน้านี้แสดง "พื้นที่ย่อย 1 แถว" (fetch_subareas) ไม่ใช่ "มิเตอร์ 1 แถว"
    เดิม view ดึง fetch_meters() มาด้วยเพื่อให้แท็บ "ทั้งหมด" เอาไปนับ ผลคือ:
      - แท็บบอก (50) ซึ่งเป็นจำนวนมิเตอร์ แต่นับแถวในตารางได้ 13 (จำนวนพื้นที่)
      - ?type=8/9 ส่งเข้า fetch_meters ตัวที่ไม่ได้เรนเดอร์ จึงไม่มีผลต่อตารางเลย
        คลิกแท็บ "มิเตอร์น้ำ" แล้วตารางยังเหมือนเดิมทุกแถว
      - แท็บน้ำ/ไฟ นับจาก stats ที่ไม่สนคำค้น ค้นหาแล้วเลขในแท็บไม่ขยับ
    ตอนนี้ตัวเลขทุกตัวในแถบแท็บมาจากชุดข้อมูลเดียวกับตาราง และกรองตามคำค้นเดียวกัน
    (นับเป็น "จำนวนพื้นที่" ให้ตรงกับจำนวนแถว ส่วนการ์ดด้านบนยังนับ "จำนวนมิเตอร์" ตามเดิม)
    """
    type_filter = request.GET.get('type', 'all')
    if type_filter not in ('all', '8', '9'):
        type_filter = 'all'
    search = request.GET.get('q', '')

    # ดึงครั้งเดียวโดยไม่กรองประเภท แล้วค่อยนับ/กรองในหน่วยความจำ -- ได้ตัวเลขทั้ง 3 แท็บ
    # ที่การันตีว่าสอดคล้องกันและตรงกับแถวที่เรนเดอร์ โดยไม่ต้องยิง query เพิ่ม 3 รอบ
    scope = owner_scope(request.session)
    all_rows = services.fetch_subareas(search, owner_units=scope)
    tab_counts = {
        'all': len(all_rows),
        'water': sum(1 for r in all_rows if (r.get('water_meter_count') or 0) > 0),
        'electric': sum(1 for r in all_rows if (r.get('electric_meter_count') or 0) > 0),
    }
    if type_filter == '9':
        subareas = [r for r in all_rows if (r.get('water_meter_count') or 0) > 0]
    elif type_filter == '8':
        subareas = [r for r in all_rows if (r.get('electric_meter_count') or 0) > 0]
    else:
        subareas = all_rows

    # ยอดรอบล่าสุดต่อพื้นที่ -- ให้ตรวจยอดค่าน้ำ/ค่าไฟที่ระบบคิดได้ก่อนตั้งหนี้ (ไม่มีช่องกรอกยอดเอง)
    amounts = services.fetch_latest_amounts(r['SubArea_id'] for r in subareas)
    for r in subareas:
        latest = amounts.get(str(r['SubArea_id']).strip())
        if latest:
            latest['label'] = f"{THAI_MONTHS_SHORT[latest['month'] - 1]} {latest['year']}"
        r['latest'] = latest

    context = {
        'stats': services.fetch_dashboard_stats(scope),
        'subareas': subareas,
        'tab_counts': tab_counts,
        'active_filter': type_filter,
        'search': search,
    }
    return render(request, 'meters/dashboard.html', context)
