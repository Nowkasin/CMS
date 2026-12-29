"""บล็อก IP ที่ทำตัวเหมือนเครื่องมือสแกนช่องโหว่ (เช่น OWASP ZAP) ก่อนถึงหน้าเว็บ LDAP และฐานข้อมูล"""
import hashlib
import logging
import re
import socket
import threading
import time
from collections import Counter

from django.conf import settings
from django.core.cache import cache
from django.http import HttpResponse

from .maintenance import LOCALHOST_IPS
from .services import activity_log as activity

logger = logging.getLogger(__name__)

SCAN_BLOCK_SECONDS = 15 * 60
SCAN_BLOCK_POINTS = 20
POINTS_NOT_FOUND = 1      # เปิด URL ที่ไม่มีอยู่ -- คนพิมพ์ผิดได้ จึงต้องถึง 20 หน้าที่ไม่ซ้ำกัน
POINTS_BAD_USERNAME = 4   # ชื่อผู้ใช้เป็น path/โค้ด -- 5 ครั้งบล็อก
SCAN_DAY_POINTS = 40      # สแกนช้าๆ ให้ไม่ถึงเกณฑ์ข้างบน: นับสะสมทั้งวันด้วย

# หลาย IP ช่วยกันสแกนหรือเดารหัส แต่ละเครื่องไม่ถึงเกณฑ์: นับรวมทั้งระบบใน 15 นาที ครบแล้วยกระดับป้องกัน
SITE_ATTACK_POINTS = 40
SITE_ATTACK_MIN_IPS = 3
SCAN_BLOCK_POINTS_UNDER_ATTACK = 5
_SITE_KEY = 'cms-attack:points'
_MODE_KEY = 'cms-attack:mode'

# ยิงรัวต่อ 1 นาที ต่อบัญชี (ยังไม่ล็อกอิน = ต่อ IP) -- คนใช้งานจริงไม่ถึง
FLOOD_PAGES_PER_MINUTE = 300
FLOOD_STATIC_PER_MINUTE = 3000   # หนึ่งหน้ามีไฟล์ประกอบราว 20 ไฟล์

_lock = threading.Lock()
# shortcut: นับในหน่วยความจำของ process เดียว (waitress) เพราะเขียนไฟล์ cache ทุก request ช้าเกินไป
# ถ้ารันหลาย process ต้องย้ายไป cache ที่ใช้ร่วมกัน
_flood_counts = Counter()
_flood_minute = 0


def is_attack_username(name):
    """
    ชื่อแบบ c:/, /WEB-INF/web.xml, ' OR 1=1 -- ที่คนไม่พิมพ์
    ไม่รวมอีเมล และชื่อที่มีอักษรไทย (ลืมสลับแป้น: เลข 2 ออกมาเป็น /) เพราะผู้ใช้จริงพิมพ์พลาดแบบนี้ได้
    """
    name = (name or '').strip()
    return len(name) > 150 or (name.isascii() and bool(re.search(r'''[/\\<>'"();:%=${}|&*?`\x00-\x1f]''', name)))


def _ip(request):
    return request.META.get('REMOTE_ADDR') or ''


def _key(request):
    # ล็อกอินแล้วนับต่อบัญชี ไม่ใช่ต่อ IP -- เพื่อนร่วม IP ไม่ถูกบล็อกตาม และรู้ชื่อคนทำแน่นอน
    if request.user.is_authenticated:
        return f'cms-scan:user:{request.user.get_username()}'
    return f'cms-scan:{_ip(request)}'


def is_blocked(request):
    return (cache.get(_key(request)) or 0) >= SCAN_BLOCK_POINTS


def describe_ip(ip):
    """ข้อมูลช่วยตามตัวจาก IP: ชื่อเครื่องใน DNS และคนที่เคยล็อกอินจาก IP นี้ -- หาไม่ได้ก็ยังต้องบันทึกการบล็อก"""
    try:
        host = socket.gethostbyaddr(ip)[0]
    except (OSError, UnicodeError):
        host = 'ไม่พบใน DNS'
    try:
        users = activity.fetch_users_by_ip(ip)
    except Exception:
        logger.exception('หาผู้ใช้จาก IP ไม่สำเร็จ ip=%s', ip)
        return f'ชื่อเครื่อง: {host} · ค้นชื่อผู้ใช้ไม่สำเร็จ'
    names = ', '.join(users) or 'ไม่มี'
    return f'ชื่อเครื่อง: {host} · ผู้ที่เคยเข้าสู่ระบบจาก IP นี้ใน {activity.IP_LOOKUP_DAYS} วัน: {names}'


def under_attack():
    """กำลังถูกหลายเครื่องช่วยกันโจมตี: ทุกคนต้องตอบ CAPTCHA ก่อนล็อกอิน และบล็อกเครื่องที่ยังไม่ล็อกอินเร็วขึ้น"""
    return bool(cache.get(_MODE_KEY))


def count_site_attack(request, points=1):
    """นับแต้มรวมทุก IP (เดารหัสผิด 1 ครั้ง = 1 แต้ม) ครบเกณฑ์และมาจากหลายเครื่องจึงยกระดับ เขียนประวัติแถวเดียว"""
    ip = _ip(request)
    if not ip or ip in LOCALHOST_IPS:
        return
    with _lock:
        total, ips = cache.get(_SITE_KEY) or (0, [])
        total += points
        if ip not in ips and len(ips) < 50:
            ips = [*ips, ip]
        started = total >= SITE_ATTACK_POINTS and len(ips) >= SITE_ATTACK_MIN_IPS
        if started:
            cache.delete(_SITE_KEY)
            started = not cache.get(_MODE_KEY)
            cache.set(_MODE_KEY, 1, SCAN_BLOCK_SECONDS)   # ยังโจมตีต่อก็ต่อเวลา แต่ไม่เขียนประวัติซ้ำ
        else:
            cache.set(_SITE_KEY, (total, ips), SCAN_BLOCK_SECONDS)
    if started:
        logger.warning('attack mode on ips=%s', len(ips))
        activity.log_activity_safe(
            activity.ACTION_ATTACK_MODE, '(หลายเครื่อง)', ref_text=ips[0],
            detail=(f'ยกระดับป้องกัน {SCAN_BLOCK_SECONDS // 60} นาที · พบการสแกนหรือเดารหัสผ่านจาก {len(ips)} IP'
                    f' · ทุกคนต้องตอบ CAPTCHA ก่อนเข้าสู่ระบบ · IP ที่พบ: {", ".join(ips[:10])}'))


def is_flooding(request):
    global _flood_minute
    if _ip(request) in LOCALHOST_IPS:
        return False
    static = request.path.startswith(settings.STATIC_URL)
    limit = FLOOD_STATIC_PER_MINUTE if static else FLOOD_PAGES_PER_MINUTE
    key = _key(request)
    with _lock:
        minute = int(time.time() // 60)
        if minute != _flood_minute:
            _flood_counts.clear()
            _flood_minute = minute
        _flood_counts[key, static] += 1
        count = _flood_counts[key, static]
    if count == limit + 1 and cache.add(f'{key}:flood', 1, SCAN_BLOCK_SECONDS):   # ประวัติไม่เกิน 1 แถวต่อ 15 นาที
        ip = _ip(request)
        logger.warning('request flood ip=%s', ip)
        if request.user.is_authenticated:
            user, detail = request.user.get_username(), f'IP {ip}'
        else:
            user, detail = '(ยังไม่เข้าสู่ระบบ)', f'IP {ip} · {describe_ip(ip)}'
        activity.log_activity_safe(activity.ACTION_REQUEST_FLOOD, user, ref_text=ip,
                                   detail=f'เรียกหน้าเว็บเกิน {limit} ครั้งใน 1 นาที · {detail}')
    return count > limit


def add_points(request, points):
    """นับแต้มต่อ IP ครบแล้วบล็อก -- เขียนประวัติลงฐานข้อมูลแถวเดียวตอนเริ่มบล็อก ไม่ใช่ทุกครั้งที่ถูกยิง"""
    ip = _ip(request)
    # proxy ไม่ส่ง IP จริงมา ทุกคนจะกลายเป็น localhost -- ห้ามบล็อก ไม่งั้นเข้าไม่ได้ทั้งมหาวิทยาลัย
    if not ip or ip in LOCALHOST_IPS:
        return
    key = _key(request)
    signed_in = request.user.is_authenticated
    if not signed_in:
        count_site_attack(request, points)
    limit = SCAN_BLOCK_POINTS_UNDER_ATTACK if not signed_in and under_attack() else SCAN_BLOCK_POINTS
    day_key = f'{key}:day:{time.strftime("%Y%m%d")}'
    with _lock:
        before = cache.get(key) or 0
        today = (cache.get(day_key) or 0) + points
        total = before + points
        if total >= limit or today >= SCAN_DAY_POINTS:
            total = max(total, SCAN_BLOCK_POINTS)
        cache.set(key, total, SCAN_BLOCK_SECONDS)
        cache.set(day_key, today, 24 * 60 * 60)
    if before < SCAN_BLOCK_POINTS <= total:
        logger.warning('scanner blocked ip=%s', ip)
        minutes = SCAN_BLOCK_SECONDS // 60
        if request.user.is_authenticated:
            user = request.user.get_username()
            detail = f'บล็อกบัญชี {user} {minutes} นาที · สแกนขณะเข้าสู่ระบบอยู่ · IP {ip}'
        else:
            user = '(เครื่องสแกน)'
            detail = f'บล็อก IP {ip} {minutes} นาที · {describe_ip(ip)}'
        agent = request.META.get('HTTP_USER_AGENT') or '-'
        activity.log_activity_safe(activity.ACTION_SCAN_BLOCKED, user, ref_text=ip,
                                   detail=f'{detail} · โปรแกรม: {agent[:150]}')


def count_missing_page(request):
    """หน้าเดิมซ้ำนับครั้งเดียว และไม่นับไฟล์ที่เบราว์เซอร์ขอเอง (ไอคอน, DevTools) -- คนรีเฟรชหน้าไม่ใช่การสแกน"""
    path = request.path
    if path.startswith(('/favicon', '/apple-touch-icon', '/.well-known/')):
        return
    seen = hashlib.sha256(path.encode('utf-8', 'replace')).hexdigest()
    if cache.add(f'{_key(request)}:{seen}', 1, 24 * 60 * 60):
        add_points(request, POINTS_NOT_FOUND)


class ScanGuardMiddleware:
    """อยู่หลัง AuthenticationMiddleware: คนที่ล็อกอินแล้วถูกบล็อกเฉพาะเมื่อบัญชีตัวเองสแกน ไม่ใช่เพราะใช้ IP ร่วมกัน"""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if is_flooding(request):
            response = HttpResponse('มีการเรียกใช้งานถี่เกินไป กรุณารอ 1 นาทีแล้วลองใหม่',
                                    status=429, content_type='text/plain; charset=utf-8')
            response['Retry-After'] = '60'
            response['Cache-Control'] = 'no-store'
            return response

        if is_blocked(request):
            response = HttpResponse(
                f'พบการเรียกใช้งานผิดปกติจากบัญชีหรือเครือข่ายนี้ กรุณารอประมาณ {SCAN_BLOCK_SECONDS // 60} นาทีแล้วลองใหม่',
                status=429, content_type='text/plain; charset=utf-8',
            )
            response['Retry-After'] = str(SCAN_BLOCK_SECONDS)
            response['Cache-Control'] = 'no-store'
            return response

        return self.get_response(request)
