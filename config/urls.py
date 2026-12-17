from django.conf import settings
from django.contrib.auth.decorators import login_not_required
from django.urls import path, include, re_path
from django.views.static import serve

# ให้ Django รับ /cms/... โดยตรงเมื่อกำหนด DJANGO_SCRIPT_NAME=/cms
# ถ้าค่าเป็นค่าว่าง หรือ IIS ตัด prefix ออกแล้ว (DJANGO_PROXY_STRIPS_PREFIX=True) URL_PREFIX จะว่าง -- ดู config/url_prefix.py
_url_prefix = f'{settings.URL_PREFIX}/' if settings.URL_PREFIX else ''

urlpatterns = [
    path(_url_prefix, include('meters.urls')),
    # บนเซิร์ฟเวอร์ waitress ไม่ส่งไฟล์ static เอง (runserver ทำให้เฉพาะตอน DEBUG) จึงส่งจาก STATIC_ROOT
    # ที่ collectstatic รวมไว้ผ่าน Django แบบเดียวกับ royal_web -- ผู้ใช้น้อย ไม่ต้องให้ IIS เสิร์ฟแยก
    re_path(rf'^{_url_prefix}static/(?P<path>.*)$', login_not_required(serve),
            {'document_root': settings.STATIC_ROOT}, name='static_files'),
]

handler404 = 'meters.views.errors.page_not_found'
