import logging
import threading
import unicodedata
from urllib.parse import urlsplit

from django.conf import settings
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_not_required
from django.contrib.auth.forms import AuthenticationForm
from django.core.cache import cache
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.urls import Resolver404, resolve, reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.csrf import csrf_failure as default_csrf_failure
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_POST

from .. import scan_guard
from ..captcha import check_challenge, form_stamp, looks_automated, new_challenge
from ..maintenance import LOCALHOST_IPS
from ..services import activity_log as activity
from ..signals import log_login_event
from ..permissions import (
    URL_PERMISSION_MAP,
    permission_home_url as _permission_home_url,
    store_access_in_session,
    has_menu_permission,
    first_allowed_url_name,
)

logger = logging.getLogger(__name__)


def _safe_next_url(request):
    permissions = request.session.get('cms_permissions', {})
    if not permissions:
        return reverse('no_permission')

    next_url = request.POST.get('next') or request.GET.get('next') or ''
    is_safe_url = url_has_allowed_host_and_scheme(
        next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    )
    if is_safe_url and next_url not in {'', '/'}:
        try:
            # resolve() รับเฉพาะ path -- เดิมส่ง next ที่มี ?query ติดมา (เช่น /download/?month=5)
            # แล้วหา URL ไม่เจอ ผู้ใช้ถูกพาไปหน้าแรกแทนหน้าที่ตั้งใจจะไป
            url_name = resolve(urlsplit(next_url).path).url_name
        except Resolver404:
            url_name = None
        required_permission = URL_PERMISSION_MAP.get(url_name)
        if required_permission and has_menu_permission(permissions, required_permission):
            return next_url
    return _permission_home_url(permissions)


# จำกัดการเดารหัสผ่าน -- ไม่มีตัวกั้น ใครก็ยิงลอง LDAP ได้ไม่จำกัด และทุกครั้งที่ล้ม
# ยังเขียน login_failed ลง Contract_activity_log ด้วย
# นับแยกทั้ง "ต่อบัญชี" และ "ต่อ IP" ใน Django cache (ค่าเริ่มต้น LocMemCache = นับต่อ process
# ถ้า Production รันหลาย worker ให้ตั้ง CACHES เป็น backend ที่แชร์กัน เช่น database/redis)
LOGIN_MAX_FAILURES_PER_USER = 5
# ต่อ IP ตั้งสูงกว่า -- ในมหาวิทยาลัยหลายเครื่องอาจออกเน็ตด้วย IP เดียวกัน (NAT/Proxy)
LOGIN_MAX_FAILURES_PER_IP = 30
LOGIN_LOCKOUT_SECONDS = 15 * 60
# ผิดครบเท่านี้ต้องตอบ CAPTCHA ก่อนระบบจึงส่งรหัสผ่านไปตรวจ -- ต่อ IP สูงกว่าด้วยเหตุผลเดียวกับข้างบน
CAPTCHA_AFTER_FAILURES_PER_USER = 3
CAPTCHA_AFTER_FAILURES_PER_IP = 10


_throttle_lock = threading.Lock()   # waitress รันหลาย thread -- กันยิงพร้อมกันให้นับไม่ทัน


def _login_throttle_keys(request, username):
    """คืน [key ต่อบัญชี, key ต่อ IP] -- ลำดับนี้ใช้คู่กับ _reserve_login_attempt"""
    ip = request.META.get('REMOTE_ADDR') or '-'
    # ฟอร์มของ Django แปลงชื่อแบบ NFKC ก่อนส่ง LDAP ต้องแปลงเหมือนกัน ไม่งั้นพิมพ์ชื่อเดิมด้วยอักษรเต็มความกว้างแล้วได้ตัวนับใหม่
    name = unicodedata.normalize('NFKC', username or '').strip().lower()
    return [f'cms-login-fail:user:{name}', f'cms-login-fail:ip:{ip}']


def _count_login(key, step):
    # ไม่ใช้ cache.incr: cache แบบไฟล์จะตั้งอายุใหม่เป็น 5 นาที (ค่าเริ่มต้น) แทน 15 นาที
    cache.set(key, max(0, (cache.get(key) or 0) + step), LOGIN_LOCKOUT_SECONDS)


def _reached(keys, per_user, per_ip):
    user_key, ip_key = keys
    return (cache.get(user_key) or 0) >= per_user or (cache.get(ip_key) or 0) >= per_ip


def _login_locked(keys):
    # เครื่องพัฒนาไม่ถูกพัก จะได้ทดสอบ CAPTCHA ต่อเนื่องได้ -- ต้องมีทั้งสองเงื่อนไข Production (DEBUG=False) จึงไม่หลุด
    if settings.DEBUG and keys[1].removeprefix('cms-login-fail:ip:') in LOCALHOST_IPS:
        return False
    return _reached(keys, LOGIN_MAX_FAILURES_PER_USER, LOGIN_MAX_FAILURES_PER_IP)


def _captcha_needed(keys):
    return ((scan_guard.under_attack() or _reached(keys, CAPTCHA_AFTER_FAILURES_PER_USER, CAPTCHA_AFTER_FAILURES_PER_IP))
            and not _login_locked(keys))


def _log_if_locked(request, keys):
    """เรียกหลังนับครั้งที่ผิด -- ครั้งถัดไปถูกกันก่อนถึงตรงนี้ จึงได้ประวัติแถวเดียวต่อการพัก"""
    if not _login_locked(keys):
        return
    minutes = LOGIN_LOCKOUT_SECONDS // 60
    if (cache.get(keys[0]) or 0) >= LOGIN_MAX_FAILURES_PER_USER:
        detail = f'พักบัญชีนี้ {minutes} นาที · ใส่รหัสผิดครบ {LOGIN_MAX_FAILURES_PER_USER} ครั้ง'
    else:
        ip = request.META.get('REMOTE_ADDR') or '-'
        detail = (f'พักทุกบัญชีจาก IP นี้ {minutes} นาที · ผิดครบ {LOGIN_MAX_FAILURES_PER_IP} ครั้ง'
                  f' · {scan_guard.describe_ip(ip)}')
    log_login_event(request, activity.ACTION_LOGIN_LOCKED, request.POST.get('username'), detail)


def _reserve_login_attempt(keys):
    """นับครั้งนี้ก่อนตรวจรหัสผ่าน -- คืน False ถ้าครบจำนวนแล้ว (ล็อกอินผ่านจึงค่อยคืนด้วย _release_login_attempt)"""
    with _throttle_lock:
        if _login_locked(keys):
            return False
        for key in keys:
            _count_login(key, 1)
        return True


def _release_login_attempt(keys):
    """ล็อกอินผ่าน: ล้างตัวนับของบัญชีนี้ ส่วนต่อ IP ลบเฉพาะครั้งนี้ ครั้งที่ผิดก่อนหน้ายังนับอยู่"""
    user_key, ip_key = keys
    with _throttle_lock:
        cache.delete(user_key)
        _count_login(ip_key, -1)


def _login_page(request, context, status=200):
    return render(request, 'meters/login.html', {**context, 'form_stamp': form_stamp()}, status=status)


@login_not_required
@never_cache   # กด Back แล้วต้องได้ฟอร์มใหม่ ไม่ใช่ token เก่าก่อนล็อกอิน
@sensitive_post_parameters('password')
def login_view(request):
    if request.user.is_authenticated:
        return redirect(
            _permission_home_url(
                request.session.get('cms_permissions', {})
            )
        )

    if request.method == 'POST' and scan_guard.is_attack_username(request.POST.get('username')):
        # ไม่ส่งไป LDAP และไม่เขียนประวัติทุกครั้ง (add_points เขียนแถวเดียวตอนบล็อก)
        scan_guard.add_points(request, scan_guard.POINTS_BAD_USERNAME)
        return _login_page(request, {
            'form': AuthenticationForm(request), 'next': '',
            'throttle_error': 'Buasri ID หรือรหัสผ่านไม่ถูกต้อง หรือบัญชีนี้ยังไม่มีสิทธิ์เข้าใช้งาน',
        })

    form = AuthenticationForm(request, data=request.POST or None)
    throttle_keys = _login_throttle_keys(request, request.POST.get('username'))
    passed = answered = False
    automated = request.method == 'POST' and looks_automated(request.POST)
    needed = request.method == 'POST' and (
        _captcha_needed(throttle_keys)
        # มีโจทย์ขึ้นบนฟอร์มแล้วต้องตรวจคำตอบเสมอ แม้รอบนี้ไม่น่าสงสัยแล้ว
        or (automated or 'captcha_id' in request.POST or 'cf-turnstile-response' in request.POST)
        and not _login_locked(throttle_keys))
    if needed:
        passed, answered = check_challenge(request.POST)
    if needed and not passed:
        if automated:
            scan_guard.count_site_attack(request)   # ไม่ถึง LDAP จึงไม่ถูกนับที่ท้ายฟังก์ชัน
        # นับต่อ IP เท่านั้น: เจ้าของบัญชีไม่ถูกพักเพราะอ่านภาพผิด แต่ขอภาพใหม่เรื่อยๆ ไม่ได้
        with _throttle_lock:
            _count_login(throttle_keys[1], 1)
        if answered:   # แค่ยังไม่ได้กรอก (รีเฟรชหน้า) ไม่ใช่ตอบผิด
            log_login_event(request, activity.ACTION_LOGIN_CAPTCHA_FAILED, request.POST.get('username'),
                            'ตอบ CAPTCHA ไม่ถูกต้องหรือหมดอายุ')
        _log_if_locked(request, throttle_keys)
        return _login_page(request, {
            'form': AuthenticationForm(request, initial={'username': request.POST.get('username')}),
            'next': request.POST.get('next') or request.GET.get('next', ''),
            'throttle_error': (
                'รหัสยืนยันไม่ถูกต้องหรือหมดอายุ กรุณากรอกรหัสผ่านและยืนยันใหม่อีกครั้ง' if answered
                else 'กรุณากรอกรหัสผ่านและยืนยันด้านล่างว่าไม่ใช่โปรแกรมอัตโนมัติ'
            ),
            'captcha': new_challenge(),
        })

    if request.method == 'POST' and not _reserve_login_attempt(throttle_keys):
        logger.warning('login blocked after repeated failures ip=%s', request.META.get('REMOTE_ADDR'))
        # ไม่เรียก form.is_valid() -> ไม่ส่งรหัสผ่านไปลอง LDAP ระหว่างถูกพักไว้
        return _login_page(
            request,
            {
                'form': AuthenticationForm(request),
                'next': request.POST.get('next') or request.GET.get('next', ''),
                'throttle_error': (
                    'เข้าสู่ระบบไม่สำเร็จหลายครั้งเกินไป กรุณารอประมาณ '
                    f'{LOGIN_LOCKOUT_SECONDS // 60} นาทีแล้วลองใหม่'
                ),
            },
            status=429,
        )

    if request.method == 'POST' and form.is_valid():
        _release_login_attempt(throttle_keys)
        user = form.get_user()
        login(request, user)
        store_access_in_session(request.session, {
            'person_id': getattr(user, 'cms_person_id', ''),
            'display_name': getattr(user, 'cms_display_name', user.username),
            'groups': getattr(user, 'cms_groups', []),
            'has_cms_access': getattr(user, 'cms_has_access', False),
            'menus': getattr(user, 'cms_menus', []),
            'menu_ids': getattr(user, 'cms_menu_ids', []),
            'permissions': getattr(user, 'cms_permissions', {}),
            # ขาดตัวนี้ = หน่วยงานว่างจนกว่าจะดึงสิทธิ์รอบถัดไป (10 นาที): เมนูประกาศหาย และกรองมิเตอร์ตามหน่วยงานผิด
            'dept_code': getattr(user, 'cms_dept_code', ''),
        })
        return redirect(_safe_next_url(request))

    if request.method == 'POST':
        scan_guard.count_site_attack(request)   # สลับ IP เดาทีละไม่กี่ครั้ง: นับรวมทุกเครื่อง
        _log_if_locked(request, throttle_keys)
    return _login_page(
        request,
        {
            'form': form,
            'next': request.POST.get('next') or request.GET.get('next', ''),
            'captcha': (new_challenge() if scan_guard.under_attack()
                        or request.method == 'POST' and _captcha_needed(throttle_keys) else None),
        },
    )


def csrf_failure(request, reason=''):
    """ส่งฟอร์มล็อกอินซ้ำ/หน้าเก่าค้าง: Django เปลี่ยน token หลังล็อกอินผ่าน ฟอร์มเดิมจึงได้ 403
    ล็อกอินอยู่แล้วพาเข้าระบบ ยังไม่ล็อกอินให้กรอกใหม่ (ไม่ประมวลผล POST ที่ token ผิด) หน้าอื่นใช้ 403 เดิม"""
    if request.path != reverse('login'):
        return default_csrf_failure(request, reason)
    if request.user.is_authenticated:
        return redirect(_safe_next_url(request))
    return _login_page(request, {
        'form': AuthenticationForm(request),
        'next': request.POST.get('next', ''),
        'throttle_error': 'หน้าเข้าสู่ระบบนี้หมดอายุแล้ว กรุณากรอกรหัสผ่านอีกครั้ง (ถ้าขึ้นซ้ำ ให้ตรวจว่าเบราว์เซอร์อนุญาตคุกกี้)',
    }, status=403)


def no_permission_view(request):
    permissions = request.session.get('cms_permissions', {})
    if first_allowed_url_name(permissions):
        return redirect(_permission_home_url(permissions))

    return render(
        request,
        'meters/no_permission.html',
        status=403,
    )


@require_POST
def session_keepalive(request):
    """ปุ่ม "ใช้งานต่อ" ในคำเตือนก่อนหมดเวลา -- แค่มี request เข้ามา session ก็ถูกบันทึกและต่ออายุ (SESSION_SAVE_EVERY_REQUEST)"""
    return HttpResponse(status=204)


@require_POST
def logout_view(request):
    logout(request)
    return redirect('login')
