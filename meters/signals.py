# meters/signals.py
"""บันทึกการเข้า/ออกระบบลง Contract_activity_log (middleware ข้าม login/logout อยู่แล้ว)"""
import ipaddress
import logging

from django.contrib.auth.signals import (
    user_logged_in, user_logged_out, user_login_failed,
)
from django.dispatch import receiver

from .maintenance import LOCALHOST_IPS
from .scan_guard import client_text, network_label
from .services import activity_log as activity

logger = logging.getLogger(__name__)


def _ip(request):
    return (request.META.get('REMOTE_ADDR') if request is not None else None) or '-'


def _network(ip):
    """วงเครือข่าย (/24, IPv6 /64) -- IP ในตึกเดียวกันเปลี่ยนได้ทุกวัน เทียบทั้งเลขจะเตือนผิดตลอด"""
    try:
        address = ipaddress.ip_address(ip)
    except ValueError:
        return None
    return ipaddress.ip_network((address, 24 if address.version == 4 else 64), strict=False)


def _check_login_place(request, username):
    """จำครั้งก่อนไว้ให้เจ้าของบัญชีดู และบันทึกถ้ามาจากเครือข่ายที่บัญชีนี้ไม่เคยใช้ -- พลาดได้ ไม่กระทบการล็อกอิน"""
    try:
        history = activity.fetch_login_history(username)
    except Exception:
        logger.exception('อ่านประวัติล็อกอินไม่สำเร็จ')
        return
    if not history:   # ครั้งแรก ไม่มีอะไรให้เทียบ
        return
    last_ip, last_at = history[0]
    request.session['cms_previous_login'] = f'{last_at:%d/%m} {last_at:%H:%M} น. · {last_ip}'
    ip = _ip(request)
    network = _network(ip)
    if network and ip not in LOCALHOST_IPS and network not in {_network(old) for old, _ in history}:
        activity.log_activity_safe(
            activity.ACTION_LOGIN_UNUSUAL, username, ref_text=username,
            detail=(f'บัญชีนี้ไม่เคยเข้าจากเครือข่ายนี้ใน {activity.LOGIN_HISTORY_DAYS} วัน · ครั้งก่อนจาก {last_ip}'
                    f' · ควรถามเจ้าของบัญชี ถ้าไม่ใช่ให้เปลี่ยนรหัสผ่าน Buasri · {network_label(ip)} · IP {ip}'))


@receiver(user_logged_in)
def _on_login(sender, request, user, **kwargs):
    _check_login_place(request, user.get_username())   # ต้องก่อนบันทึกครั้งนี้
    activity.log_activity_safe(
        activity.ACTION_LOGIN, user.get_username(), ref_text=user.get_username(),
        detail=f'เข้าสู่ระบบ · {client_text(request)}',
    )


@receiver(user_logged_out)
def _on_logout(sender, request, user, **kwargs):
    if user is None:
        return
    activity.log_activity_safe(
        activity.ACTION_LOGOUT, user.get_username(), ref_text=user.get_username(),
        detail=f'ออกจากระบบ · IP {_ip(request)}',
    )


@receiver(user_login_failed)
def _on_login_failed(sender, credentials, request=None, **kwargs):
    name = (credentials or {}).get('username') or '(ไม่ระบุ)'
    activity.log_activity_safe(
        activity.ACTION_LOGIN_FAILED, str(name)[:50], ref_text=str(name),
        detail=f'เข้าสู่ระบบไม่สำเร็จ · {client_text(request)}',
    )


def log_login_event(request, action, name, detail):
    """เหตุการณ์หน้าล็อกอินที่ Django ไม่มี signal ให้ (CAPTCHA ผิด, ถูกพัก) -- ห้ามส่งรหัสผ่านหรือคำตอบมาใน detail"""
    name = str(name or '').strip() or '(ไม่ระบุ)'
    activity.log_activity_safe(action, name[:50], ref_text=name, detail=f'{detail} · IP {_ip(request)}')
