"""
รัน CMS แบบ production ด้วย waitress (Windows Service ผ่าน NSSM หลัง IIS reverse proxy) -- แบบเดียวกับ royal_web
ค่าอ่านจาก .env:
  WAITRESS_HOST           ที่อยู่ที่ฟัง (ค่าเริ่มต้น 127.0.0.1 รับเฉพาะจาก IIS บนเครื่องเดียวกัน)
  WAITRESS_PORT           port ที่ฟัง (ค่าเริ่มต้น 5010 -- 5005/5006 เป็นของ royal_web)
  WAITRESS_THREADS        จำนวน thread (ค่าเริ่มต้น 8)
  WAITRESS_TRUSTED_PROXY  proxy ที่เชื่อถือ (ค่าเริ่มต้น 127.0.0.1 คือ IIS เครื่องเดียวกัน)
ไม่ใช้ url_prefix ของ waitress: URLconf ของ CMS รับ /cms/... เองจาก DJANGO_SCRIPT_NAME
ดังนั้น IIS ต้องส่ง path เต็ม (/cms/...) มาโดยไม่ตัด prefix
"""
import os
import sys

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

from decouple import config  # noqa: E402
from waitress import serve  # noqa: E402

from config.wsgi import application  # noqa: E402


def main():
    host = config("WAITRESS_HOST", default="127.0.0.1")
    port = config("WAITRESS_PORT", default=5010, cast=int)
    threads = config("WAITRESS_THREADS", default=8, cast=int)
    print(f"CMS: http://{host}:{port}/ (threads={threads})", flush=True)
    serve(
        application,
        host=host,
        port=port,
        threads=threads,
        trusted_proxy=config("WAITRESS_TRUSTED_PROXY", default="127.0.0.1"),
        trusted_proxy_count=1,
        trusted_proxy_headers={"x-forwarded-for", "x-forwarded-proto"},
        ident="cms",
    )


if __name__ == "__main__":
    sys.exit(main())
