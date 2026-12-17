"""
เข้ารหัส/ถอดรหัสข้อความด้วย Windows DPAPI แบบผูกกับเครื่อง (CRYPTPROTECT_LOCAL_MACHINE)
ถอดได้เฉพาะบนเครื่องที่เข้ารหัส ทุกบัญชีบนเครื่องนั้น (รวม service ที่รันเป็น SYSTEM) คัดลอกไปเครื่องอื่นจะถอดไม่ได้
ใช้กับ DB_PASSWORD_ENC ใน .env (สร้างด้วย deploy\\server\\encrypt_db_password.bat) -- แบบเดียวกับ royal_web
"""
import base64
import ctypes

CRYPTPROTECT_UI_FORBIDDEN = 0x1
CRYPTPROTECT_LOCAL_MACHINE = 0x4
ENTROPY = b"cms/SWU_contract"


class _Blob(ctypes.Structure):
    _fields_ = [("cbData", ctypes.c_uint32), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _blob(data):
    buf = ctypes.create_string_buffer(data, len(data))
    return _Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), buf


def _take(blob):
    try:
        return ctypes.string_at(blob.pbData, blob.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(blob.pbData)


def protect(text):
    data, _keep = _blob(text.encode("utf-8"))
    ent, _keep2 = _blob(ENTROPY)
    out = _Blob()
    if not ctypes.windll.crypt32.CryptProtectData(ctypes.byref(data), "cms", ctypes.byref(ent), None, None,
                                                  CRYPTPROTECT_UI_FORBIDDEN | CRYPTPROTECT_LOCAL_MACHINE,
                                                  ctypes.byref(out)):
        raise ctypes.WinError()
    return base64.b64encode(_take(out)).decode("ascii")


def unprotect(token):
    data, _keep = _blob(base64.b64decode(token))
    ent, _keep2 = _blob(ENTROPY)
    out = _Blob()
    if not ctypes.windll.crypt32.CryptUnprotectData(ctypes.byref(data), None, ctypes.byref(ent), None, None,
                                                    CRYPTPROTECT_UI_FORBIDDEN, ctypes.byref(out)):
        raise RuntimeError("ถอดรหัส DB_PASSWORD_ENC ไม่ได้ (เข้ารหัสจากเครื่องอื่น) "
                           "ให้รัน deploy\\server\\encrypt_db_password.bat บนเครื่องนี้ใหม่")
    return _take(out).decode("utf-8")
