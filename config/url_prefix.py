"""
คำนวณค่า URL prefix จาก .env -- แยกจาก settings.py เพื่อให้เทสต์ได้ทั้งสองโหมด

DJANGO_SCRIPT_NAME=/cms        ระบบอยู่ใต้ https://server/cms/
DJANGO_PROXY_STRIPS_PREFIX     ตามรูปแบบ rule ของ IIS
  False (ค่าเริ่มต้น) IIS ส่ง path เต็ม /cms/login/ มา -- URLconf รับ prefix เอง ใช้ได้ทั้ง runserver
  True                IIS ตัด prefix ส่ง /login/ มา (แบบ Incident / ระบบอื่นบน erpcore) -- ใช้ FORCE_SCRIPT_NAME
                      ให้ลิงก์ redirect และ cookie ยังมี /cms นำหน้า
"""


def url_prefix_settings(script_name, proxy_strips_prefix):
    """คืน (URL_PREFIX ใน URLconf, SCRIPT_NAME_PREFIX ของลิงก์/static/cookie, FORCE_SCRIPT_NAME)"""
    value = (script_name or '').strip().strip('/')
    script_name_prefix = f'/{value}' if value else ''
    if proxy_strips_prefix and value:
        return '', script_name_prefix, script_name_prefix
    return value, script_name_prefix, None
