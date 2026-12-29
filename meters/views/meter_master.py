# meters/views/meter_master.py
import datetime
import logging

from django.core.paginator import Paginator
from django.shortcuts import render, redirect

from .. import services
from django.http import Http404

from ..permissions import editable_owner_units, owner_scope
from ..services.billing import owner_unit_of
from ..services.ct_master import ct_primary_options
from ..utils import THAI_MONTHS, current_year_be

logger = logging.getLogger(__name__)


METERS_PER_PAGE = 20


def meter_list(request):
    """
    หน้ารายการมิเตอร์ทั้งหมด (ระดับ Contract_meter_ms เอง ไม่ผูกกับสัญญา) พร้อมค้นหา/กรองประเภท
    และกรองสถานะเปิด-ปิดใช้งาน (แท็บ: ทั้งหมด / ใช้งาน / ปิดใช้งาน)
    """
    type_filter = request.GET.get('type', 'all')
    search = request.GET.get('q', '')
    status_filter = request.GET.get('status', 'all')
    if status_filter not in ('active', 'inactive', 'all'):
        status_filter = 'all'

    rows = services.fetch_meters(type_filter, search, status_filter, owner_units=owner_scope(request.session))
    paginator = Paginator(rows, METERS_PER_PAGE)
    page_obj = paginator.get_page(request.GET.get('page'))

    # ลิงก์เปลี่ยนหน้าต้องคงตัวกรองเดิม และไม่พกเลขหน้าปัจจุบันซ้ำไปด้วย
    params = request.GET.copy()
    params.pop('page', None)

    context = {
        'meters': page_obj.object_list,
        'page_obj': page_obj,
        'total_visible': paginator.count,
        'filter_qs': params.urlencode(),
        'active_filter': type_filter,
        'search': search,
        'status_filter': status_filter,
    }
    return render(request, 'meters/meter_list.html', context)


def _meter_side_info(meter):
    """
    ข้อมูลประกอบด้านขวาของหน้าแก้ไขมิเตอร์: สัญญา/ผู้เช่าของพื้นที่ และเลขอ่านล่าสุด
    อ่านอย่างเดียวผ่าน service เดิม (fetch_subarea_meters / fetch_reading_history) ไม่มี SQL ใหม่
    ล้มเหลวก็แค่ไม่แสดงแผงนี้ -- ไม่ควรทำให้แก้ทะเบียนมิเตอร์ไม่ได้
    """
    if not meter:
        return None
    info = {'contract_code': None, 'contract_no': None, 'customer_name': None,
            'Area_name': None, 'last_after': None, 'last_label': None,
            'current_label': None, 'final_missing': False}
    try:
        area = services.fetch_subarea_meters(meter['SubArea_id']) or {}
        for key in ('contract_code', 'contract_no', 'customer_name', 'Area_name'):
            info[key] = area.get(key)
        # fetch_reading_history คืนรอบที่ "ก่อน" รอบที่ส่งไป -- ส่งเดือนถัดไปเพื่อรวมเดือนปัจจุบันด้วย
        today = datetime.date.today()
        year_be, month = current_year_be(), today.month + 1
        if month > 12:
            year_be, month = year_be + 1, 1
        past = services.fetch_reading_history([meter['Meter_id']], year_be, month).get(int(meter['Meter_id']), {})
        last = past.get('last_period')
        info['last_after'] = past.get('last_after')
        info['last_label'] = f"{THAI_MONTHS[last[0] - 1]} {last[1]}" if last else None
        # ปิดมิเตอร์ก่อนจดเลขรอบนี้ = เก็บเงินช่วงสุดท้ายไม่ได้ (ดาวน์โหลด/F22_3 ข้ามมิเตอร์ที่ปิดแล้ว)
        info['current_label'] = f"{THAI_MONTHS[today.month - 1]} {current_year_be()}"
        info['final_missing'] = last != (today.month, current_year_be()) or info['last_after'] is None
    except Exception:
        logger.exception('meter side info failed meter_id=%s', meter.get('Meter_id'))
        return None
    info['billing'] = services.meter_billing_info(meter)
    return info


# ชื่อสั้นบนปุ่มเลือก (ชื่อเต็มอยู่ใน services.OWNER_LABELS ใช้ใน log/ป้าย)
OWNER_SHORT = [('PHY', 'กายภาพ'), ('SUS', 'ยั่งยืน')]


def meter_form(request, meter_id=None):
    """
    ฟอร์มเพิ่ม/แก้ไขมิเตอร์ตัวเดียว -- meter_id=None คือหน้าเพิ่มใหม่, มีค่าคือหน้าแก้ไข
    ต้องเลือก SubArea ที่มีอยู่แล้วในระบบเสมอ (ดึง Location_id/Area_id จาก SubArea อัตโนมัติ)
    มี checkbox เปิด/ปิดการใช้งาน (UseOrNot) -- ค่าเริ่มต้นตอนเพิ่มใหม่คือเปิดใช้งาน (ticked)

    dropdown พื้นที่ใช้ fetch_subarea_options() = พื้นที่ทั้งหมดใน master (469 แห่ง)
    เดิมใช้ fetch_subareas() ซึ่งคืนเฉพาะพื้นที่ที่ "มีมิเตอร์อยู่แล้ว" (13 แห่ง) ทำให้หน้านี้
    เพิ่มมิเตอร์ให้พื้นที่ใหม่ไม่ได้เลย -- ต้องมีมิเตอร์ก่อนจึงจะเลือกพื้นที่นั้นได้
    """
    errors = []
    meter = None
    if meter_id:
        meter = services.fetch_meter_by_id(meter_id)
        if not meter:
            return redirect('meter_list')
        # มิเตอร์ของหน่วยงานอื่น = ไม่พบ (ไม่บอกว่ามีอยู่จริง เหมือน URL ที่ไม่มีสิทธิ์)
        scope = owner_scope(request.session)
        if scope is not None and owner_unit_of(meter.get('Owner_unit')) not in scope:
            raise Http404

    # ค่าการคิดเงินแก้ได้เฉพาะมิเตอร์ของหน่วยงานตัวเอง (5024 กายภาพ / 5025 ยั่งยืน) -- ช่องอื่นแก้ได้ตามเดิม
    owner_units = editable_owner_units(request.session)
    billing_locked = (owner_unit_of(meter.get('Owner_unit')) not in owner_units) if meter else not owner_units
    side = _meter_side_info(meter)

    if request.method == 'POST':
        subarea_id = request.POST.get('subarea_id', '').strip()
        meter_no = request.POST.get('meter_no', '').strip()
        meter_remark = request.POST.get('meter_remark', '').strip() or None
        use_or_not = 1 if request.POST.get('use_or_not') == 'on' else 0

        if meter_id:
            # แก้ไขมิเตอร์เดิม: ประเภทล็อกตามค่าในฐานข้อมูล ไม่รับค่าที่ POST มา
            # (ฟอร์มก็ไม่ส่งช่องนี้มาแล้ว แต่กันไว้อีกชั้นกันการดัดแปลง request)
            # สลับประเภททีหลังจะทำให้ Meter_seq ที่รันแยกตามประเภท และเลขน้ำที่ gen ไว้ (W001...)
            # ขัดกันเอง
            meter_type_cd = str(meter['Meter_type_cd'])
        else:
            meter_type_cd = request.POST.get('meter_type_cd')

        phase_type = request.POST.get('phase_type') or None
        # มิเตอร์น้ำไม่มีระบบไฟฟ้า -- ล้างค่าทิ้งเสมอ ไม่ว่าฟอร์มจะส่งอะไรมา
        if meter_type_cd == '9':
            phase_type = None

        if billing_locked:
            # None = ไม่แตะค่าเดิม (save_standalone_meter) -- ไม่สนค่าที่ request ส่งมา
            billing = loss = None
        else:
            # หน่วยงาน/ค่าสูญเสีย -- มิเตอร์น้ำได้ค่าสูญเสีย 0 เสมอ (parse_loss_settings บังคับ)
            loss = services.parse_loss_settings(
                meter_type_cd, request.POST.get('owner_unit'), request.POST.get('loss_pct'), errors,
            )
            # มิเตอร์กายภาพไม่มี CT (ผู้ใช้สั่ง 2026-12-14) -- ไม่สนค่า CT ที่ส่งมา
            physical = bool(loss) and loss[0] == 'PHY'
            # CT/ราคาต่อหน่วย -- มิเตอร์น้ำไม่มี CT เสมอ ค่า CT ต้องมาจาก master (parse_ct_settings บังคับ)
            ct_raw = ['', '', ''] if physical else [
                request.POST.get(name) for name in ('ct_primary', 'ct_secondary', 'ct_multiplier')]
            billing = services.parse_ct_settings(
                meter_type_cd, *ct_raw, request.POST.get('unit_price'), errors,
                allowed=ct_primary_options((meter or {}).get('Ct_primary') if (meter or {}).get('Ct_flag') else None),
            )
            # ย้ายมิเตอร์ไปเป็นของอีกหน่วยงานไม่ได้ (แล้วจะแก้คืนเองไม่ได้)
            if loss and loss[0] not in owner_units:
                errors.append('เลือกหน่วยงานได้เฉพาะหน่วยงานของคุณ')

        if not subarea_id:
            errors.append('กรุณาเลือกพื้นที่ย่อย (SubArea)')
        if meter_type_cd not in ('8', '9'):
            errors.append('กรุณาเลือกประเภทมิเตอร์ (น้ำ/ไฟ)')

        # กันเลขมิเตอร์เดิมหายโดยไม่ตั้งใจ (บั๊กเดียวกับหน้าแก้ไขมิเตอร์ใน dashboard)
        #
        # sp_Contract_Meter_Save มี auto-gen เลขให้จริง แต่อยู่ใน "สาขา INSERT" และทำเฉพาะ
        # มิเตอร์น้ำที่ไม่ส่งเลขมา (ได้ W001, W002, ... มิเตอร์ไฟ sp_meter_save สร้าง E001 ให้ก่อนเรียก) ส่วน "สาขา UPDATE" ซึ่งใช้เมื่อมี
        # meter_id ทำ SET Meter_no = @Meter_no ตรงๆ ไม่มี gen ใดๆ -- ส่งค่าว่างมาคือลบเลขทิ้ง
        # และกู้ไม่ได้ (Contract_meter_ms ไม่ได้เปิด temporal/CDC)
        #
        # ตอนเพิ่มใหม่ไม่ต้องเตือน เพราะเว้นว่างเป็นพฤติกรรมที่ตั้งใจให้ใช้ได้
        if meter_id and not meter_no and (meter or {}).get('Meter_no'):
            errors.append(
                f"เลขประจำเครื่องวัดถูกเว้นว่างไว้ ทั้งที่มิเตอร์ตัวนี้มีเลข '{meter['Meter_no']}' อยู่แล้ว "
                f"-- ถ้าต้องการเปลี่ยนเลข ให้กรอกเลขใหม่ลงไป ถ้าต้องการเลิกใช้มิเตอร์ตัวนี้ "
                f"ให้กด \"ปิดใช้งานมิเตอร์นี้\" แทน (ระบบไม่ Gen เลขใหม่ให้ตอนแก้ไข เว้นว่างแล้วเลขเดิมจะหายถาวร)"
            )

        # ปิดมิเตอร์ที่ยังไม่มีเลขอ่านรอบนี้ -- เตือนให้ติ๊กยืนยัน ไม่บล็อกถาวร (มิเตอร์ที่ไม่เคยใช้ปิดได้จริง)
        # side เป็น None เมื่อดึงข้อมูลไม่ได้ -- ไม่ขวางการแก้ทะเบียน
        if (meter_id and (meter or {}).get('UseOrNot') and not use_or_not and side and side['final_missing']
                and request.POST.get('confirm_no_final_reading') != '1'):
            errors.append(
                f"ยังไม่ได้บันทึกเลขอ่านรอบ {side['current_label']} ของมิเตอร์นี้ ปิดใช้งานแล้วจะเก็บเงินช่วงสุดท้ายไม่ได้ "
                f"-- บันทึกเลขอ่านก่อน หรือติ๊กยืนยันในกล่องปิดใช้งานถ้าไม่มียอดต้องเก็บ"
            )

        if not errors:
            try:
                saved_id = services.save_standalone_meter(
                    subarea_id, int(meter_type_cd), meter_no, phase_type,
                    request.user.get_username(),
                    meter_id=meter_id, meter_remark=meter_remark, use_or_not=use_or_not,
                    billing=billing, loss=loss,
                )
                # ส่ง Meter_id ให้ ActivityLogMiddleware -- ตอนเพิ่มใหม่ middleware จะอ่านข้อมูลจริง
                # จาก DB (รวมเลขที่ SP Gen ให้) แทนการเดาจากช่องในฟอร์ม
                request.activity_result = {'meter_id': saved_id}
                return redirect('meter_list')
            except ValueError as exc:
                # ValueError มาจากการ validate ของ service เอง -- ข้อความปลอดภัย แสดงให้ผู้ใช้ได้
                errors.append(str(exc))
            except Exception:
                # ไม่แสดงข้อความ exception ดิบ เพราะ error จาก pyodbc/SQL Server
                # มักมีชื่อตาราง/ชื่อ driver/โครงสร้างฐานข้อมูลติดมาด้วย ไม่ควรให้ผู้ใช้เห็น
                errors.append('บันทึกไม่สำเร็จ -- เกิดข้อผิดพลาดจากระบบฐานข้อมูล กรุณาลองใหม่อีกครั้ง')

    # ค่าที่ควร "ถูกเลือกไว้" ใน dropdown: ถ้าเพิ่ง POST มาแล้วไม่ผ่าน ให้คงค่าที่ผู้ใช้เลือก
    # (เดิมเทมเพลตอ่านจาก meter.SubArea_id เท่านั้น -- หน้าเพิ่มใหม่ที่บันทึกไม่ผ่านจะรีเซ็ต
    #  เป็น "-- เลือก SubArea --" ทุกครั้ง ผู้ใช้ต้องไล่หาใน 469 ตัวเลือกใหม่หมด)
    selected_subarea_id = (
        request.POST.get('subarea_id', '').strip() if request.method == 'POST'
        else (meter or {}).get('SubArea_id')
    )

    # ค่า CT/ราคาที่จะแสดงในฟอร์ม: POST ที่ไม่ผ่าน -> คงค่าที่ผู้ใช้กรอก, ไม่งั้นอ่านจากมิเตอร์
    if request.method == 'POST' and not billing_locked:
        ct = {name: request.POST.get(f'ct_{name}', '').strip() for name in ('primary', 'secondary', 'multiplier')}
        unit_price_input = request.POST.get('unit_price', '').strip()
    else:
        info = services.meter_billing_info(meter)
        primary, _, secondary = ((info or {}).get('ct_ratio') or '').partition('/')
        multiplier = info['multiplier'] if info else 1
        ct = {'primary': primary, 'secondary': secondary,
              'multiplier': f'{multiplier.normalize():f}' if primary or multiplier != 1 else ''}
        price = (meter or {}).get('Unit_price')
        unit_price_input = f'{price:.2f}' if price is not None else ''
    # หน่วยงาน/ค่าสูญเสียที่จะแสดง: POST ที่ไม่ผ่าน -> ค่าที่ผู้ใช้กรอก, ไม่งั้นอ่านจากมิเตอร์
    if request.method == 'POST' and not billing_locked:
        owner_unit = (request.POST.get('owner_unit') or '').strip().upper()
        loss_input = request.POST.get('loss_pct', '').strip()
    else:
        owner_unit = (meter or {}).get('Owner_unit')
        loss_value = (meter or {}).get('Loss_pct')
        loss_input = f'{loss_value:.2f}' if loss_value is not None else ''
    if not meter_id and not owner_unit and len(owner_units) == 1:
        owner_unit = next(iter(owner_units))   # เพิ่มใหม่: เลือกหน่วยงานของผู้ใช้ไว้ให้
    loss = {
        'owner_unit': owner_unit if owner_unit in services.OWNER_LABELS else 'PHY',
        'loss_input': loss_input,
    }

    context = {
        'subarea_groups': services.fetch_subarea_options(selected_subarea_id or None),
        'selected_subarea_id': selected_subarea_id,
        'meter': meter,
        'meter_id': meter_id,
        # ตัวเลือกระบบไฟฟ้าดึงจาก Master (Contract_meter_phase_ms) ไม่ hardcode ในเทมเพลตแล้ว
        # ส่งค่าปัจจุบันไปด้วย เผื่อค่านั้นถูกปิดใช้งานใน master ภายหลัง -> ยังต้องแสดงให้เห็น
        'phase_options': services.fetch_phase_options((meter or {}).get('Phase_type')),
        # ส่งความยาวสูงสุดไปทำ maxlength ในฟอร์ม -- ตัวเลขเดียวกับที่ service ใช้ตรวจ
        # ไม่ hardcode ซ้ำในเทมเพลต จะได้ไม่หลุดจากกันเวลาแก้ขนาดคอลัมน์
        'max_meter_no_len': services.MAX_METER_NO_LEN,
        'max_meter_remark_len': services.MAX_METER_REMARK_LEN,
        'ct': ct,
        # ตัวเลือกจาก master อัตรา CT + ค่าเดิมของมิเตอร์ (ถ้าถูกปิดใช้งานแล้ว) -- เทียบเป็นข้อความกับ ct.primary
        'ct_primary_options': [str(p) for p in ct_primary_options(
            (meter or {}).get('Ct_primary') if (meter or {}).get('Ct_flag') else None)],
        'ct_secondary': services.CT_SECONDARY,
        'unit_price_input': unit_price_input,
        'loss': loss,
        'owner_choices': OWNER_SHORT,
        'owner_units': owner_units,
        'billing_locked': billing_locked,
        # ปุ่มเลือกหน่วยงานเฉพาะคนที่เลือกได้มากกว่า 1 (ผู้ดูแลระบบ) คนอื่นเห็นเป็นข้อความ
        'owner_selectable': len(owner_units) > 1 and not billing_locked,
        'default_loss_sustain': services.DEFAULT_LOSS_PCT[services.OWNER_SUSTAIN],
        'default_price_water': services.DEFAULT_UNIT_PRICE[9],
        'default_price_electric': services.DEFAULT_UNIT_PRICE[8],
        'errors': errors,
        'side': side,
        # ลิงก์ไปหน้าบันทึกเลขอ่านของพื้นที่นี้ -- แสดงเฉพาะคนที่มีสิทธิ์เมนูแดชบอร์ด
        'can_record_reading': bool((request.session.get('cms_permissions') or {}).get('dashboard_view')),
    }
    return render(request, 'meters/meter_form.html', context)
