# meters/services/db.py
"""
เชื่อมต่อ SQL Server ธุรกิจจริงผ่าน pyodbc -- ทุกโมดูลใน services/ เรียกใช้ get_db_connection()
จากที่นี่ที่เดียว
"""
import pyodbc
from decouple import config


def _db_password():
    """บนเซิร์ฟเวอร์ใช้ DB_PASSWORD_ENC (เข้ารหัส DPAPI ผูกกับเครื่อง) ถ้ามี ไม่งั้นใช้ DB_PASSWORD"""
    enc = config('DB_PASSWORD_ENC', default='').strip()
    if enc:
        from meters.dpapi import unprotect
        return unprotect(enc)
    return config('DB_PASSWORD', default='')


def get_db_connection():
    """
    ต่อ SQL Server ธุรกิจจริงผ่าน pyodbc โดยอ่านค่าเชื่อมต่อจาก .env โดยตรง
    (ไม่ใช่จาก settings.DATABASES['default'] ซึ่งเป็น sqlite ที่ใช้แค่เก็บ session ของ Django เอง)
    ตัวแปรที่ต้องมีใน .env: DB_HOST, DB_PORT, DB_NAME, DB_USER, DB_PASSWORD, DB_ODBC_DRIVER
    """
    driver = config('DB_ODBC_DRIVER', default='ODBC Driver 17 for SQL Server')
    host = config('DB_HOST')
    port = config('DB_PORT', default='1433')
    name = config('DB_NAME')
    user = config('DB_USER')
    password = _db_password()

    missing = [k for k, v in {
        'DB_HOST': host, 'DB_NAME': name, 'DB_USER': user, 'DB_PASSWORD': password,
    }.items() if not v]
    if missing:
        raise RuntimeError(
            f"ค่าเชื่อมต่อ SQL Server ขาดหายไปใน .env: {', '.join(missing)} "
            f"กรุณาตรวจสอบไฟล์ .env ที่ root โปรเจกต์"
        )

    # escape ปีกกาใน password กัน connection string พังถ้ารหัสผ่านมี { หรือ } อยู่จริง
    safe_password = str(password).replace('}', '}}')

    conn_str = (
        f"DRIVER={{{driver}}};"
        f"SERVER={host},{port};"
        f"DATABASE={name};"
        f"UID={user};"
        f"PWD={{{safe_password}}};"
    )
    # ODBC Driver 18 เข้ารหัสและตรวจ certificate เป็นค่าเริ่มต้น -- SQL Server ของมหาวิทยาลัยใช้ certificate
    # ที่ Windows ไม่เชื่อถือ ถ้าเปิดค่านี้การเชื่อมต่อยังเข้ารหัส แต่ไม่ตรวจผู้ออก certificate
    if config('DB_TRUST_SERVER_CERT', default=False, cast=bool):
        conn_str += "TrustServerCertificate=yes;"
    return pyodbc.connect(conn_str)