# meters/log_middleware.py
"""
บันทึก log เหตุการณ์ของทุกเมนูแบบรวมศูนย์ (เขียนลง dbo.Contract_activity_log)

หลักคิด: แทนที่จะแก้ทุก view ให้เรียก log เอง ดักที่ทางเข้าเดียว
  1) process_view  -- ก่อน view ทำงาน: รู้ว่าเป็น URL ไหน และ "ดึงข้อมูลเดิมเก็บไว้" (snapshot ก่อนแก้)
  2) หลัง view ทำงาน -- ดึงข้อมูลอีกครั้งแล้ว "เทียบก่อน-หลัง"
       ไม่มีอะไรเปลี่ยน  -> ไม่ลง log (กดบันทึกเฉยๆ / view ล้มเหลวแต่ redirect กลับ)
       มีอะไรเปลี่ยน     -> ลง log พร้อมข้อความ "เลขมิเตอร์ 123 → 456 · ปิดใช้งาน"
  ความสำเร็จจึงตัดสินจาก "ข้อมูลเปลี่ยนจริง" ไม่ใช่จากการเดาว่า response เป็น redirect

ช่องทางลง log ทั้งระบบมี 3 ทางเท่านั้น -- เมนูใหม่ให้ใช้ทางที่ 1 เสมอ:
  1) middleware นี้         -- ทุกการกระทำผ่านหน้าเว็บ ลงทะเบียนที่ REGISTRY ด้านล่าง
  2) ในทรานแซกชันเดียวกับงาน -- ต้องล้มพร้อมงานหลัก จึงเขียนบน cursor/SP เดียวกัน:
       นำเข้าไฟล์ Excel (services/meter_import.commit_staged_rows)
       ยกเลิกสัญญา บันทึก/ลบ/ปิดการตั้งหนี้มิเตอร์ (เขียนใน SP ฝั่งฐานข้อมูล)
       ปลดล็อกเลขอ่านที่ตั้งหนี้แล้ว (services/reading_unlock.py)
  3) meters/signals.py      -- เข้า/ออกระบบ และล็อกอินไม่สำเร็จ

view ส่งผลลัพธ์ให้ middleware ได้ทาง request.activity_result (dict) เช่น id ที่เพิ่งสร้าง
(เพิ่มมิเตอร์ / บันทึกระบบไฟฟ้า) -- middleware อ่านข้อมูลจริงจาก DB ด้วย id นั้น
แทนการเดาจากชื่อช่องในฟอร์มของ view

ที่ไม่ผ่าน middleware นี้ (EXCLUDE):
  - งานในทางที่ 2 ข้างบน (มี log ในทรานแซกชันของตัวเองแล้ว)
  - ติ๊กงวด -- ตั้งใจไม่ลง log (เกิดบ่อย เป็นแค่ข้อมูลอ้างอิง)
  - ขั้นตอนที่แค่พักข้อมูลใน session (step1/step2/step4/restart) และ login/logout

POST ที่ไม่อยู่ในทั้งตารางลงทะเบียนและ EXCLUDE (เช่นเมนูใหม่ที่เพิ่มภายหลังแล้วลืมมาลงทะเบียน)
จะถูกลง log เป็น "การดำเนินการอื่น" พร้อมชื่อ URL เมื่อ redirect สำเร็จ -- ไม่หลุดเงียบ

ข้อผิดพลาดใดๆ ในไฟล์นี้ถูกกลืนลง logger ('meters.log_middleware') ไม่ทำให้หน้าเว็บล้ม
"""
import logging

from .services import activity_log as activity
from .services.billing import OWNER_LABELS, ct_text, owner_unit_of
from .scan_guard import client_text
from .services import (
    fetch_meter_by_id,
    fetch_phase_type_by_id,
    fetch_readings_for_meters,
    fetch_subarea_meters,
)

logger = logging.getLogger(__name__)

# url name ที่ไม่ต้องดักเลย (ดูเหตุผลที่หัวไฟล์)
EXCLUDE = frozenset({
    'login', 'logout',
    'step1', 'step2', 'step3', 'step4', 'restart',
    'upload_demo',   # โหมดสาธิตการนำเข้า -- แค่ใส่ข้อมูลตัวอย่างใน session ไม่ใช่การกระทำจริง
    'termination_detail', 'termination_toggle', 'termination_toggle_all',
    'termination_delete', 'termination_close_meters',
    'reading_unlock',
})


# --------------------------------------------------------------------------
# ตัวช่วยเทียบค่าก่อน-หลัง
# --------------------------------------------------------------------------
def _norm(value):
    """ทำให้ค่าเทียบกันได้: None กับ '' ถือว่าเท่ากัน, ตัดช่องว่างหัวท้าย"""
    if value is None:
        return ''
    if isinstance(value, str):
        return value.strip()
    return value


def _fmt(value):
    if value is None or value == '':
        return '-'
    if isinstance(value, bool):
        return 'เปิดใช้งาน' if value else 'ปิดใช้งาน'
    return str(value).strip()


def _diff(before, after, labels):
    """คืนรายการข้อความ 'ป้าย เดิม → ใหม่' เฉพาะฟิลด์ที่เปลี่ยนจริง"""
    changes = []
    for key, label in labels.items():
        old, new = before.get(key), after.get(key)
        if _norm(old) != _norm(new):
            changes.append(f'{label} {_fmt(old)} → {_fmt(new)}')
    return changes


def _is_attachment(response):
    return (response.status_code == 200
            and 'attachment' in (response.get('Content-Disposition') or '').lower())


def _is_redirect(response):
    return response.status_code in (301, 302, 303, 307, 308)


def _result(request):
    """ผลลัพธ์ที่ view ฝากไว้ใน request.activity_result -- ไม่มีคืน dict ว่าง"""
    return getattr(request, 'activity_result', None) or {}


def _to_int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


# --------------------------------------------------------------------------
# จัดการมิเตอร์ (meter_new / meter_edit -> views.meter_form)
# --------------------------------------------------------------------------
METER_FIELDS = {
    'SubArea_id': 'พื้นที่ย่อย',
    'Meter_no': 'เลขมิเตอร์',
    'Phase_type': 'ระบบไฟฟ้า',
    'Meter_remark': 'หมายเหตุ',
    'UseOrNot': 'การใช้งาน',
    'CT_text': 'CT',
    'Unit_price': 'ราคาต่อหน่วย',
    'Owner_text': 'หน่วยงาน',
    'Loss_pct': 'ค่าสูญเสีย (%)',
}


def _with_ct_text(meter):
    """เพิ่มข้อความ CT ที่อ่านรู้เรื่องใน log (Ct_flag เป็น bit -- _fmt จะแปลงเป็น เปิด/ปิดใช้งาน ซึ่งผิดความหมาย)"""
    if not meter:
        return meter
    if meter.get('Meter_type_cd') == 8:
        meter['CT_text'] = ct_text(meter) or 'ไม่มี'
    # Owner_unit เก็บเป็นรหัส (PHY/SUS) -- แปลงเป็นชื่อหน่วยงานให้อ่านใน log ได้
    meter['Owner_text'] = OWNER_LABELS.get(owner_unit_of(meter.get('Owner_unit')))
    return meter


def _meter_form_before(request, kwargs):
    meter_id = kwargs.get('meter_id')
    return _with_ct_text(fetch_meter_by_id(meter_id)) if meter_id else None


def _meter_form_build(request, kwargs, before, response):
    meter_id = kwargs.get('meter_id')

    if not meter_id:
        # เพิ่มใหม่: view ฝาก Meter_id ที่สร้างไว้ใน request.activity_result เมื่อบันทึกสำเร็จ
        # (ฟอร์มที่กรอกผิดไม่ฝาก) อ่านข้อมูลจริงจาก DB รวมเลขที่ SP Gen ให้
        new_id = _to_int(_result(request).get('meter_id'))
        created = fetch_meter_by_id(new_id) if new_id else None
        if not created:
            return None
        type_label = 'น้ำ' if created.get('Meter_type_cd') == 9 else 'ไฟ'
        meter_no = (created.get('Meter_no') or '').strip()
        return {
            'action': activity.ACTION_METER_CREATE,
            'ref_text': meter_no or f'มิเตอร์{type_label}ใหม่',
            'meter_id': new_id,
            'subarea_id': created.get('SubArea_id'),
            'detail': (f'เพิ่มมิเตอร์{type_label} (Meter_id {new_id})\n'
                       f'เลขมิเตอร์ {meter_no or "(ยังไม่มี/รอ Gen เลข)"}\n'
                       f'พื้นที่ย่อย {created.get("SubArea_id") or "-"}'),
        }

    after = _with_ct_text(fetch_meter_by_id(meter_id))
    if not before or not after:
        return None
    changes = _diff(before, after, METER_FIELDS)
    if not changes:
        return None   # ไม่มีอะไรเปลี่ยน
    only_toggle = len(changes) == 1 and changes[0].startswith('การใช้งาน')
    return {
        'action': activity.ACTION_METER_TOGGLE if only_toggle else activity.ACTION_METER_UPDATE,
        'ref_text': after.get('Meter_no') or f'Meter #{meter_id}',
        'meter_id': int(meter_id),
        'subarea_id': after.get('SubArea_id'),
        'detail': '\n'.join(changes),   # บรรทัดละหนึ่งการเปลี่ยนแปลง (หน้า log แสดงตามบรรทัด)
    }


# --------------------------------------------------------------------------
# แดชบอร์ด > แก้ไขมิเตอร์ + เลขอ่านรายรอบ (edit_meter)
# --------------------------------------------------------------------------
SUBAREA_FIELDS = {
    'water_no': 'เลขมิเตอร์น้ำ',
    'electric_no': 'เลขมิเตอร์ไฟ',
    'electric_phase': 'ระบบไฟฟ้า',
    'water_before': 'น้ำ เลขอ่านก่อน',
    'water_after': 'น้ำ เลขอ่านหลัง',
    'electric_before': 'ไฟ เลขอ่านก่อน',
    'electric_after': 'ไฟ เลขอ่านหลัง',
}


def _snapshot_subarea(subarea_id, year, month, contract_id=None):
    info = fetch_subarea_meters(subarea_id)
    if not info:
        return None
    water, electric = info.get('water'), info.get('electric')

    readings = {}
    ids = [m['Meter_id'] for m in (water, electric) if m]
    if ids and year and month:
        # ถือว่า billing_year ที่ฟอร์มส่งมาเป็น พ.ศ. (ตรงกับพารามิเตอร์ billing_year_be ของ service)
        readings = fetch_readings_for_meters(ids, year, month, contract_id)

    def reading(meter, key):
        return readings.get(int(meter['Meter_id']), {}).get(key) if meter else None

    return {
        'contract_id': contract_id or info.get('contract_no'),   # contract_no ใน service คือ Contract_id (int)
        'water_no': water.get('Meter_no') if water else None,
        'electric_no': electric.get('Meter_no') if electric else None,
        'electric_phase': electric.get('Phase_type') if electric else None,
        'water_before': reading(water, 'Reading_before'),
        'water_after': reading(water, 'Reading_after'),
        'electric_before': reading(electric, 'Reading_before'),
        'electric_after': reading(electric, 'Reading_after'),
    }


def _period_from_post(request):
    return _to_int(request.POST.get('billing_year')), _to_int(request.POST.get('billing_month'))


def _edit_meter_before(request, kwargs):
    year, month = _period_from_post(request)
    return _snapshot_subarea(kwargs.get('subarea_id'), year, month, _to_int(request.POST.get('contract')))


def _edit_meter_build(request, kwargs, before, response):
    subarea_id = kwargs.get('subarea_id')
    year, month = _period_from_post(request)
    after = _snapshot_subarea(subarea_id, year, month, _to_int(request.POST.get('contract')))
    if not before or not after:
        return None
    changes = _diff(before, after, SUBAREA_FIELDS)
    if not changes:
        return None
    detail = '\n'.join(changes)
    if month and year:
        detail = f'รอบบิล {month}/{year}\n{detail}'
    return {
        'action': activity.ACTION_READING_SAVE,
        'ref_text': f'SubArea {subarea_id}',
        'subarea_id': subarea_id,
        'contract_id': after.get('contract_id'),
        'detail': detail,
    }


# --------------------------------------------------------------------------
# Master ระบบไฟฟ้า (phase_new / phase_edit -> views.phase_form)
# --------------------------------------------------------------------------
PHASE_FIELDS = {
    'Phase_type': 'ชื่อ',
    'Phase_desc': 'คำบรรยาย',
    'UseOrNot': 'การใช้งาน',
}


def _phase_before(request, kwargs):
    phase_id = kwargs.get('phase_id')
    return fetch_phase_type_by_id(phase_id) if phase_id else None


def _phase_build(request, kwargs, before, response):
    saved_id = _to_int(_result(request).get('phase_id'))
    if not saved_id:
        return None   # กรอกผิด / บันทึกไม่สำเร็จ -- view ไม่ฝาก id
    after = fetch_phase_type_by_id(saved_id)
    if not after:
        return None
    if before is None:
        return {
            'action': activity.ACTION_PHASE_CREATE,
            'ref_text': after.get('Phase_type'),
            'detail': f'เพิ่มระบบไฟฟ้า "{after.get("Phase_type")}" (Phase_id {saved_id})',
        }
    # UseOrNot เป็น bit -- แปลงเป็น bool ให้ _fmt แสดงเป็น เปิดใช้งาน/ปิดใช้งาน
    before = {**before, 'UseOrNot': bool(before.get('UseOrNot'))}
    after = {**after, 'UseOrNot': bool(after.get('UseOrNot'))}
    changes = _diff(before, after, PHASE_FIELDS)
    if not changes:
        return None   # กดบันทึกโดยไม่ได้เปลี่ยนอะไร
    only_status = len(changes) == 1 and changes[0].startswith('การใช้งาน')
    return {
        'action': activity.ACTION_PHASE_TOGGLE if only_status else activity.ACTION_PHASE_UPDATE,
        'ref_text': after.get('Phase_type'),
        'detail': '\n'.join(changes),
    }


# --------------------------------------------------------------------------
# นำข้อมูลออก (ดาวน์โหลด Excel / ส่งออกมิเตอร์) -- ไม่มีข้อมูลเปลี่ยน ตัดสินจากว่าส่งไฟล์กลับ
# --------------------------------------------------------------------------
def _download_build(request, kwargs, before, response):
    if not _is_attachment(response):
        return None
    post = request.POST
    month, year = post.get('month'), post.get('year')
    selected = len(post.getlist('selected_rows'))
    return {
        'action': activity.ACTION_DOWNLOAD_EXCEL,
        'ref_text': f'{month}/{year}' if month and year else None,
        'detail': f'ดาวน์โหลด Excel รอบบิล {month or "-"}/{year or "-"} · เลือก {selected} แถว',
    }


def _invoice_print_build(request, kwargs, before, response):
    """เปิดหน้าพิมพ์ใบแจ้งหนี้สำเร็จ -- view ฝากเลขตั้งหนี้ SAP ที่แสดงไว้ใน activity_result"""
    if response.status_code != 200:
        return None
    result = _result(request)
    docs = result.get('invoice_docs') or []
    if not docs:
        return None
    # ใบแจ้งหนี้หนึ่งใบรวมได้หลายเลขเอกสาร SAP (สัญญา + วันที่ตั้งหนี้)
    count = result.get('invoice_count') or len(docs)
    shown = ', '.join(docs[:20]) + (f' และอีก {len(docs) - 20} เลข' if len(docs) > 20 else '')
    return {
        'action': activity.ACTION_INVOICE_PRINT,
        'ref_text': docs[0] if len(docs) == 1 else f'{count} ใบ',
        'detail': f'พิมพ์ใบแจ้งหนี้ {count} ใบ\nเลขเอกสาร SAP {shown}',
    }


def _export_build(request, kwargs, before, response):
    if not _is_attachment(response):
        return None
    type_filter = request.GET.get('type', 'all')
    type_label = {'9': 'เฉพาะน้ำ', '8': 'เฉพาะไฟ'}.get(type_filter, 'ทุกประเภท')
    search = (request.GET.get('q') or '').strip()
    detail = f'ส่งออกมิเตอร์เป็น Excel · {type_label}'
    if search:
        detail += f' · ค้นหา "{search[:100]}"'   # คำค้นยาวต้องไม่ดัน IP ท้ายข้อความหลุด
    return {
        'action': activity.ACTION_EXPORT_METERS,
        'ref_text': search or None,
        'detail': detail,
    }


def _dishwash_build(request, kwargs, before, response):
    """บันทึกค่าล้างจาน -- view ฝากผล save_dishwash_month ไว้ (เฉพาะที่เขียนจริง)"""
    if not _is_redirect(response):
        return None
    result = _result(request)
    saved = result.get('dishwash') or {}
    parts = []
    for key, label in (('created', 'เพิ่ม'), ('updated', 'แก้'), ('deleted', 'ลบ')):
        for item in saved.get(key) or []:
            amount = item.get('amount')
            code = item.get('contract_code') or item.get('contract_id')
            text = f'{code} {amount:,.2f}' if amount is not None else str(code)
            if key == 'updated' and item.get('old_amount') is not None:
                text = f"{item.get('contract_code')} {item['old_amount']:,.2f} → {amount:,.2f}"
            parts.append(f'{label} {text}')
    if not parts:
        return None
    changed = [i for key in ('created', 'updated', 'deleted') for i in saved.get(key) or []]
    period = f"{result.get('month')}/{result.get('year_be')}"
    return {
        'action': activity.ACTION_DISHWASH_SAVE,
        'ref_text': f'รอบบิล {period} · {len(changed)} สัญญา',
        'contract_id': changed[0]['contract_id'] if len(changed) == 1 else None,
        'detail': f'บันทึกค่าล้างจาน รอบบิล {period}\n' + '\n'.join(parts),
    }


def _view_as_build(request, kwargs, before, response):
    """ผู้ดูแลระบบเริ่ม/เลิกดูในมุมมองกลุ่ม -- view ฝากชื่อกลุ่มไว้เมื่อทำสำเร็จ"""
    result = _result(request)
    name = result.get('group_name')
    if not name or not _is_redirect(response):
        return None
    if request.resolver_match.url_name == 'view_as_start':
        menus = ', '.join(result.get('menu_labels') or []) or '-'
        return {'action': activity.ACTION_VIEW_AS_START, 'ref_text': name,
                'detail': f'เริ่มดูในมุมมองกลุ่ม "{name}" (อ่านอย่างเดียว)\nเมนูของกลุ่ม: {menus}'}
    return {'action': activity.ACTION_VIEW_AS_STOP, 'ref_text': name,
            'detail': f'เลิกดูในมุมมองกลุ่ม "{name}" กลับเป็นสิทธิ์ผู้ดูแลระบบ'}


def _ct_master_build(request, kwargs, before, response):
    text = _result(request).get('ct')
    if not text or not _is_redirect(response):
        return None
    return {'action': activity.ACTION_CT_MASTER_SAVE, 'ref_text': text, 'detail': f'อัตรา CT: {text}'}


def _permission_build(request, kwargs, before, response):
    """ผู้ดูแลระบบแก้สิทธิ์เมนูตามกลุ่ม -- บรรทัดละหนึ่งช่องที่เปลี่ยนจริง ไม่ลงถ้าไม่มีอะไรเปลี่ยน"""
    changes = _result(request).get('permission_changes') or []
    if not changes or not _is_redirect(response):
        return None
    lines = [f"{'ให้สิทธิ์' if c['grant'] else 'ถอนสิทธิ์'} {c['group_name']} → {c['menu_label']}" for c in changes]
    groups = sorted({c['group_name'] for c in changes})
    return {'action': activity.ACTION_PERMISSION_SAVE,
            'ref_text': f"{len(changes)} จุด · {', '.join(groups)}"[:200],
            'detail': '\n'.join(lines)}


def _announce_build(request, kwargs, before, response):
    """ตั้ง/ยกเลิกประกาศปิดปรับปรุง -- view ฝากสรุปไว้เมื่อทำสำเร็จ (ยกเลิกตอนไม่มีประกาศไม่ลง)"""
    text = _result(request).get('announce')
    if not text or not _is_redirect(response):
        return None
    return {'action': activity.ACTION_ANNOUNCE_SAVE, 'ref_text': text[:200], 'detail': text}


# --------------------------------------------------------------------------
# POST ที่ไม่อยู่ในตารางลงทะเบียน -> ลงเป็น "การดำเนินการอื่น" (กันเมนูใหม่หลุดเงียบ)
# --------------------------------------------------------------------------
def _fallback_build(request, kwargs, before, response):
    if not (_is_redirect(response) or _is_attachment(response)):
        return None
    name = request.resolver_match.url_name if request.resolver_match else '-'
    return {
        'action': activity.ACTION_OTHER,
        'ref_text': name,
        'detail': f'{request.method} {request.path} (ยังไม่ได้ลงทะเบียนใน middleware)',
    }


# ตารางลงทะเบียน: ชื่อ URL -> วิธีดึงข้อมูลก่อน (before) + วิธีประกอบ log หลังทำงาน (build)
# เมนูใหม่ที่ต้องการรายละเอียดเฉพาะ ให้เพิ่มที่นี่
def _space_period_build(request, kwargs, before, response):
    result = _result(request)
    period = result.get('space_period')
    action = result.get('period_action')
    if not _is_redirect(response) or not period or action not in ('close', 'close_early', 'reopen'):
        return None
    label = {'close': 'ปิดรอบข้อมูลพื้นที่และร้านค้า', 'close_early': 'ปิดรอบข้อมูลพื้นที่และร้านค้าก่อนกำหนด',
             'reopen': 'เปิดรอบข้อมูลพื้นที่และร้านค้าให้แก้ไข'}[action]
    if action == 'close_early':
        label += f" เหตุผล: {result.get('period_reason', '')}"
    return {'action': activity.ACTION_OTHER, 'ref_text': str(period), 'detail': f'{label} รอบ {period}'}


REGISTRY = {
    'space_profile_preview': {'methods': ('POST',), 'before': None, 'build': _space_period_build},
    'system_settings': {'methods': ('POST',), 'before': None, 'build': _space_period_build},
    'meter_new':      {'methods': ('POST',), 'before': _meter_form_before, 'build': _meter_form_build},
    'meter_edit':     {'methods': ('POST',), 'before': _meter_form_before, 'build': _meter_form_build},
    'edit_meter':     {'methods': ('POST',), 'before': _edit_meter_before, 'build': _edit_meter_build},
    'phase_new':      {'methods': ('POST',), 'before': _phase_before,      'build': _phase_build},
    'phase_edit':     {'methods': ('POST',), 'before': _phase_before,      'build': _phase_build},
    'download_excel': {'methods': ('POST',), 'before': None, 'build': _download_build, 'client': True},
    'export_meters':  {'methods': ('GET',),  'before': None, 'build': _export_build, 'client': True},
    'invoice_print':  {'methods': ('GET',),  'before': None, 'build': _invoice_print_build},
    'dishwash':       {'methods': ('POST',), 'before': None, 'build': _dishwash_build},
    'view_as_start':  {'methods': ('POST',), 'before': None, 'build': _view_as_build},
    'view_as_stop':   {'methods': ('POST',), 'before': None, 'build': _view_as_build},
    'ct_master': {'methods': ('POST',), 'before': None, 'build': _ct_master_build},
    'group_permissions': {'methods': ('POST',), 'before': None, 'build': _permission_build},
    'maintenance_announce': {'methods': ('POST',), 'before': None, 'build': _announce_build},
}
FALLBACK = {'methods': ('POST',), 'before': None, 'build': _fallback_build}


class ActivityLogMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        state = getattr(request, '_activity_state', None)
        if state:
            try:
                self._finish(request, response, state)
            except Exception:
                logger.exception('ActivityLogMiddleware: ประกอบ/เขียน log ไม่สำเร็จ')
        return response

    def process_view(self, request, view_func, view_args, view_kwargs):
        request._activity_state = None
        try:
            request._activity_state = self._start(request, view_kwargs)
        except Exception:
            logger.exception('ActivityLogMiddleware: เก็บข้อมูลก่อนทำงานไม่สำเร็จ')
        return None

    @staticmethod
    def _start(request, kwargs):
        match = request.resolver_match
        if not match or not match.url_name or match.url_name in EXCLUDE:
            return None
        if not request.user.is_authenticated:
            return None

        spec = REGISTRY.get(match.url_name)
        if spec is None:
            if request.method != 'POST':
                return None
            spec = FALLBACK
        elif request.method not in spec['methods']:
            return None

        before = spec['before'](request, kwargs) if spec['before'] else None
        return {'spec': spec, 'before': before, 'kwargs': kwargs}

    @staticmethod
    def _finish(request, response, state):
        if response.status_code >= 400:
            return
        data = state['spec']['build'](request, state['kwargs'], state['before'], response)
        if not data:
            return
        action = data.pop('action')
        if state['spec'].get('client'):   # นำข้อมูลออก: เก็บที่มาไว้สืบย้อน ผู้ที่ไม่ใช่ผู้ดูแลไม่เห็นบรรทัดนี้ (views/activity_log.py)
            data['detail'] += f'\n{client_text(request)}'
        activity.log_activity_safe(action, request.user.get_username(), **data)
