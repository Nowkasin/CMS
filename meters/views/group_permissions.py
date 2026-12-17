"""
ผู้ดูแลระบบ "สิทธิ์เมนูตามกลุ่ม" -- ตารางเมนู CMS × กลุ่ม K2 ติ๊กให้/ถอนสิทธิ์ (ผู้ใช้สั่งทำ 2026-12-02)

- เข้าได้เฉพาะผู้ดูแลระบบ (ADMIN_URL_NAMES ใน permissions.py) ไม่ใช่เมนูสิทธิ์ K2
- ระหว่าง "ดูในมุมมองกลุ่ม" บันทึกไม่ได้ (middleware ปฏิเสธ POST ที่ไม่อยู่ใน VIEW_AS_ALLOWED_POST)
- เขียน K2 ผ่าน services/group_permissions.py เท่านั้น (ข้อยกเว้นของ AGENTS.md ดูรายละเอียดในไฟล์นั้น)
- ฟอร์มส่งทุกช่องที่แสดง (cells) + ช่องที่ติ๊ก (grant) + ช่องที่ติ๊กอยู่ตอนเปิดหน้า (orig)
  view ส่งเฉพาะช่องที่ผู้ใช้เปลี่ยนจากตอนเปิดหน้า -- ไม่เทียบกับ DB ตอนบันทึก ไม่งั้นช่องที่ผู้ดูแลอีกคน
  เพิ่งแก้ระหว่างนั้นจะถูกเขียนทับกลับเงียบๆ
- ผลที่บันทึกลง activity log ผ่าน log_middleware (request.activity_result)
"""
import logging

from django.conf import settings
from django.shortcuts import redirect, render
from django.urls import reverse

from ..permissions import PARENT_PERMISSIONS, PERMISSION_LABELS
from ..services import group_permissions as service

logger = logging.getLogger(__name__)

# ลำดับและหมวดเดียวกับแถบเมนูด้านข้าง (sidebar.html) -- เมนูใหม่ที่ยังไม่อยู่ในนี้ไปอยู่หมวด "เมนูอื่น"
SECTIONS = [
    ('ภาพรวม', ['dashboard_group', 'dashboard_view', 'space_dashboard_view']),
    ('งานประจำเดือน', ['excel_upload', 'dishwash_fee', 'excel_download', 'invoice_print']),
    ('สัญญาและพื้นที่', ['space_profile_view', 'contract_termination']),
    ('ตั้งค่าและข้อมูลหลัก', ['meter_management', 'phase_management', 'ct_management', 'system_settings', 'activity_log_view']),
]
GROUP_MENU_LABELS = {'dashboard_group': 'แดชบอร์ด (กลุ่มเมนู)'}


def _sections(menus):
    by_key = {m['key']: m for m in menus}
    used, out = set(), []
    for title, keys in SECTIONS:
        rows = [by_key[k] for k in keys if k in by_key]
        used.update(m['id'] for m in rows)
        if rows:
            out.append({'title': title, 'menus': rows})
    rest = [m for m in menus if m['id'] not in used]
    if rest:
        out.append({'title': 'เมนูอื่น', 'menus': rest})
    for section in out:
        for m in section['menus']:
            m['label'] = GROUP_MENU_LABELS.get(m['key']) or PERMISSION_LABELS.get(m['key']) or m['name'] or m['key']
            m['is_group'] = m['key'] in GROUP_MENU_LABELS
            m['parent_key'] = PARENT_PERMISSIONS.get(m['key'])
    return out


def _load(extra_group_id=''):
    """ตารางสิทธิ์ + กลุ่มที่เลือกเพิ่ม (ถ้ามี) -- กลุ่มผู้ดูแลระบบขึ้นก่อน"""
    matrix = service.fetch_permission_matrix()
    groups = matrix['groups']
    all_groups = service.fetch_active_groups()
    shown = {g['id'] for g in groups}
    extra = service.GUID_RE.match(extra_group_id or '') and extra_group_id.upper()
    if extra and extra not in shown:
        found = next((g for g in all_groups if g['id'] == extra), None)
        if found:
            groups.append(dict(found, added=True))
            shown.add(extra)
    admin_ids = set(getattr(settings, 'CMS_ADMIN_GROUP_IDS', []))
    groups.sort(key=lambda g: (g['id'] not in admin_ids, g['name']))
    for g in groups:
        g['is_admin'] = g['id'] in admin_ids
    return matrix, groups, [g for g in all_groups if g['id'] not in shown]


def group_permissions(request):
    error = ''
    if request.method == 'POST':
        try:
            matrix = service.fetch_permission_matrix()
            changes = []
            granted = set(request.POST.getlist('grant'))
            orig = set(request.POST.getlist('orig'))
            for cell in set(request.POST.getlist('cells')):
                gid, _, menu = cell.partition('|')
                if not service.GUID_RE.match(gid) or not menu.isdigit():
                    continue
                want = cell in granted
                if want != (cell in orig):
                    changes.append({'group_id': gid, 'menu_id': int(menu), 'grant': want})
            applied = service.save_permission_changes(changes, request.user.get_username())
            names = {m['id']: m['key'] for m in matrix['menus']}
            group_names = {g['id']: g['name'] for g in service.fetch_active_groups()} if applied else {}
            request.activity_result = {'permission_changes': [
                dict(c, menu_label=PERMISSION_LABELS.get(names.get(c['menu_id'])) or names.get(c['menu_id'])
                     or str(c['menu_id']),
                     group_name=group_names.get(c['group_id'], c['group_id'])) for c in applied]}
            return redirect(f"{reverse('group_permissions')}?saved={len(applied)}")
        except ValueError as exc:
            error = str(exc)
        except Exception:
            logger.exception('group_permissions: บันทึกไม่สำเร็จ')
            error = 'บันทึกไม่สำเร็จ -- เกิดข้อผิดพลาดจากระบบฐานข้อมูล ยังไม่มีอะไรถูกเปลี่ยน'

    try:
        matrix, groups, others = _load(request.GET.get('add', ''))
    except Exception:
        logger.exception('group_permissions: อ่านสิทธิ์ไม่สำเร็จ')
        return render(request, 'meters/group_permissions.html', {
            'load_error': 'อ่านสิทธิ์จาก K2 ไม่สำเร็จ ลองใหม่อีกครั้ง', 'sections': [], 'groups': [],
            'refresh_minutes': _refresh_minutes()})

    sections = _sections(matrix['menus'])
    key_by_id = {m['id']: m['key'] for m in matrix['menus']}
    for section in sections:
        for m in section['menus']:
            m['cells'] = []
            for g in groups:
                on = (g['id'], m['id']) in matrix['grants']
                # เมนูลูกที่ต้องมีสิทธิ์กลุ่มเมนูด้วย (เช่นแดชบอร์ด) -- เตือนเฉยๆ ไม่แก้ให้เอง
                parent_missing = on and m['parent_key'] and not any(
                    (g['id'], mid) in matrix['grants'] for mid, k in key_by_id.items() if k == m['parent_key'])
                m['cells'].append({'group': g, 'on': on, 'value': f"{g['id']}|{m['id']}",
                                   'parent_missing': parent_missing})

    saved = request.GET.get('saved')
    return render(request, 'meters/group_permissions.html', {
        'sections': sections,
        'groups': groups,
        'other_groups': others,
        'error': error,
        'saved': int(saved) if saved and saved.isdigit() else None,
        'load_error': '',
        'refresh_minutes': _refresh_minutes(),
    })


def _refresh_minutes():
    """สิทธิ์ใน Session ถูกดึงใหม่ทุก CMS_ACCESS_REFRESH_SECONDS -- ข้อความบนหน้าต้องตรงกับค่านี้"""
    return max(1, getattr(settings, 'CMS_ACCESS_REFRESH_SECONDS', 600) // 60)
