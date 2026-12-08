from .access_control import is_cms_admin as can_manage_settings


def cms_ui(request):
    from .permissions import effective_permissions
    session = getattr(request, 'session', {})
    return {
        'cms_can_manage_settings': can_manage_settings(request),
        'cms_effective_permissions': effective_permissions(session.get('cms_permissions', {})),
    }
from django.conf import settings

from .permissions import VIEW_AS_KEY, can_announce, is_cms_admin


def cms_environment(request):
    """
    ค่าที่แถบบนใช้ทุกหน้า
    - cms_environment: ชื่อสภาพแวดล้อม (เช่น DEV) ว่าง = Production ไม่แสดงป้าย
    - cms_is_admin: ผู้ใช้อยู่ในกลุ่ม CMS_ADMIN_GROUP_IDS (อ่านจาก session cms_groups ที่ได้ตอนล็อกอิน)
      ใช้แสดงป้ายและทางเข้าหน้า "ดูในมุมมองกลุ่ม" เท่านั้น สิทธิ์เข้าเมนูยังตรวจจาก cms_permissions
    - cms_group_names: ชื่อกลุ่มทั้งหมดของผู้ใช้ สำหรับ tooltip
    - cms_view_as: กลุ่มที่ผู้ดูแลระบบกำลังจำลองสิทธิ์อยู่ ({'id','name',...}) หรือ None
    """
    session = getattr(request, 'session', None)
    if session is None:
        return {'cms_environment': getattr(settings, 'CMS_ENVIRONMENT', '')}
    groups = session.get('cms_groups') or []
    return {
        'cms_environment': getattr(settings, 'CMS_ENVIRONMENT', ''),
        'cms_is_admin': is_cms_admin(session),
        'cms_can_announce': can_announce(session),
        'cms_group_names': ', '.join(str(g.get('name') or '').strip() for g in groups if g.get('name')),
        'cms_view_as': session.get(VIEW_AS_KEY),
    }


def cms_announcement(request):
    """แถบประกาศปิดปรับปรุงล่วงหน้า (partials/maintenance_announce.html) -- อ่านไฟล์ ไม่แตะฐานข้อมูล"""
    from .maintenance import announcement
    return {'cms_announcement': announcement()}
