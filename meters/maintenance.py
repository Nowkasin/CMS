"""
โหมดปรับปรุงระบบ -- ทุกหน้าตอบหน้า 503 "ปิดปรับปรุงระบบชั่วคราว"

เปิดได้ 2 ทาง (ทางใดทางหนึ่งก็พอ):
  1) ไฟล์ธง  -- python manage.py maintenance on [--message "..."] [--until "..."]
               สร้างไฟล์ CMS_MAINTENANCE_FLAG_FILE (ค่าเริ่มต้น var/maintenance.json)
               เปิด/ปิดได้ทันทีโดยไม่ต้อง restart เว็บ -- ปิดด้วย `maintenance off`
  2) .env    -- CMS_MAINTENANCE_MODE=True (ต้อง restart เว็บให้ค่ามีผล)

middleware นี้วางไว้ก่อน Session/Auth ใน settings.MIDDLEWARE โดยตั้งใจ: ระหว่างปรับปรุง
ฐานข้อมูล (SQLite/SQL Server) อาจใช้งานไม่ได้ หน้านี้จึงต้องแสดงได้โดยไม่แตะฐานข้อมูลใดๆ

ผู้ดูแลยังใช้เว็บได้ตามปกติระหว่างปรับปรุง (เพื่อตรวจหน้าตาหลังแก้ไข) 3 ทาง:
  - ลิงก์ผ่าน  -- คำสั่ง `maintenance on` สร้างรหัสสุ่มใหม่ทุกครั้งและพิมพ์ลิงก์
                  ...?maintenance_bypass=<รหัส> ให้ เปิดลิงก์ครั้งเดียว ระบบฝาก cookie ไว้
                  ในเบราว์เซอร์นั้น แล้วใช้ได้ทุกหน้าจนกว่าจะปิด/เปิดโหมดใหม่ (รหัสเปลี่ยน
                  = cookie เก่าใช้ไม่ได้) ไม่ขึ้นกับ IP จึงใช้ได้แม้อยู่หลัง IIS/proxy
  - เครื่องเซิร์ฟเวอร์เอง -- เปิดจาก localhost (127.0.0.1 / ::1) ผ่านได้เสมอ
  - IP ใน CMS_MAINTENANCE_ALLOW_IPS
ระหว่างผ่าน หน้าเว็บจะมีแถบสีส้มเตือนว่าระบบยังปิดปรับปรุงสำหรับผู้ใช้ทั่วไป
(request.cms_maintenance_bypass = True -- base.html / login.html ใช้แสดงแถบนี้)
ไฟล์ static ผ่านเสมอ (หน้า 503 ต้องใช้ฟอนต์/รูป)

ประกาศล่วงหน้า -- python manage.py maintenance announce "2026-12-14 08:00" "2026-12-14 12:00" [--message "..."]
  เขียน maintenance_announce.json ข้างไฟล์ธง ทุกหน้าในระบบแสดงแถบเตือน ANNOUNCE_DAYS วันก่อนเริ่ม
  (สีส้ม ปิดไม่ได้ เมื่อเหลือไม่ถึง ANNOUNCE_URGENT) และหายเองเมื่อถึงเวลาเริ่ม
  ช่วงเริ่ม–สิ้นสุดของประกาศ ระบบปิดปรับปรุงให้อัตโนมัติ (scheduled_closure, ผู้ใช้สั่ง 2026-12-21) ใช้ลิงก์ผ่าน
  จากรหัสในไฟล์ประกาศ -- ยกเลิกประกาศ = เปิดระบบทันที / ปรับปรุงนานกว่านั้นให้แก้เวลาสิ้นสุดหรือสั่ง maintenance on
  ยกเลิกด้วย `maintenance announce off` -- หรือหน้าเว็บ /admin/announce/ (ผู้ดูแลระบบหน่วยงาน CMS_ANNOUNCE_DEPT_CODES)
"""
import json
import logging
import math
import secrets
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urlencode

from django.conf import settings
from django.http import HttpResponseRedirect
from django.shortcuts import render
from django.utils import timezone

from .utils import thai_date

logger = logging.getLogger(__name__)

MAX_MESSAGE_LEN = 500
BYPASS_PARAM = 'maintenance_bypass'
BYPASS_COOKIE = 'cms_maintenance_bypass'
LOCALHOST_IPS = frozenset({'127.0.0.1', '::1'})
ANNOUNCE_DAYS = 3
ANNOUNCE_URGENT = timedelta(hours=2)
ANNOUNCE_FORMAT = '%Y-%m-%d %H:%M'
THAI_WEEKDAYS = ['จันทร์', 'อังคาร', 'พุธ', 'พฤหัสบดี', 'ศุกร์', 'เสาร์', 'อาทิตย์']


def flag_file_path():
    return Path(settings.CMS_MAINTENANCE_FLAG_FILE)


def new_bypass_token():
    return secrets.token_urlsafe(24)


def read_flag_file():
    """
    คืนข้อมูลในไฟล์ธง {'message', 'until', 'bypass_token'} หรือ None ถ้าไม่มีไฟล์ (= ไม่ได้ปิดปรับปรุง)
    ไฟล์ว่าง/อ่านไม่ออกยังถือว่าเปิดโหมดปรับปรุงอยู่ -- การมีไฟล์คือสัญญาณหลัก
    """
    path = flag_file_path()
    try:
        raw = path.read_text(encoding='utf-8')
    except FileNotFoundError:
        return None
    except OSError:
        logger.warning('Cannot read maintenance flag file path=%s', path)
        return {}
    try:
        data = json.loads(raw) if raw.strip() else {}
    except ValueError:
        data = {}
    return data if isinstance(data, dict) else {}


def maintenance_state():
    """คืนข้อมูลโหมดปรับปรุงเมื่อเปิดอยู่ (ไฟล์ธง / .env / ถึงช่วงเวลาที่ประกาศไว้) ไม่งั้นคืน None"""
    flag = read_flag_file()
    if flag is None and not settings.CMS_MAINTENANCE_MODE:
        closure = scheduled_closure()
        if closure is None:
            return None
        end = closure['end']
        return {
            'message': closure['message'] or str(settings.CMS_MAINTENANCE_MESSAGE or '').strip()[:MAX_MESSAGE_LEN],
            'until': f'{thai_date(end)} เวลา {end:%H:%M} น.',
            'bypass_token': closure['bypass_token'],
        }
    flag = flag or {}
    message = str(flag.get('message') or settings.CMS_MAINTENANCE_MESSAGE or '').strip()
    until = str(flag.get('until') or settings.CMS_MAINTENANCE_UNTIL or '').strip()
    token = str(flag.get('bypass_token') or settings.CMS_MAINTENANCE_BYPASS_TOKEN or '').strip()
    return {
        'message': message[:MAX_MESSAGE_LEN],
        'until': until[:100],
        'bypass_token': token,
    }


def announce_file_path():
    # วางข้างไฟล์ธง -- ไม่ต้องเพิ่มค่าตั้ง และอยู่ใน var/ ที่ไม่ขึ้น git อยู่แล้ว
    return flag_file_path().with_name('maintenance_announce.json')


def parse_announce_time(text):
    """'2026-12-14 08:00' หรือ '2026-12-14T08:00' (ช่อง datetime-local) เวลาไทยตาม TIME_ZONE -> datetime มี timezone"""
    return timezone.make_aware(datetime.strptime(str(text).strip().replace('T', ' '), ANNOUNCE_FORMAT))


def stored_announcement():
    """ประกาศที่ตั้งไว้ {'start','end','message','key'} หรือ None (ไม่มีไฟล์ / ไฟล์เสีย) -- ไม่สนช่วงเวลาแสดง"""
    try:
        data = json.loads(announce_file_path().read_text(encoding='utf-8'))
        start = timezone.localtime(datetime.fromisoformat(data['start']))
        end = timezone.localtime(datetime.fromisoformat(data['end']))
    except (OSError, ValueError, TypeError, KeyError):
        return None
    return {'start': start, 'end': end, 'key': data['start'],
            'message': str(data.get('message') or '')[:MAX_MESSAGE_LEN],
            'bypass_token': str(data.get('bypass_token') or '')}


def scheduled_closure(now=None):
    """ประกาศที่ถึงช่วงปิดปรับปรุงแล้ว (เริ่ม <= now < สิ้นสุด) หรือ None"""
    stored = stored_announcement()
    now = now or timezone.now()
    if stored and stored['start'] <= now < stored['end']:
        return stored
    return None


def save_announcement(start_text, end_text, message):
    """
    ตรวจแล้วเขียนไฟล์ประกาศ -- ใช้ร่วมกันระหว่างคำสั่ง maintenance announce และหน้าเว็บ
    ค่าผิดโยน ValueError พร้อมข้อความภาษาไทยที่แสดงผู้ใช้ได้
    """
    try:
        start, end = parse_announce_time(start_text), parse_announce_time(end_text)
    except ValueError:
        raise ValueError('รูปแบบเวลาไม่ถูกต้อง ต้องเป็น YYYY-MM-DD HH:MM (ค.ศ.) เช่น 2026-12-14 08:00') from None
    if end <= start:
        raise ValueError('เวลาสิ้นสุดต้องหลังเวลาเริ่ม')
    existing = stored_announcement()
    # ระหว่างปิดปรับปรุงตามประกาศ แก้ได้ถ้าเวลาเริ่มเดิม (เช่นขยายเวลาสิ้นสุด)
    if start <= timezone.now() and not (existing and existing['start'] == start):
        raise ValueError('เวลาเริ่มผ่านไปแล้ว')
    if end <= timezone.now():
        raise ValueError('เวลาสิ้นสุดผ่านไปแล้ว')
    message = (message or '').strip()
    if len(message) > MAX_MESSAGE_LEN:
        raise ValueError(f'ข้อความยาวเกิน {MAX_MESSAGE_LEN} อักขระ')
    path = announce_file_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    # รหัสลิงก์ผ่านเดิมใช้ต่อเมื่อแก้ประกาศ -- ลิงก์ที่ผู้ดูแลเก็บไว้/ cookie ในเบราว์เซอร์จะได้ไม่หลุด
    token = (existing and existing['bypass_token']) or new_bypass_token()
    path.write_text(json.dumps({'start': start.isoformat(), 'end': end.isoformat(), 'message': message,
                                'bypass_token': token}, ensure_ascii=False), encoding='utf-8')
    return stored_announcement()


def clear_announcement():
    announce_file_path().unlink(missing_ok=True)


def _time_left_label(left):
    minutes = max(1, math.ceil(left.total_seconds() / 60))
    hours, minutes = divmod(minutes, 60)
    if not hours:
        return f'{minutes} นาที'
    return f'{hours} ชั่วโมง' + (f' {minutes} นาที' if minutes else '')


def describe_announcement(stored, now):
    """ข้อความบนแถบประกาศ ณ เวลา now -- หน้าตั้งประกาศใช้แสดงตัวอย่างด้วย"""
    start, end = stored['start'], stored['end']
    end_text = f'{end:%H:%M}' if end.date() == start.date() else f'{thai_date(end)} {end:%H:%M}'
    return {
        'key': stored['key'],
        'when': f'วัน{THAI_WEEKDAYS[start.weekday()]}ที่ {thai_date(start)} เวลา {start:%H:%M}–{end_text} น.',
        'time_range': f'{start:%H:%M}–{end_text} น.',
        'time_left': _time_left_label(start - now),
        'urgent': start - now <= ANNOUNCE_URGENT,
        'message': stored['message'],
        # ให้ announce_timer.js นับถอยหลังด้วยนาฬิกาเซิร์ฟเวอร์ (now) ไม่ใช่นาฬิกาเครื่องผู้ใช้ที่อาจเพี้ยน
        'start_ts': int(start.timestamp()),
        'now_ts': int(now.timestamp()),
    }


def announcement(now=None):
    """
    ประกาศปิดปรับปรุงที่ควรแสดงตอนนี้ หรือ None (ไม่มีไฟล์ / ไฟล์เสีย / ยังไม่ถึงช่วงประกาศ / ถึงเวลาเริ่มแล้ว)
    อ่านไฟล์ทุก request เหมือนไฟล์ธง -- ไม่แตะฐานข้อมูล
    """
    stored = stored_announcement()
    now = now or timezone.now()
    if stored is None or not stored['start'] - timedelta(days=ANNOUNCE_DAYS) <= now < stored['start']:
        return None
    return describe_announcement(stored, now)


def bypass_url(token):
    """
    ลิงก์ผ่านไปหน้าแรกของระบบ -- ใช้ origin แรกใน DJANGO_CSRF_TRUSTED_ORIGINS เป็นที่อยู่เว็บ
    (ปกติตั้งเป็นที่อยู่จริงของ Production อยู่แล้ว) ถ้าไม่ได้ตั้งไว้คืนแค่ path ให้ผู้ใช้เติมเอง
    """
    origins = getattr(settings, 'CSRF_TRUSTED_ORIGINS', None) or ['']
    origin = origins[0].rstrip('/')
    return f'{origin}{settings.SCRIPT_NAME_PREFIX}/?{urlencode({BYPASS_PARAM: token})}'


def _client_ip(request):
    return request.META.get('REMOTE_ADDR') or ''


def _token_matches(candidate, token):
    return bool(candidate and token) and secrets.compare_digest(str(candidate), token)


class MaintenanceModeMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response
        self.allow_ips = frozenset(settings.CMS_MAINTENANCE_ALLOW_IPS) | LOCALHOST_IPS

    def __call__(self, request):
        state = maintenance_state()
        if state is None or request.path.startswith(settings.STATIC_URL):
            return self.get_response(request)

        token = state['bypass_token']

        # เปิดลิงก์ผ่าน: ฝาก cookie แล้ว redirect ไป URL เดิมที่ไม่มีรหัสใน address bar
        # (กันรหัสติดไปกับประวัติเบราว์เซอร์/ภาพหน้าจอ/การแชร์ลิงก์)
        if _token_matches(request.GET.get(BYPASS_PARAM), token):
            params = request.GET.copy()
            params.pop(BYPASS_PARAM, None)
            query = params.urlencode()
            response = HttpResponseRedirect(request.path + (f'?{query}' if query else ''))
            response.set_cookie(
                BYPASS_COOKIE, token,
                max_age=7 * 24 * 3600,
                path=settings.SESSION_COOKIE_PATH,
                secure=settings.SESSION_COOKIE_SECURE,
                httponly=True,
                samesite='Lax',
            )
            logger.info('Maintenance bypass granted ip=%s', _client_ip(request))
            return response

        if (_token_matches(request.COOKIES.get(BYPASS_COOKIE), token)
                or _client_ip(request) in self.allow_ips):
            request.cms_maintenance_bypass = True
            return self.get_response(request)

        response = render(request, 'meters/503.html', state, status=503)
        # บอก client/โปรแกรมตรวจสถานะว่าควรลองใหม่เมื่อไหร่ และห้าม cache หน้านี้ไว้
        # (ไม่งั้นหลังเปิดระบบแล้ว เบราว์เซอร์/proxy อาจยังแสดงหน้าปรับปรุงค้าง)
        response['Retry-After'] = str(settings.CMS_MAINTENANCE_RETRY_AFTER)
        response['Cache-Control'] = 'no-store'
        return response
