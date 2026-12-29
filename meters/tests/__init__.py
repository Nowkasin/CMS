"""
Test อัตโนมัติของ CMS -- รันด้วย  .\\venv\\Scripts\\python.exe manage.py test meters

ทุก test ห้ามต่อ SQL Server จริง: ฟังก์ชันใน meters/services ที่แตะฐานข้อมูลถูก mock
(หรือ mock get_db_connection ด้วย cursor ปลอม) ฐานของ Django เองใช้ SQLite ชั่วคราวที่
test runner สร้างให้ ไม่แตะ db.sqlite3
"""

from unittest import mock

from django.conf import settings

from meters.services import activity_log

# เครื่องที่ตั้งคีย์จริงไว้ใน .env ต้องไม่ยิงไป Cloudflare ระหว่างรัน test
settings.TURNSTILE_SITE_KEY = settings.TURNSTILE_SECRET_KEY = ''

# สองตัวนี้ทำงานเบื้องหลังทุกครั้งที่ล็อกอิน/ผู้ดูแลเปิดหน้าใดก็ได้ -- ปิดไว้ทั้งชุด ไม่ให้ test ไหนต่อฐานข้อมูลจริง
# (test_security_alerts.py เรียกตัวจริงผ่าน REAL_*)
REAL_FETCH_LOGIN_HISTORY = activity_log.fetch_login_history
REAL_FETCH_SECURITY_ALERTS = activity_log.fetch_security_alerts
mock.patch.object(activity_log, 'fetch_login_history', return_value=[]).start()
mock.patch.object(activity_log, 'fetch_security_alerts', return_value=[]).start()
