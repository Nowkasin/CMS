"""
CAPTCHA หน้าล็อกอิน -- สร้างภาพเองด้วย standard library ไม่ส่งข้อมูลผู้ใช้ออกไปบริการภายนอก

shortcut: กันได้แค่โปรแกรมเดารหัสทั่วไป โปรแกรมอ่านภาพที่ฝึกมาเจาะจงยังผ่านได้ และคนที่มองไม่เห็นภาพไม่มีทางเลือกอื่น
(ผู้ใช้สั่งเอาโจทย์ข้อความออก 2026-12-29) ถ้าต้องแก้สองข้อนี้ให้ใช้บริการภายนอก ด่านหลักยังเป็นการพักล็อกอินใน views/auth.py
"""
import base64
import math
import re
import secrets
import struct
import threading
import zlib

from django.core.cache import cache

CAPTCHA_SECONDS = 10 * 60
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


def new_captcha():
    """คำตอบเก็บฝั่งเซิร์ฟเวอร์ หน้าเว็บได้แค่รหัสอ้างอิงกับภาพ"""
    code = [_random.choice(list(_DIGITS)) for _ in range(2)] + [_random.choice(list(_LETTERS)) for _ in range(3)]
    _random.shuffle(code)
    code = ''.join(code)
    token = secrets.token_urlsafe(16)
    cache.set(f'cms-captcha:{token}', code.lower(), CAPTCHA_SECONDS)
    return {
        'id': token,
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
