"""
Django settings สำหรับโปรเจกต์ CMS

หมายเหตุสถาปัตยกรรม: ข้อมูลธุรกิจจริง (มิเตอร์/สัญญา/พื้นที่) ไม่ได้ผ่าน Django ORM
แต่คุยกับ SQL Server ตรงๆ ผ่าน pyodbc ใน meters/services.py (อ่านค่าเชื่อมต่อจาก .env
ด้วย python-decouple) ดังนั้น DATABASES ด้านล่างนี้ใช้ SQLite แยกต่างหาก
มีไว้แค่สำหรับกลไกภายในของ Django เอง (Session สำหรับเก็บข้อมูล staged
ระหว่าง step ของ wizard) เท่านั้น ไม่เกี่ยวกับข้อมูลจริง
"""
from pathlib import Path
from decouple import config
from django.utils.csp import CSP

from config.url_prefix import url_prefix_settings

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = config('DJANGO_SECRET_KEY')
DEBUG = config('DJANGO_DEBUG', default=False, cast=bool)
ALLOWED_HOSTS = config('DJANGO_ALLOWED_HOSTS', default='localhost,127.0.0.1').split(',')
CSRF_TRUSTED_ORIGINS = [
    o.strip() for o in config('DJANGO_CSRF_TRUSTED_ORIGINS', default='').split(',') if o.strip()
]

# รองรับการวางระบบใต้ URL prefix เช่น https://server.example/cms/ -- รายละเอียดสองโหมดอยู่ใน config/url_prefix.py
# ค่าเริ่มต้น URLconf รับ /cms/... เอง (runserver และ IIS ที่ส่ง path เต็ม)
# DJANGO_PROXY_STRIPS_PREFIX=True เมื่อ rule ของ IIS ตัด /cms ออกก่อนส่งต่อแบบระบบอื่นบน erpcore
URL_PREFIX, SCRIPT_NAME_PREFIX, FORCE_SCRIPT_NAME = url_prefix_settings(
    config('DJANGO_SCRIPT_NAME', default=''),
    config('DJANGO_PROXY_STRIPS_PREFIX', default=False, cast=bool),
)

INSTALLED_APPS = [
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',   # จำเป็น: ใช้เก็บข้อมูล staged ระหว่าง step ของ wizard
    'django.contrib.staticfiles',
    'meters',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    # สองตัวนี้อยู่ก่อนโหมดปรับปรุง ให้หน้า 503 ได้ header (และ nonce) ด้วย
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    'django.middleware.csp.ContentSecurityPolicyMiddleware',
    # โหมดปรับปรุงระบบ (หน้า 503) -- ต้องอยู่ก่อน Session/Auth เพื่อไม่แตะฐานข้อมูลระหว่างปิดปรับปรุง
    'meters.maintenance.MaintenanceModeMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',  # จำเป็นสำหรับ request.session
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    # บล็อก IP ที่ยิงแบบเครื่องมือสแกน -- ต้องรู้ก่อนว่าล็อกอินอยู่ไหม แต่ต้องมาก่อนการพาไปหน้าล็อกอิน
    'meters.scan_guard.ScanGuardMiddleware',
    # ทุกหน้าต้องล็อกอิน ยกเว้น view ที่ติด @login_not_required
    'django.contrib.auth.middleware.LoginRequiredMiddleware',
    # ตรวจสิทธิ์เมนูจาก Session ซ้ำฝั่ง Server ป้องกันการพิมพ์ URL เข้าโดยตรง
    'meters.permission_middleware.CMSMenuPermissionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'meters.log_middleware.ActivityLogMiddleware',
]

ROOT_URLCONF = 'config.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.template.context_processors.csp',
                'django.contrib.auth.context_processors.auth',
                'meters.context_processors.cms_ui',
                'meters.context_processors.cms_environment',
                'meters.context_processors.cms_announcement',
                'meters.context_processors.cms_security_alerts',
            ],
        },
    },
]

WSGI_APPLICATION = 'config.wsgi.application'

# -----------------------------------------------------------------------
# DB ของ Django เอง (ใช้แค่เก็บ session) - ไม่ใช่ SQL Server ธุรกิจจริง
# ข้อมูลจริงต่อผ่าน pyodbc ใน meters/services.py แยกต่างหาก อ่านค่าจาก .env
# (DB_NAME, DB_USER, DB_PASSWORD, DB_HOST, DB_PORT, DB_ODBC_DRIVER)
# -----------------------------------------------------------------------
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': BASE_DIR / 'db.sqlite3',
        # session ของ wizard นำเข้า Excel ใหญ่ได้หลาย MB และ SQLite ล็อกทั้งไฟล์ตอนเขียน
        # ถ้ามีหลาย worker/ผู้ใช้พร้อมกันจะเจอ "database is locked" ได้ จึง:
        #   WAL           -- ผู้อ่านไม่ถูกบล็อกระหว่างมีคนเขียน
        #   IMMEDIATE     -- ขอล็อกเขียนตั้งแต่ต้นทรานแซกชัน (กัน deadlock แบบ upgrade lock)
        #   timeout 20 วิ -- รอคิวแทนการ error ทันที
        'OPTIONS': {
            'timeout': 20,
            'transaction_mode': 'IMMEDIATE',
            'init_command': 'PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL;',
        },
    }
}

# -----------------------------------------------------------------------
# Cache -- ใช้นับจำนวนครั้งล็อกอินผิด (meters/views/auth.py)
# ต้องเป็น cache ที่ทุก worker เห็นร่วมกัน ค่าเริ่มต้นของ Django (LocMemCache) แยกต่อ process
# จึงใช้ FileBasedCache (ไม่ต้องสร้างตารางเพิ่ม) -- ถ้ารันหลายเครื่องให้เปลี่ยนเป็น redis
# -----------------------------------------------------------------------
CACHES = {
    'default': {
        'BACKEND': 'django.core.cache.backends.filebased.FileBasedCache',
        'LOCATION': config('DJANGO_CACHE_DIR', default=str(BASE_DIR / 'var' / 'cache')),
        # ค่าเริ่มต้น 300: ยิงชื่อมั่วเกินนี้ระบบจะสุ่มลบตัวนับล็อกอินผิดทิ้ง
        'OPTIONS': {'MAX_ENTRIES': 10000},
    }
}

LANGUAGE_CODE = 'th'
TIME_ZONE = 'Asia/Bangkok'
USE_I18N = True
USE_TZ = True

STATIC_URL = f'{SCRIPT_NAME_PREFIX}/static/'
STATICFILES_DIRS = [BASE_DIR / 'static']
STATIC_ROOT = BASE_DIR / 'staticfiles'

DATA_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024

# -----------------------------------------------------------------------
# ขีดจำกัดการอัปโหลดไฟล์ Excel (ใช้ที่ meters/forms.py และ views/steppage.py)
#
# สองค่าข้างบนของ Django ไม่ใช่ขีดจำกัดขนาดไฟล์:
#   DATA_UPLOAD_MAX_MEMORY_SIZE คุมขนาด POST ที่ไม่ใช่ไฟล์
#   FILE_UPLOAD_MAX_MEMORY_SIZE เป็นเกณฑ์ว่าจะเก็บใน RAM หรือเขียนเป็นไฟล์ชั่วคราว
# ไฟล์ 500 MB จึงผ่านทั้งคู่ แล้วไปล้มที่ openpyxl -- ต้องจำกัดเองที่ฟอร์ม
#
# EXCEL_UPLOAD_MAX_ROWS จำกัดจำนวนแถวที่ parse ได้ เพราะข้อมูล staged ถูกเก็บใน
# session (ตาราง django_session ใน SQLite) วัดแล้วประมาณ 650 ไบต์ต่อแถว
# -> 5,000 แถว ประมาณ 3 MB ต่อ session ซึ่งยังรับได้
# ข้อมูลจริงมีมิเตอร์ 52 ตัว พื้นที่ย่อย 469 รายการ ไฟล์ปกติจึงไม่ใกล้เพดานนี้
# -----------------------------------------------------------------------
EXCEL_UPLOAD_MAX_SIZE = 10 * 1024 * 1024
EXCEL_UPLOAD_MAX_ROWS = 5000
# ขนาดหลังแตกไฟล์ -- .xlsx คือ zip ไฟล์เล็กที่จงใจบีบอัดมา (zip bomb) แตกออกเป็นหลาย GB จนเครื่องล่มได้
EXCEL_UPLOAD_MAX_UNZIPPED = 100 * 1024 * 1024

SESSION_ENGINE = 'django.contrib.sessions.backends.db'
SESSION_COOKIE_AGE = 60 * 60 * 2  # 2 ชั่วโมง พอสำหรับทำ wizard ให้จบ
# ต่ออายุทุก request -> หมดอายุ = ไม่ใช้งานครบ SESSION_COOKIE_AGE พอดี ให้ตัวนับถอยหลัง/คำเตือน 5 นาที (session_timer.js) ตรงกับเซิร์ฟเวอร์
SESSION_SAVE_EVERY_REQUEST = True
SESSION_COOKIE_PATH = f'{SCRIPT_NAME_PREFIX}/' if SCRIPT_NAME_PREFIX else '/'
CSRF_COOKIE_PATH = SESSION_COOKIE_PATH
CSRF_FAILURE_VIEW = 'meters.views.auth.csrf_failure'
# ตั้งชื่อ cookie ของ CMS เอง (แบบเดียวกับ incd_* ของ Incident) ให้แยกจากระบบ Django อื่นบนโดเมนเดียวกัน
# ดูใน F12 ได้ว่าเป็นของระบบไหน -- เปลี่ยนชื่อแล้วผู้ใช้ที่ล็อกอินค้างอยู่ต้องล็อกอินใหม่หนึ่งครั้ง
SESSION_COOKIE_NAME = config('DJANGO_SESSION_COOKIE_NAME', default='cms_sessionid')
CSRF_COOKIE_NAME = config('DJANGO_CSRF_COOKIE_NAME', default='cms_csrftoken')

# -----------------------------------------------------------------------
# ความปลอดภัยเมื่อเปิดใช้ผ่าน HTTPS (Production)
#
# DJANGO_HTTPS=True       -- ส่ง cookie session/CSRF เฉพาะ HTTPS และเปิด HSTS
#   ค่าเริ่มต้นเป็น False เพราะถ้าเปิดบนเครื่องที่ยังเป็น HTTP จะล็อกอินไม่ได้เลย
#   (เบราว์เซอร์ไม่ส่ง secure cookie กลับมา)
# DJANGO_BEHIND_PROXY=True -- IIS/Nginx รับ HTTPS แล้วส่งต่อเป็น HTTP ให้ Django
#   ต้องเปิดเพื่อให้ request.is_secure() ถูก -- เปิดเฉพาะเมื่อ proxy ตั้ง
#   X-Forwarded-Proto เองเสมอ ไม่งั้น client ปลอม header ได้
# -----------------------------------------------------------------------
USE_HTTPS = config('DJANGO_HTTPS', default=False, cast=bool)
SESSION_COOKIE_SECURE = USE_HTTPS
CSRF_COOKIE_SECURE = USE_HTTPS
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = 'Lax'
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = 'DENY'
SECURE_REFERRER_POLICY = 'same-origin'
# เบราว์เซอร์รันเฉพาะสคริปต์จากเว็บนี้ และ <script nonce="{{ csp_nonce }}"> เท่านั้น -- ข้อความที่ถูกฝังมากับข้อมูลจึงรันไม่ได้
# ห้ามใช้ onclick/onchange ในแท็ก ให้ใช้ data-* กับ ui.js (test_security.py ตรวจ)
# style ยังต้อง unsafe-inline เพราะ Template ใช้ style="..." หลายจุด
SECURE_CSP = {
    'default-src': [CSP.SELF],
    'script-src': [CSP.SELF, CSP.NONCE],
    'style-src': [CSP.SELF, CSP.UNSAFE_INLINE],
    'img-src': [CSP.SELF, 'data:'],
    'object-src': [CSP.NONE],
    'base-uri': [CSP.SELF],
    'form-action': [CSP.SELF],
    'frame-ancestors': [CSP.NONE],
}
# Cloudflare Turnstile ในหน้าล็อกอิน (meters/captcha.py) -- เว้นว่าง = ใช้ภาพ CAPTCHA ที่ระบบสร้างเอง
TURNSTILE_SITE_KEY = config('TURNSTILE_SITE_KEY', default='')
TURNSTILE_SECRET_KEY = config('TURNSTILE_SECRET_KEY', default='')
TURNSTILE_EXPECTED_HOSTNAME = config('TURNSTILE_EXPECTED_HOSTNAME', default='erpcore.swu.ac.th').strip().lower()
if TURNSTILE_SITE_KEY and TURNSTILE_SECRET_KEY:
    SECURE_CSP['script-src'].append('https://challenges.cloudflare.com')
    SECURE_CSP['frame-src'] = ['https://challenges.cloudflare.com']
if USE_HTTPS:
    SECURE_HSTS_SECONDS = config('DJANGO_HSTS_SECONDS', default=3600, cast=int)
if config('DJANGO_BEHIND_PROXY', default=False, cast=bool):
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
    USE_X_FORWARDED_HOST = True

# -----------------------------------------------------------------------
# Logging -- โค้ดหลายจุดพึ่ง logger.exception() แทนการโชว์ error ดิบบนหน้าเว็บ
# (นำเข้า Excel ล้ม, เขียน activity log ไม่สำเร็จ, ตรวจสิทธิ์ล้ม) จึงต้องลงไฟล์ให้ย้อนดูได้
# ไฟล์หมุนเวียนวันละไฟล์ เก็บ 30 วัน -- ห้าม log รหัสผ่าน/ข้อมูลใน .env (ดู AGENTS.md)
# -----------------------------------------------------------------------
LOG_DIR = Path(config('DJANGO_LOG_DIR', default=str(BASE_DIR / 'var' / 'logs')))
LOG_DIR.mkdir(parents=True, exist_ok=True)
LOG_LEVEL = config('DJANGO_LOG_LEVEL', default='INFO')

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'standard': {
            'format': '%(asctime)s %(levelname)s %(name)s: %(message)s',
        },
    },
    'handlers': {
        'console': {
            'class': 'logging.StreamHandler',
            'formatter': 'standard',
        },
        'file': {
            'class': 'logging.handlers.TimedRotatingFileHandler',
            'filename': str(LOG_DIR / 'cms.log'),
            'when': 'midnight',
            'backupCount': 30,
            'encoding': 'utf-8',
            # หลาย worker เขียนไฟล์เดียวกันได้ แต่การหมุนไฟล์ตอนเที่ยงคืนอาจชนกัน
            # delay=True เปิดไฟล์ตอนเขียนครั้งแรก ลดการถือ handle ค้าง
            'delay': True,
            'formatter': 'standard',
        },
    },
    'loggers': {
        'meters': {
            'handlers': ['console', 'file'],
            'level': LOG_LEVEL,
            'propagate': False,
        },
        # ปลอม Host, CSRF ไม่ผ่าน, คำขอผิดปกติ -- ไว้ย้อนดูเมื่อสงสัยว่าถูกโจมตี
        'django.security': {
            'handlers': ['console', 'file'],
            'level': 'WARNING',
            'propagate': False,
        },
        'django.request': {
            'handlers': ['console', 'file'],
            'level': 'ERROR',
            'propagate': False,
        },
    },
}

# -----------------------------------------------------------------------
# Authentication
#
# LDAP ตรวจรหัสผ่าน ส่วนตาราง SysUserGroupAssiciate/SysGroup ใน SQL Server เดิม
# ใช้ยืนยันว่าบุคคลนั้นมีสิทธิ์เข้า CMS รหัสผ่านจะไม่ถูกเก็บในระบบนี้
# -----------------------------------------------------------------------
AUTHENTICATION_BACKENDS = ['meters.auth_backend.BuasriLDAPBackend']
LOGIN_URL = 'login'
LOGIN_REDIRECT_URL = 'meter_list'
LOGOUT_REDIRECT_URL = 'login'

# -----------------------------------------------------------------------
# โหมดปรับปรุงระบบ (หน้า 503) -- ดูรายละเอียดที่ meters/maintenance.py
# ปกติเปิด/ปิดด้วย `python manage.py maintenance on|off` (ไม่ต้อง restart)
# CMS_MAINTENANCE_MODE=True ใช้เมื่อต้องการบังคับเปิดจาก .env
# -----------------------------------------------------------------------
CMS_MAINTENANCE_MODE = config('CMS_MAINTENANCE_MODE', default=False, cast=bool)
CMS_MAINTENANCE_FLAG_FILE = config(
    'CMS_MAINTENANCE_FLAG_FILE', default=str(BASE_DIR / 'var' / 'maintenance.json'),
)
CMS_MAINTENANCE_MESSAGE = config('CMS_MAINTENANCE_MESSAGE', default='')
CMS_MAINTENANCE_UNTIL = config('CMS_MAINTENANCE_UNTIL', default='')
CMS_MAINTENANCE_RETRY_AFTER = config('CMS_MAINTENANCE_RETRY_AFTER', default=3600, cast=int)
# รหัสลิงก์ผ่านสำหรับโหมดที่เปิดจาก .env (โหมดที่เปิดด้วยคำสั่ง maintenance on สุ่มรหัสให้เอง)
CMS_MAINTENANCE_BYPASS_TOKEN = config('CMS_MAINTENANCE_BYPASS_TOKEN', default='')
# IP ที่ยังเข้าระบบได้ระหว่างปรับปรุง (คั่นด้วย ,) -- เทียบกับ REMOTE_ADDR
# localhost (127.0.0.1 / ::1) ผ่านได้เสมอ ไม่ต้องใส่
CMS_MAINTENANCE_ALLOW_IPS = [
    ip.strip() for ip in config('CMS_MAINTENANCE_ALLOW_IPS', default='').split(',') if ip.strip()
]

# ดึงสิทธิ์เมนูจาก K2 ใหม่ทุกกี่วินาทีระหว่างที่ผู้ใช้ยังล็อกอินอยู่ (0 = ไม่ดึงใหม่ ใช้ค่าตอนล็อกอิน)
CMS_ACCESS_REFRESH_SECONDS = config('CMS_ACCESS_REFRESH_SECONDS', default=600, cast=int)

# ป้ายบอกสภาพแวดล้อมใต้เมนู เช่น CMS_ENVIRONMENT=DEV บนเครื่องที่ต่อ DBDEV
# ว่าง (ค่าเริ่มต้น) = Production ไม่แสดงป้าย -- ใส่แค่ชื่อสั้น ห้ามใส่ชื่อเครื่องหรือค่าเชื่อมต่อ
CMS_ENVIRONMENT = config('CMS_ENVIRONMENT', default='').strip()[:12]

# GroupId ใน SysGroup ที่ถือเป็นผู้ดูแลระบบ -- ใช้แสดงป้าย "ผู้ดูแลระบบ" ที่แถบบนเท่านั้น ไม่ได้ให้สิทธิ์เพิ่ม
# ค่าเริ่มต้น = "ผู้ดูแลระบบ ( Admin )" บน DEV ถ้า PRD ใช้ GroupId ต่างกันให้ตั้งใน .env (คั่นด้วย ,)
CMS_ADMIN_GROUP_IDS = [
    g.strip().upper() for g in config(
        'CMS_ADMIN_GROUP_IDS', default='9B148353-6383-40D7-B3B8-F04FC8C5A4C5',
    ).split(',') if g.strip()
]

# รหัสหน่วยงาน (CUR_DEPT_CD ใน v_sarabun_ess_Person) ที่ผู้ดูแลระบบตั้งประกาศปิดปรับปรุง
# และดูคำสั่ง SQL ของระบบได้ -- 5029 = ฝ่ายบริหารข้อมูลทรัพยากร
CMS_ANNOUNCE_DEPT_CODES = [
    c.strip() for c in config('CMS_ANNOUNCE_DEPT_CODES', default='5029').split(',') if c.strip()
]

# หน่วยงานที่แก้ค่าการคิดเงิน (หน่วยงาน/CT/ค่าสูญเสีย/ราคา) ของมิเตอร์แต่ละฝ่ายได้ (ผู้ใช้สั่ง 2026-12-14)
# รหัสคือ CUR_DEPT_CD -- 5024 ส่วนพัฒนากายภาพ (PHY), 5025 ส่วนพัฒนาความยั่งยืน (SUS) ผู้ดูแลระบบแก้ได้ทุกฝ่าย
CMS_OWNER_DEPT_CODES = {
    unit: [c.strip() for c in config(f'CMS_OWNER_DEPT_CODES_{unit}', default=default).split(',') if c.strip()]
    for unit, default in (('PHY', '5024'), ('SUS', '5025'))
}

LDAP_SERVER_URI = config('LDAP_SERVER_URI', default='')
LDAP_USER_DN_TEMPLATE = config('LDAP_USER_DN_TEMPLATE', default='')
LDAP_CONNECT_TIMEOUT = config('LDAP_CONNECT_TIMEOUT', default=5, cast=int)
LDAP_START_TLS = config('LDAP_START_TLS', default=False, cast=bool)
LDAP_TLS_VALIDATE = config('LDAP_TLS_VALIDATE', default=True, cast=bool)
LDAP_USERNAME_PATTERN = config(
    'LDAP_USERNAME_PATTERN',
    default=r'^[A-Za-z0-9._-]{1,64}$',
)

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# รอบแรกของข้อมูลพื้นที่ ก่อนมี Snapshot; หลังปิดรอบจะเลื่อนไปเดือนถัดไปอัตโนมัติ
SPACE_PROFILE_START_PERIOD = '202610'
