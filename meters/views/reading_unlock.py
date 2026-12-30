# meters/views/reading_unlock.py
"""
ผู้ดูแลระบบปลดล็อกเลขอ่านที่ตั้งหนี้ SAP แล้ว -- เข้าจากปุ่มในหน้าแก้ไขมิเตอร์ (partials/meter_panel.html)
เข้าได้เฉพาะผู้ดูแลระบบ (ADMIN_URL_NAMES) ระหว่างดูในมุมมองกลุ่มบันทึกไม่ได้ (middleware)
log เขียนใน transaction เดียวกับงาน (services/reading_unlock.py) จึงอยู่ใน EXCLUDE ของ log_middleware
"""
import logging

from django.shortcuts import redirect, render
from django.urls import reverse

from ..services import reading_unlock as service
from ..utils import THAI_MONTHS, thai_date

logger = logging.getLogger(__name__)


def _edit_url(target):
    return (f"{reverse('edit_meter', args=[target['subarea_id']])}"
            f"?year={target['year']}&month={target['month']}&contract={target['contract_id']}")


def reading_unlock(request, reading_id):
    error, reason = '', ''
    if request.method == 'POST':
        reason = request.POST.get('reason', '').strip()
        if request.POST.get('sap_cancelled') != '1':
            error = 'กรุณาติ๊กยืนยันว่าฝ่ายบัญชียกเลิกเอกสารใน SAP แล้ว'
        elif not reason or len(reason) > service.MAX_REASON_LEN:
            error = f'กรุณาระบุเหตุผล ไม่เกิน {service.MAX_REASON_LEN} ตัวอักษร'
        else:
            try:
                document = service.unlock_billed_document(
                    reading_id, request.POST.get('doc', ''), reason, request.user.get_username())
                return redirect(f"{_edit_url(document['target'])}&unlocked=1")
            except service.ReadingUnlockError as exc:
                error = str(exc)
            except Exception:
                logger.exception('unlock_billed_document failed reading_id=%s', reading_id)
                error = 'ปลดล็อกไม่สำเร็จ เกิดข้อผิดพลาดจากระบบฐานข้อมูล ยังไม่มีข้อมูลใดเปลี่ยน กรุณาลองใหม่'

    document = service.fetch_billed_document(reading_id)
    if not document:
        # ยังไม่ตั้งหนี้ / ปลดไปแล้ว / ไม่มีเลขอ่านนี้
        return render(request, 'meters/404.html', status=404)
    for row in document['readings']:
        row['period'] = f"{THAI_MONTHS[row['month'] - 1]} {row['year']}"
        row['type_label'] = 'น้ำ' if int(row['type_cd']) == 9 else 'ไฟ'
    return render(request, 'meters/reading_unlock.html', {
        'document': document, 'fi_date_label': thai_date(document['fi_date']),
        'back_url': _edit_url(document['target']), 'error': error, 'reason': reason,
        'max_reason_len': service.MAX_REASON_LEN,
    })
