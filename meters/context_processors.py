import logging

from django.core.cache import cache

from .access_control import is_cms_admin as can_manage_settings


def cms_ui(request):
    from .permissions import effective_permissions
    session = getattr(request, 'session', {})
    return {
        'cms_can_manage_settings': can_manage_settings(request),
        'cms_effective_permissions': effective_permissions(session.get('cms_permissions', {})),
    }
from django.conf import settings

from .permissions import VIEW_AS_KEY, can_announce, is_cms_admin, owner_scope
from .services import activity_log as activity
from .utils import thai_datetime

logger = logging.getLogger(__name__)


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
        'cms_owner_scope_note': _owner_scope_note(session),
        # แสดงป้ายหน่วยงานรายมิเตอร์เฉพาะคนที่เห็นมากกว่าหนึ่งหน่วยงาน -- คนหน่วยงานเดียวเห็นซ้ำทุกแถวไม่มีประโยชน์
        'cms_multi_unit': _multi_unit(session),
        'cms_unit_label': _unit_label(session),
        # บรรทัดท้ายเมนูบัญชีทรงบิล: ไม่ใช้งานเกินกี่ชั่วโมงแล้วหลุด (session หมดอายุนับจากครั้งล่าสุดที่ session ถูกบันทึก)
        'cms_session_hours': settings.SESSION_COOKIE_AGE // 3600,
        'cms_session_seconds': settings.SESSION_COOKIE_AGE,
    }


def _unit_label(session):
    """ป้ายหน่วยงานในหัวลิ้นชักมือถือ (drawer_user.html) -- ผู้ดูแล/ไม่มีหน่วยงาน = '' (ป้ายบทบาทบอกอยู่แล้ว)"""
    from .services.billing import OWNER_LABELS
    return ' · '.join(OWNER_LABELS[u] for u in sorted(owner_scope(session) or ()))


def _multi_unit(session):
    scope = owner_scope(session)
    return scope is None or len(scope) > 1


def _owner_scope_note(session):
    """ข้อความใต้รายการมิเตอร์ที่ว่าง บอกว่ากรองตามหน่วยงาน (partials/owner_scope_note.html) -- ผู้ดูแล = ''"""
    from .services.billing import OWNER_LABELS
    scope = owner_scope(session)
    if scope is None:
        return ''
    if not scope:
        return ('บัญชีนี้ไม่ได้อยู่ในส่วนพัฒนากายภาพหรือส่วนพัฒนาความยั่งยืน จึงไม่เห็นมิเตอร์ '
                'ถ้าต้องใช้งานเมนูนี้ ติดต่อผู้ดูแลระบบ')
    return 'แสดงเฉพาะมิเตอร์ของ' + ' และ'.join(OWNER_LABELS[u] for u in sorted(scope))


def cms_announcement(request):
    """แถบประกาศปิดปรับปรุงล่วงหน้า (partials/maintenance_announce.html) -- อ่านไฟล์ ไม่แตะฐานข้อมูล"""
    from .maintenance import announcement
    return {'cms_announcement': announcement()}


def alert_seen_key(user):
    return f'cms-alert-seen:{user.get_username()}'


def cms_security_alerts(request):
    """แถบเตือนผู้ดูแลระบบ (partials/security_alerts.html) -- หายเมื่อเปิดหน้าประวัติแล้ว (views/activity_log.py จดเลขล่าสุดไว้)"""
    session = getattr(request, 'session', None)
    if session is None or not is_cms_admin(session) or session.get(VIEW_AS_KEY):
        return {}
    alerts = cache.get('cms-security-alerts')
    if alerts is None:
        try:
            alerts = activity.fetch_security_alerts()
        except Exception:   # ฐานข้อมูลสะดุดต้องไม่ทำให้ทุกหน้าของผู้ดูแลล้ม
            logger.exception('อ่านเหตุการณ์ความปลอดภัยไม่สำเร็จ')
            alerts = []
        cache.set('cms-security-alerts', alerts, 60)
    seen = cache.get(alert_seen_key(request.user)) or 0
    return {'cms_security_alerts': [{**a, 'at': thai_datetime(a['at'])} for a in alerts if a['id'] > seen]}
