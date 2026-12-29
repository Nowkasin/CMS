"""ศูนย์กลาง mapping ระหว่างสิทธิ์เมนู K2 กับ URL ของ Django"""

PERMISSION_HOME_ROUTES = (
    ('meter_management', 'meter_list'),
    ('excel_upload', 'step1'),
    ('excel_download', 'download_form'),
    ('phase_management', 'phase_list'),
    ('ct_management', 'ct_master'),
    ('dashboard_view', 'dashboard'),
    ('contract_termination', 'termination_search'),
    ('activity_log_view', 'activity_log'),
    ('space_profile_view', 'space_profile_preview'),
    ('space_dashboard_view', 'space_dashboard'),
    ('invoice_print', 'invoice_search'),
    ('dishwash_fee', 'dishwash'),
)

PERMISSION_LABELS = {
    'dashboard_group': 'แดชบอร์ด',
    'space_dashboard_view': 'ภาพรวมพื้นที่เช่า',
    'meter_management': 'จัดการมิเตอร์',
    'excel_upload': 'อัปโหลดไฟล์',
    'excel_download': 'ดาวน์โหลด Excel',
    'phase_management': 'จัดการระบบไฟฟ้า',
    'ct_management': 'อัตรา CT',
    'dashboard_view': 'ข้อมูลมิเตอร์',
    'contract_termination': 'ยกเลิกสัญญา',
    'activity_log_view': 'ประวัติการใช้งาน',
    'space_profile_view': 'ข้อมูลพื้นที่และร้านค้า',
    'system_settings': 'ตั้งค่าระบบ',
    'invoice_print': 'ใบแจ้งหนี้',
    'dishwash_fee': 'ค่าล้างจาน',
}

URL_PERMISSION_MAP = {
    'space_dashboard': 'space_dashboard_view',
    'space_profile_preview': 'space_profile_view',
    'space_profile_detail': 'space_profile_view',
    'space_period_comparison': 'space_profile_view',
    # นำเข้า Excel ทุกขั้นใช้สิทธิ์เดียวกัน เพื่อไม่ให้ข้ามขั้นด้วย URL โดยตรง
    'step1': 'excel_upload',
    'step2': 'excel_upload',
    'step3': 'excel_upload',
    'step4': 'excel_upload',
    'restart': 'excel_upload',
    'upload_demo': 'excel_upload',

    'dashboard': 'dashboard_view',
    'dashboard_legacy': 'dashboard_view',
    'edit_meter': 'dashboard_view',
    'export_meters': 'dashboard_view',

    'termination_search': 'contract_termination',
    'termination_detail': 'contract_termination',
    'termination_toggle': 'contract_termination',
    'termination_toggle_all': 'contract_termination',
    'termination_delete': 'contract_termination',
    'termination_close_meters': 'contract_termination',

    'activity_log': 'activity_log_view',

    'download_form': 'excel_download',
    'download_excel': 'excel_download',

    'meter_list': 'meter_management',
    'meter_new': 'meter_management',
    'meter_edit': 'meter_management',

    'phase_list': 'phase_management',
    'ct_master': 'ct_management',
    'phase_new': 'phase_management',
    'phase_edit': 'phase_management',

    'invoice_search': 'invoice_print',
    'invoice_print': 'invoice_print',

    'dishwash': 'dishwash_fee',
}

# static_files = ไฟล์ CSS/ฟอนต์/รูปที่ waitress ส่งผ่าน Django บนเซิร์ฟเวอร์ (config/urls.py) หน้าล็อกอินต้องใช้
PUBLIC_URL_NAMES = frozenset({'login', 'logout', 'no_permission', 'static_files'})
# หน้าที่เปิดได้เมื่อมีสิทธิ์อย่างน้อยหนึ่งเมนู (ไม่ผูกกับเมนูใดเมนูหนึ่ง)
# help = คู่มือการใช้งาน -- เนื้อหาในหน้ากรองตามสิทธิ์อีกชั้น (views/help.py)
# session_keepalive = ปุ่ม "ใช้งานต่อ" ในคำเตือนก่อนหมดเวลา (ไม่แตะข้อมูลธุรกิจ แค่ต่ออายุ session)
HOME_URL_NAMES = frozenset({'home', 'help', 'session_keepalive'})


PARENT_PERMISSIONS = {
    'dashboard_view': 'dashboard_group',
    'space_dashboard_view': 'dashboard_group',
}


def has_menu_permission(permissions, key):
    parent = PARENT_PERMISSIONS.get(key)
    return bool(permissions.get(key) and (not parent or permissions.get(parent)))


def effective_permissions(permissions):
    return {key: True for key in permissions if has_menu_permission(permissions, key)}


def first_allowed_url_name(permissions):
    """คืน URL name แรกตามลำดับเมนูที่ผู้ใช้ได้รับสิทธิ์"""
    for permission, url_name in PERMISSION_HOME_ROUTES:
        if has_menu_permission(permissions, permission):
            return url_name
    return None


def permission_home_url(permissions):
    """URL ของเมนูแรกที่มีสิทธิ์ -- ไม่มีสิทธิ์เมนูใดเลยไปหน้า no_permission"""
    from django.urls import reverse

    return reverse(first_allowed_url_name(permissions) or 'no_permission')


# เวลาตรวจสิทธิ์ล่าสุดใน session -- ใช้คู่กับ CMS_ACCESS_REFRESH_SECONDS ใน settings
ACCESS_CHECKED_AT_KEY = 'cms_access_checked_at'


def store_access_in_session(session, access):
    """
    เก็บตัวตน/กลุ่ม/สิทธิ์เมนูจาก fetch_user_access() ลง session

    ใช้ทั้งตอนล็อกอิน และตอน CMSMenuPermissionMiddleware ดึงสิทธิ์ใหม่จาก K2 เป็นระยะ
    (key ใน session เหล่านี้ถูกอ่านโดย sidebar/top nav และ middleware -- ห้ามเปลี่ยนชื่อ)
    """
    import time

    session['cms_person_id'] = access.get('person_id') or ''
    session['cms_display_name'] = access.get('display_name') or ''
    session['cms_groups'] = access.get('groups') or []
    session['cms_dept_code'] = access.get('dept_code') or ''
    session['cms_has_access'] = bool(access.get('has_cms_access'))
    session['cms_menus'] = access.get('menus') or []
    session['cms_menu_ids'] = access.get('menu_ids') or []
    session['cms_permissions'] = hide_unit_menus(session, access.get('permissions') or {})
    session['cms_home_url'] = permission_home_url(session['cms_permissions'])
    session[ACCESS_CHECKED_AT_KEY] = int(time.time())


# --------------------------------------------------------------------------
# "ดูในมุมมองกลุ่ม" (ผู้ดูแลระบบจำลองสิทธิ์เมนูของกลุ่ม K2 อื่น แบบอ่านอย่างเดียว)
#
# ระหว่างจำลอง cms_permissions / cms_home_url เป็นของกลุ่มที่เลือก ส่วนของจริงพักไว้ที่
# VIEW_AS_REAL_KEY -- cms_groups ไม่ถูกแตะ จึงตรวจความเป็นผู้ดูแลจากกลุ่มจริงได้ตลอด
# CMSMenuPermissionMiddleware ปฏิเสธทุก POST ระหว่างจำลอง ยกเว้น VIEW_AS_ALLOWED_POST
# --------------------------------------------------------------------------
VIEW_AS_KEY = 'cms_view_as'            # {'id', 'name', 'permissions'} ของกลุ่มที่จำลอง
VIEW_AS_REAL_KEY = 'cms_view_as_real'  # {'permissions', 'home_url'} ของจริงก่อนจำลอง
# หน่วยงานที่จำลองได้ (ผู้ใช้สั่ง 2026-12-14) -- ไม่ใส่ = เห็นทุกหน่วยงานแบบผู้ดูแลเหมือนเดิม
VIEW_AS_UNITS = {'PHY': 'กายภาพ', 'SUS': 'ยั่งยืน', 'NONE': 'ไม่มีหน่วยงาน'}
# หน้าเฉพาะผู้ดูแลระบบ -- ตรวจจากกลุ่มจริง ไม่ใช่สิทธิ์เมนู (จึงเปิดได้แม้กำลังจำลองกลุ่มอื่น)
ADMIN_URL_NAMES = frozenset({'view_as', 'view_as_start', 'view_as_stop', 'group_permissions', 'reading_unlock'})
# หน้าของฝ่ายบริหารข้อมูล -- ผู้ดูแลระบบที่อยู่หน่วยงาน CMS_ANNOUNCE_DEPT_CODES เท่านั้น
# ประกาศปิดปรับปรุง (ผู้ใช้สั่ง 2026-12-08) และคำสั่ง SQL ของระบบ (ผู้ใช้สั่ง 2026-12-25)
ANNOUNCE_URL_NAMES = frozenset({'maintenance_announce', 'sql_flows', 'sql_object_code'})
VIEW_AS_ALLOWED_POST = frozenset({'view_as_start', 'view_as_stop', 'logout', 'session_keepalive'})


def is_cms_admin(session):
    """ผู้ใช้อยู่ในกลุ่ม settings.CMS_ADMIN_GROUP_IDS หรือไม่ (จาก cms_groups ที่ได้ตอนล็อกอิน)"""
    from django.conf import settings

    admin_ids = set(getattr(settings, 'CMS_ADMIN_GROUP_IDS', []))
    return any(str(g.get('id', '')).upper() in admin_ids for g in session.get('cms_groups') or [])


def can_announce(session):
    """เปิดหน้าของฝ่ายบริหารข้อมูลได้ไหม (ANNOUNCE_URL_NAMES): กลุ่มผู้ดูแลจริง + หน่วยงานจากข้อมูลบุคลากร (cms_dept_code)"""
    from django.conf import settings

    return is_cms_admin(session) and session.get('cms_dept_code') in settings.CMS_ANNOUNCE_DEPT_CODES


def editable_owner_units(session):
    """
    หน่วยงานเจ้าของมิเตอร์ (PHY/SUS) ที่ผู้ใช้แก้ค่าการคิดเงินได้ -- ผู้ดูแลระบบได้ทุกหน่วย
    คนอื่นได้ตามรหัสหน่วยงาน (cms_dept_code) ใน CMS_OWNER_DEPT_CODES ไม่ตรงเลย = แก้ไม่ได้
    """
    from django.conf import settings

    units = settings.CMS_OWNER_DEPT_CODES
    simulated = (session.get(VIEW_AS_KEY) or {}).get('unit')
    if simulated in VIEW_AS_UNITS:
        return {simulated} & set(units)
    if is_cms_admin(session):
        return set(units)
    dept = session.get('cms_dept_code') or ''
    return {unit for unit, codes in units.items() if dept and dept in codes}


def owner_scope(session):
    """
    หน่วยงานของมิเตอร์ที่ผู้ใช้เห็นในรายการ/แดชบอร์ด/ดาวน์โหลด/นำเข้า (ผู้ใช้สั่ง 2026-12-14)
    None = ไม่กรอง (ผู้ดูแลระบบ) ส่วนคนอื่นได้ set ตามหน่วยงาน -- set ว่าง = ไม่เห็นมิเตอร์เลย
    """
    simulated = (session.get(VIEW_AS_KEY) or {}).get('unit') in VIEW_AS_UNITS
    return None if is_cms_admin(session) and not simulated else editable_owner_units(session)


# เมนูที่ซ่อนตามฝ่าย (ผู้ใช้สั่ง 2026-12-14: กายภาพไม่เห็นอัตรา CT) -- ตัดจากสิทธิ์ K2 ไม่ได้เพิ่มให้
UNIT_HIDDEN_MENUS = {'PHY': frozenset({'ct_management'})}


def hide_unit_menus(session, permissions):
    """
    ตัดเมนูใน UNIT_HIDDEN_MENUS ตามหน่วยงานของผู้ใช้ (owner_scope) -- ผู้ดูแลระบบ/ไม่มีหน่วยงานไม่ถูกตัด
    อยู่หลายหน่วยงาน = ตัดเฉพาะเมนูที่ทุกหน่วยงานของเขาซ่อน
    """
    scope = owner_scope(session)
    if not scope:
        return dict(permissions)
    hidden = frozenset.intersection(*(UNIT_HIDDEN_MENUS.get(u, frozenset()) for u in scope))
    return {key: value for key, value in permissions.items() if key not in hidden}


def start_view_as(session, group, unit=''):
    """
    เริ่มจำลองสิทธิ์ของ group ({'id','name','permissions'}) -- เรียกซ้ำเพื่อเปลี่ยนกลุ่มได้
    unit = คีย์ใน VIEW_AS_UNITS เพื่อจำลองหน่วยงานเจ้าของมิเตอร์ด้วย (ค่าอื่น = ทุกหน่วยงาน)
    """
    if VIEW_AS_KEY not in session:
        session[VIEW_AS_REAL_KEY] = {
            'permissions': session.get('cms_permissions') or {},
            'home_url': session.get('cms_home_url') or '',
        }
    session[VIEW_AS_KEY] = {'id': group['id'], 'name': group['name'],
                            'permissions': dict(group['permissions'])}
    if unit in VIEW_AS_UNITS:
        session[VIEW_AS_KEY].update(unit=unit, unit_label=VIEW_AS_UNITS[unit])
    session['cms_permissions'] = hide_unit_menus(session, group['permissions'])
    session['cms_home_url'] = permission_home_url(session['cms_permissions'])


def stop_view_as(session):
    """คืนสิทธิ์จริง -- คืนชื่อกลุ่มที่เคยจำลอง (None ถ้าไม่ได้จำลองอยู่)"""
    current = session.pop(VIEW_AS_KEY, None)
    real = session.pop(VIEW_AS_REAL_KEY, None)
    if real is not None:
        session['cms_permissions'] = real.get('permissions') or {}
        session['cms_home_url'] = real.get('home_url') or permission_home_url(session['cms_permissions'])
    return current['name'] if current else None


def reapply_view_as(session):
    """
    เรียกหลัง store_access_in_session ตอนดึงสิทธิ์ใหม่จาก K2 เป็นระยะ
    ไม่อย่างนั้นสิทธิ์จะเด้งกลับเป็นของจริงกลางคัน -- เก็บสิทธิ์ใหม่ไว้เป็น "ของจริง" แล้วจำลองต่อ
    ถ้าไม่ได้เป็นผู้ดูแลระบบแล้ว ให้เลิกจำลองทันที
    """
    current = session.get(VIEW_AS_KEY)
    if not current:
        return
    if not is_cms_admin(session):
        session.pop(VIEW_AS_KEY, None)
        session.pop(VIEW_AS_REAL_KEY, None)
        return
    session[VIEW_AS_REAL_KEY] = {
        'permissions': session.get('cms_permissions') or {},
        'home_url': session.get('cms_home_url') or '',
    }
    session['cms_permissions'] = hide_unit_menus(session, current['permissions'])
    session['cms_home_url'] = permission_home_url(session['cms_permissions'])
