"""
CAPTCHA หน้าล็อกอิน -- ใช้ Cloudflare Turnstile เมื่อตั้งคีย์ใน .env แล้ว (ผู้ใช้สั่ง 2026-12-29)
ยังไม่ตั้งคีย์ หรือเซิร์ฟเวอร์ติดต่อ Cloudflare ไม่ได้ ใช้ภาพที่สร้างเองแทน ไม่งั้นคนที่ใส่รหัสผิด 3 ครั้งจะเข้าไม่ได้

shortcut: ภาพที่สร้างเองกันได้แค่โปรแกรมเดารหัสทั่วไป และคนที่มองไม่เห็นภาพไม่มีทางเลือกอื่น
ด่านหลักยังเป็นการพักล็อกอินใน views/auth.py

ตัวช่วยจับโปรแกรมอัตโนมัติ (ผู้ใช้สั่ง 2026-12-29) ไม่ส่งข้อมูลออกภายนอก:
- ช่องล่อกับเวลากรอกฟอร์ม (looks_automated) น่าสงสัยแล้วให้ยืนยันตั้งแต่ครั้งแรก ไม่บล็อก เพราะจับคนจริงผิดได้
- โจทย์คำนวณคู่กับภาพ (_work_done, static/meters/js/captcha_work.js) ให้สคริปต์ที่ไม่ได้รัน JavaScript ไม่ผ่าน และยิงจำนวนมากช้าลง
"""
import base64
import hashlib
import http.client
import json
import logging
import math
import re
import secrets
import struct
import threading
import time
import zlib
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from django.conf import settings
from django.core import signing
from django.core.cache import cache

logger = logging.getLogger(__name__)

CAPTCHA_SECONDS = 10 * 60
TURNSTILE_VERIFY_URL = 'https://challenges.cloudflare.com/turnstile/v0/siteverify'
TURNSTILE_ACTION = 'cms_login'   # widget ใช้ร่วมกับระบบอื่นบน erpcore ห้ามซ้ำกับระบบอื่น
TURNSTILE_DOWN_SECONDS = 5 * 60   # ติดต่อไม่ได้แล้วใช้ภาพแทนนานเท่านี้ ไม่ให้ทุกคนต้องรอ timeout
_DOWN_KEY = 'cms-turnstile-down'
WORK_BITS = 18           # เฉลี่ย 260,000 ครั้ง: คอมไม่ถึง 1 วินาที มือถือไม่กี่วินาที ระหว่างที่ผู้ใช้อ่านภาพ (ห้ามเกิน 32)
TRAP_FIELD = 'contact_note'   # ช่องล่อใน login.html
MIN_FORM_SECONDS = 1
_stamp = signing.Signer(salt='cms-login-form')
_random = secrets.SystemRandom()
_lock = threading.Lock()

# ตัวอักษร 5x7 จุด บรรทัดละ 5 บิต -- ตัดตัวที่คนแยกไม่ออกเมื่อภาพบิด (0/O/D, 1/l/I, 5/S, 2/Z, 8/B, 6/G/b, 9/g/q, U/V)
_DIGITS = {
    '2': (14, 17, 1, 2, 4, 8, 31), '3': (31, 2, 4, 2, 1, 17, 14), '4': (2, 6, 10, 18, 31, 2, 2),
    '5': (31, 16, 30, 1, 1, 17, 14), '6': (6, 8, 16, 30, 17, 17, 14), '7': (31, 1, 2, 4, 8, 8, 8),
    '8': (14, 17, 17, 14, 17, 17, 14), '9': (14, 17, 17, 15, 1, 2, 12),
}
_LETTERS = {
    'A': (14, 17, 17, 31, 17, 17, 17), 'C': (14, 17, 16, 16, 16, 17, 14),
    'E': (31, 16, 16, 30, 16, 16, 31), 'F': (31, 16, 16, 30, 16, 16, 16), 'H': (17, 17, 17, 31, 17, 17, 17),
    'K': (17, 18, 20, 24, 20, 18, 17), 'M': (17, 27, 21, 21, 17, 17, 17), 'N': (17, 25, 21, 19, 17, 17, 17),
    'P': (30, 17, 17, 30, 16, 16, 16), 'R': (30, 17, 17, 30, 20, 18, 17), 'T': (31, 4, 4, 4, 4, 4, 4),
    'W': (17, 17, 17, 21, 21, 27, 17), 'X': (17, 17, 10, 4, 10, 17, 17), 'Y': (17, 17, 10, 4, 4, 4, 4),
    'd': (1, 1, 13, 19, 17, 17, 15), 'h': (16, 16, 22, 25, 17, 17, 17), 'k': (16, 16, 18, 20, 24, 20, 18),
    't': (8, 8, 28, 8, 8, 9, 6),
}
_GLYPHS = _DIGITS | _LETTERS
_WIDTH, _HEIGHT, _CELL = 220, 80, 41


def _inside(glyph, column, row):
    """จุดนี้อยู่ในเส้นตัวอักษรไหม -- เฉลี่ยจุดข้างเคียงให้เส้นทแยงต่อกัน ไม่เป็นบันไดจนคนอ่านไม่ออก"""
    left, top = math.floor(column), math.floor(row)
    right_part, bottom_part = column - left, row - top
    total = 0
    for y, weight_y in ((top, 1 - bottom_part), (top + 1, bottom_part)):
        for x, weight_x in ((left, 1 - right_part), (left + 1, right_part)):
            if 0 <= x < 5 and 0 <= y < 7 and glyph[y] >> (4 - x) & 1:
                total += weight_x * weight_y
    return total > 0.42


def _png(code):
    """ภาพ PNG ขาวดำ ตัวอักษรเล็กใหญ่ไม่เท่ากัน หมุนและบิดเป็นคลื่น มีเส้นเข้มพาดทับและเส้นอ่อนตัดผ่าน"""
    uniform, tau = _random.uniform, 2 * math.pi
    pixels = [bytearray(_random.randint(175, 255) for _ in range(_WIDTH)) for _ in range(_HEIGHT)]
    wave_x, wave_y = (uniform(1.5, 2.5), uniform(40, 60), uniform(0, tau)), (uniform(2, 4), uniform(60, 90), uniform(0, tau))
    small = _random.randrange(2)   # สลับตัวเล็ก-ตัวใหญ่ เริ่มแบบไหนสุ่มเอา
    for index, char in enumerate(code):
        center_x, center_y = 28 + index * _CELL + uniform(-3, 3), _HEIGHT / 2 + uniform(-7, 7)
        size = uniform(0.72, 0.82) if index % 2 == small else uniform(1, 1.12)
        scale_x, scale_y, angle, ink = 6 * size, 8 * size, uniform(-0.3, 0.3), _random.randint(10, 55)
        cos, sin = math.cos(angle), math.sin(angle)
        for y in range(_HEIGHT):
            for x in range(max(0, int(center_x) - 34), min(_WIDTH, int(center_x) + 34)):
                dx = x - center_x + wave_x[0] * math.sin(tau * y / wave_x[1] + wave_x[2])
                dy = y - center_y + wave_y[0] * math.sin(tau * x / wave_y[1] + wave_y[2])
                column = (dx * cos + dy * sin) / scale_x + 2
                row = (dy * cos - dx * sin) / scale_y + 3
                if -1 < column < 5 and -1 < row < 7 and _inside(_GLYPHS[char], column, row):
                    pixels[y][x] = ink + _random.randint(0, 50)
    for shade in (35, 50, 65, 215):
        middle, height, period, phase = uniform(18, _HEIGHT - 18), uniform(6, 18), uniform(70, 160), uniform(0, tau)
        for x in range(_WIDTH):
            top = int(middle + height * math.sin(tau * x / period + phase))
            for y in range(max(0, top), min(_HEIGHT, top + 2)):
                pixels[y][x] = shade + _random.randint(0, 35)
    for _ in range(600):
        pixels[_random.randrange(_HEIGHT)][_random.randrange(_WIDTH)] = _random.randint(30, 150)

    def chunk(kind, data):
        return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data))

    return (b'\x89PNG\r\n\x1a\n'
            + chunk(b'IHDR', struct.pack('>IIBBBBB', _WIDTH, _HEIGHT, 8, 0, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(b''.join(b'\0' + bytes(row) for row in pixels)))
            + chunk(b'IEND', b''))


def _turnstile_on():
    return bool(settings.TURNSTILE_SITE_KEY and settings.TURNSTILE_SECRET_KEY) and not cache.get(_DOWN_KEY)


def _check_turnstile(token):
    """ถาม Cloudflare ว่า token ผ่านจริงไหม -- ไม่ส่งชื่อผู้ใช้หรือ IP ไป คืน None เมื่อ Cloudflare หรือคีย์ของเราใช้ไม่ได้"""
    # กรองก่อนส่ง: ห้ามให้ token เพี้ยนทำให้ระบบคิดว่า Cloudflare ล่ม แล้วสลับไปใช้ภาพที่อ่านง่ายกว่า
    if not re.fullmatch(r'[\w.-]{1,2048}', token or '', re.ASCII):
        return False
    request = Request(TURNSTILE_VERIFY_URL, headers={'User-Agent': 'CMS'},
                      data=urlencode({'secret': settings.TURNSTILE_SECRET_KEY, 'response': token}).encode())
    try:
        try:
            with urlopen(request, timeout=5) as response:
                result = json.load(response)
        except HTTPError as error:   # token/คีย์ผิดอาจได้ 4xx พร้อม JSON บอกสาเหตุ
            result = json.load(error)
        codes = result.get('error-codes') or []
        if result.get('success') is True:
            # token ที่ออกให้ระบบอื่นหรือเว็บอื่นใช้ที่นี่ไม่ได้
            wrong = [name for name, expected in (('hostname', settings.TURNSTILE_EXPECTED_HOSTNAME),
                                                 ('action', TURNSTILE_ACTION)) if result.get(name) != expected]
            if wrong:
                logger.warning('Turnstile ไม่รับ token: %s ไม่ตรง', ', '.join(wrong))
            return not wrong
        if not {'missing-input-secret', 'invalid-input-secret', 'internal-error'} & set(codes):
            return False
        logger.error('Turnstile ใช้ไม่ได้ สลับไปใช้ภาพ CAPTCHA codes=%s', codes)
    except (OSError, http.client.HTTPException, ValueError, AttributeError) as error:
        logger.error('ติดต่อ Turnstile ไม่ได้ สลับไปใช้ภาพ CAPTCHA error=%s', type(error).__name__)
    cache.set(_DOWN_KEY, 1, TURNSTILE_DOWN_SECONDS)
    return None


def new_challenge():
    """โจทย์สำหรับ login.html: {'turnstile': site key, 'action'} หรือ {'id', 'image'}"""
    return {'turnstile': settings.TURNSTILE_SITE_KEY, 'action': TURNSTILE_ACTION} if _turnstile_on() else new_captcha()


def check_challenge(post):
    """คืน (ผ่านไหม, ผู้ใช้ตอบมาหรือยัง) -- ภาพที่ออกให้ไปแล้วยังตอบได้ เพราะรหัสอ้างอิงมีเฉพาะที่ระบบออกเอง"""
    if post.get('captcha_id'):
        # ตรวจคำตอบเสมอ (ไม่ลัดเมื่อโจทย์คำนวณผิด) เพื่อให้ภาพนี้ใช้ซ้ำไม่ได้
        correct = check_captcha(post['captcha_id'], post.get('captcha'))
        return correct and _work_done(post['captcha_id'], post.get('captcha_work')), bool(post.get('captcha'))
    token = post.get('cf-turnstile-response')
    if not token or not _turnstile_on():
        return False, False
    passed = _check_turnstile(token)
    return bool(passed), passed is not None


def form_stamp():
    """เวลาที่ออกฟอร์มล็อกอิน เซ็นกำกับไว้ ผู้ส่งแก้เองไม่ได้"""
    return _stamp.sign(f'{time.time():.1f}')


def looks_automated(post):
    """
    กรอกช่องที่คนมองไม่เห็น, ส่งเร็วกว่าคน หรือไม่ได้เปิดหน้าล็อกอินมาก่อน
    shortcut: ไม่กำหนดอายุ เพราะคนเปิดหน้าล็อกอินค้างข้ามคืนได้ บอตจึงใช้ค่าเดิมซ้ำได้ ถ้าพบจริงค่อยจำกัด
    """
    if post.get(TRAP_FIELD):
        return True
    try:
        return time.time() - float(_stamp.unsign(post.get('form_stamp') or '')) < MIN_FORM_SECONDS
    except (signing.BadSignature, ValueError):
        return True


def _work_done(token, answer):
    if not re.fullmatch(r'\d{1,12}', answer or '', re.ASCII):
        return False
    digest = hashlib.sha256(f'{token}:{answer}'.encode()).digest()
    return int.from_bytes(digest[:4]) >> (32 - WORK_BITS) == 0


def new_captcha():
    """คำตอบเก็บฝั่งเซิร์ฟเวอร์ หน้าเว็บได้แค่รหัสอ้างอิงกับภาพ"""
    code = [_random.choice(list(_DIGITS)) for _ in range(2)] + [_random.choice(list(_LETTERS)) for _ in range(3)]
    _random.shuffle(code)
    code = ''.join(code)
    token = secrets.token_urlsafe(16)
    cache.set(f'cms-captcha:{token}', code.lower(), CAPTCHA_SECONDS)
    return {
        'id': token,
        'work_bits': WORK_BITS,
        'image': 'data:image/png;base64,' + base64.b64encode(_png(code)).decode(),
    }


def check_captcha(token, answer):
    """ใช้ได้ครั้งเดียวไม่ว่าตอบถูกหรือผิด -- ไม่แยกพิมพ์เล็กใหญ่ เพราะขนาดในภาพสลับกันจนบางตัวแยกไม่ออก (C/c, K/k)"""
    if not re.fullmatch(r'[\w-]{1,64}', token or '', re.ASCII):
        return False
    key = f'cms-captcha:{token}'
    with _lock:
        expected = cache.get(key)
        cache.delete(key)
    return expected is not None and re.sub(r'\s', '', answer or '').lower() == expected
