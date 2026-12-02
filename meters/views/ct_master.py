"""หน้า master อัตรา CT -- เพิ่มอัตรา / เปิด-ปิดใช้งาน (สิทธิ์เดียวกับจัดการระบบไฟฟ้า)"""
import logging

from django.shortcuts import redirect, render
from django.urls import reverse

from ..services import ct_master as service
from ..services.billing import CT_SECONDARY

logger = logging.getLogger(__name__)


def ct_master(request):
    error = ''
    if request.method == 'POST':
        user = request.user.get_username()
        try:
            if request.POST.get('action') == 'toggle':
                active = request.POST.get('active') == '1'
                primary = service.set_ct_active(int(request.POST.get('ct_id', '0')), active, user)
                if primary is not None:
                    request.activity_result = {'ct': f'{"เปิด" if active else "ปิด"}ใช้งาน {primary}/{CT_SECONDARY}'}
            else:
                raw = (request.POST.get('ct_primary') or '').replace(',', '').strip()
                primary = int(raw) if raw.isdigit() else None
                service.add_ct_ratio(primary, user)
                request.activity_result = {'ct': f'เพิ่ม {primary}/{CT_SECONDARY}'}
            return redirect(reverse('ct_master'))
        except ValueError as exc:
            error = str(exc)
        except Exception:
            logger.exception('ct_master: บันทึกไม่สำเร็จ')
            error = 'บันทึกไม่สำเร็จ -- เกิดข้อผิดพลาดจากระบบฐานข้อมูล กรุณาลองใหม่อีกครั้ง'
    try:
        ratios = service.fetch_ct_ratios()
    except Exception:
        logger.exception('ct_master: อ่านไม่สำเร็จ')
        ratios, error = [], error or 'อ่าน master อัตรา CT ไม่สำเร็จ'
    for r in ratios:
        r['multiplier'] = r['Ct_primary'] // CT_SECONDARY if r['Ct_primary'] % CT_SECONDARY == 0 \
            else round(r['Ct_primary'] / CT_SECONDARY, 2)
    return render(request, 'meters/ct_master.html', {
        'ratios': ratios, 'error': error, 'ct_secondary': CT_SECONDARY,
        'typed': request.POST.get('ct_primary', '') if error else '',
    })
