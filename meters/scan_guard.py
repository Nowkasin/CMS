"""บล็อก IP ที่ทำตัวเหมือนเครื่องมือสแกนช่องโหว่ (เช่น OWASP ZAP) ก่อนถึงหน้าเว็บ LDAP และฐานข้อมูล"""
import functools
import hashlib
import ipaddress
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

# นำไฟล์ออกถี่: ขโมยบัญชีแล้วกวาดไฟล์ด้วยสคริปต์มักช้ากว่าเกณฑ์ยิงรัว (ผู้ใช้สั่ง 2026-12-29)
DOWNLOAD_LIMIT = 10
DOWNLOAD_WINDOW_SECONDS = 5 * 60
DOWNLOAD_BLOCK_SECONDS = 15 * 60

# บัญชีเดียวสลับไปมาระหว่าง 2 ที่ (ที่ 1 → ที่ 2 → ที่ 1) ภายในเวลานี้ = ใช้พร้อมกัน ย้ายเครือข่ายครั้งเดียวไม่นับ
TWO_PLACES_SECONDS = 5 * 60

_lock = threading.Lock()
# shortcut: นับในหน่วยความจำของ process เดียว (waitress) เพราะเขียนไฟล์ cache ทุก request ช้าเกินไป
# ถ้ารันหลาย process ต้องย้ายไป cache ที่ใช้ร่วมกัน
_flood_counts = Counter()
_flood_minute = 0
_places = {}   # บัญชี: (ที่ล่าสุด, {ที่: (IP, เวลาที่เห็นล่าสุด)}) -- หน่วยความจำของ process เดียวเหมือนกัน


def is_attack_username(name):
    """
    ชื่อแบบ c:/, /WEB-INF/web.xml, ' OR 1=1 -- ที่คนไม่พิมพ์
    ไม่รวมอีเมล และชื่อที่มีอักษรไทย (ลืมสลับแป้น: เลข 2 ออกมาเป็น /) เพราะผู้ใช้จริงพิมพ์พลาดแบบนี้ได้
    """
    name = (name or '').strip()
    return len(name) > 150 or (name.isascii() and bool(re.search(r'''[/\\<>'"();:%=${}|&*?`\x00-\x1f]''', name)))


def _ip(request):
    return request.META.get('REMOTE_ADDR') or ''


def _address(ip):
    try:
        return ipaddress.ip_address(ip)
    except ValueError:
        return None


def network_label(ip):
    """
    ภายใน = IP วงส่วนตัว (10.x, 172.16-31.x, 192.168.x)
    shortcut: IP จริงของมหาวิทยาลัยจะขึ้นเป็นภายนอก ถ้ามีวงแบบนั้นต้องเพิ่มรายการวงเครือข่าย
    """
    address = _address(ip)
    if address is None or ip in LOCALHOST_IPS:
        return 'ไม่ทราบเครือข่าย'
    return 'เครือข่ายภายใน' if address.is_private else 'เครือข่ายภายนอก'


def client_text(request):
    """ที่มาของคำขอสำหรับประวัติ -- IP ต้องอยู่ท้ายสุด (activity_log ค้นจากท้ายข้อความ และชื่อโปรแกรมผู้ใช้ปลอมได้)"""
    if request is None:
        return 'IP -'
    ip = _ip(request) or '-'
    # ปลอมชื่อโปรแกรมเป็น 'IP 1.2.3.4' แล้วการค้นชื่อจาก IP จะชี้ผิดคน จึงแปลงเป็นตัวเล็ก
    agent = (request.META.get('HTTP_USER_AGENT') or '-')[:150].replace('IP', 'ip')
    return f'{network_label(ip)} · โปรแกรม: {agent} · IP {ip}'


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


def limit_downloads(view):
    """view ที่ส่งไฟล์ออก: เกิน DOWNLOAD_LIMIT ครั้งใน 5 นาทีต่อบัญชี (นับรวมทุก view) หยุดดาวน์โหลด 15 นาทีและเตือนผู้ดูแล"""
    @functools.wraps(view)
    def wrapper(request, *args, **kwargs):
        # เครื่องพัฒนาไม่ถูกหยุด เงื่อนไขเดียวกับการพักล็อกอิน (views/auth.py)
        if settings.DEBUG and _ip(request) in LOCALHOST_IPS:
            return view(request, *args, **kwargs)
        user = request.user.get_username()
        key, block_key = f'cms-download:{user}', f'cms-download:{user}:block'
        started = False
        with _lock:   # นับก่อนสร้างไฟล์ ไม่งั้นยิงพร้อมกันหลายครั้งผ่านหมด
            blocked = bool(cache.get(block_key))
            if not blocked:
                now = time.time()
                recent = [t for t in cache.get(key) or [] if now - t < DOWNLOAD_WINDOW_SECONDS]
                started = blocked = len(recent) >= DOWNLOAD_LIMIT
                if started:
                    cache.set(block_key, 1, DOWNLOAD_BLOCK_SECONDS)
                    cache.delete(key)
                else:
                    cache.set(key, [*recent, now], DOWNLOAD_WINDOW_SECONDS)
        if started:
            logger.warning('downloads blocked ip=%s', _ip(request))
            activity.log_activity_safe(
                activity.ACTION_DOWNLOAD_BLOCKED, user, ref_text=user,
                detail=(f'ขอไฟล์เกิน {DOWNLOAD_LIMIT} ครั้งใน {DOWNLOAD_WINDOW_SECONDS // 60} นาที'
                        f' · หยุดดาวน์โหลด {DOWNLOAD_BLOCK_SECONDS // 60} นาที · {client_text(request)}'))
        if blocked:
            response = HttpResponse(
                f'ดาวน์โหลดถี่เกินไป กรุณารอประมาณ {DOWNLOAD_BLOCK_SECONDS // 60} นาทีแล้วลองใหม่ เมนูอื่นใช้งานได้ตามปกติ',
                status=429, content_type='text/plain; charset=utf-8')
            response['Retry-After'] = str(DOWNLOAD_BLOCK_SECONDS)
            response['Cache-Control'] = 'no-store'
            return response
        return view(request, *args, **kwargs)
    return wrapper


def check_two_places(request):
    """บัญชีเดียวใช้พร้อมกันจาก 2 IP -- แค่เตือน ไม่บล็อก (คนเดียวเปิดคอมกับมือถือพร้อมกันได้) คู่ IP เดิมเตือนวันละครั้ง"""
    ip = _ip(request)
    address = _address(ip)
    if address is None or ip in LOCALHOST_IPS or not request.user.is_authenticated:
        return
    # ภายในเทียบทั้ง IP ภายนอกเทียบวง /24 เพราะเน็ตมือถือเปลี่ยน IP ในวงเดิมเองได้
    place = ip if address.is_private else str(ipaddress.ip_network((ip, 24 if address.version == 4 else 64), strict=False))
    user, now = request.user.get_username(), time.time()
    key = (user, address.version)   # เครื่องเดียวสลับ IPv4/IPv6 เองได้ จึงไม่เทียบข้ามกัน
    with _lock:
        last, seen = _places.get(key) or (None, {})
        seen = {p: v for p, v in seen.items() if now - v[1] < TWO_PLACES_SECONDS}
        returned = last is not None and last != place and place in seen
        other = seen[last][0] if returned and last in seen else None
        seen[place] = (ip, now)
        _places[key] = (place, seen)
    if other and cache.add(f'cms-two-places:{user}:{":".join(sorted((place, last)))}', 1, 24 * 60 * 60):
        logger.warning('account used from two places ip=%s other=%s', ip, other)
        activity.log_activity_safe(
            activity.ACTION_TWO_PLACES, user, ref_text=user,
            detail='ใช้งานพร้อมกันจาก 2 IP · ' + ' · '.join(
                f'IP {x} ({network_label(x)} · {describe_ip(x)})' for x in (ip, other)))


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

        if not request.path.startswith(settings.STATIC_URL):
            check_two_places(request)
        return self.get_response(request)
