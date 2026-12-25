"""
ประกาศปิดปรับปรุงล่วงหน้า -- หน้าเว็บแทนคำสั่ง `maintenance announce` (ผู้ใช้สั่งทำ 2026-12-08)

- เข้าได้เฉพาะผู้ดูแลระบบที่อยู่หน่วยงาน CMS_ANNOUNCE_DEPT_CODES (ANNOUNCE_URL_NAMES ใน permissions.py)
- เขียนแค่ไฟล์ใน var/ ผ่าน meters/maintenance.py ไม่แตะ SQL Server ตรวจค่าชุดเดียวกับคำสั่ง
- ถึงเวลาเริ่ม ระบบปิดปรับปรุงให้อัตโนมัติจนถึงเวลาสิ้นสุด (maintenance.scheduled_closure) ผู้ดูแลเปิดหน้านี้ระหว่างปิดได้
  ผ่านลิงก์ผ่านที่แสดงในหน้า เพื่อยกเลิก (= เปิดระบบทันที) หรือขยายเวลาสิ้นสุด
- ระหว่าง "ดูในมุมมองกลุ่ม" บันทึกไม่ได้ (middleware ปฏิเสธ POST)
- ผลที่บันทึกลง activity log ผ่าน log_middleware (request.activity_result)
"""
from datetime import timedelta

from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone

from ..maintenance import (
    ANNOUNCE_DAYS,
    ANNOUNCE_URGENT,
    bypass_url,
    clear_announcement,
    describe_announcement,
    save_announcement,
    stored_announcement,
)
from ..utils import thai_datetime


def _summary(stored):
    when = describe_announcement(stored, stored['start'])['when']
    return when + (f" · {stored['message']}" if stored['message'] else '')


def maintenance_announce(request):
    error = ''
    typed = {}
    if request.method == 'POST':
        if request.POST.get('action') == 'clear':
            old = stored_announcement()
            clear_announcement()
            if old:
                request.activity_result = {'announce': 'ยกเลิกประกาศ ' + _summary(old)}
            return redirect(f"{reverse('maintenance_announce')}?cleared=1")
        typed = {key: request.POST.get(key, '') for key in ('start', 'end', 'message')}
        try:
            stored = save_announcement(typed['start'], typed['end'], typed['message'])
        except ValueError as exc:
            error = str(exc)
        else:
            request.activity_result = {'announce': 'ตั้งประกาศ ' + _summary(stored)}
            return redirect(f"{reverse('maintenance_announce')}?saved=1")

    stored = stored_announcement()
    now = timezone.now()
    if stored and stored['end'] <= now:
        stored = None  # ประกาศที่จบช่วงปิดแล้วไม่มีผลกับใคร -- ให้หน้าเริ่มใหม่ได้เลย
    closing_now = bool(stored) and stored['start'] <= now
    shown_from = stored and stored['start'] - timedelta(days=ANNOUNCE_DAYS)
    return render(request, 'meters/maintenance_announce.html', {
        'stored': stored,
        'shown_from': shown_from and thai_datetime(timezone.localtime(shown_from)),
        'showing_now': bool(stored) and shown_from <= now,
        'closing_now': closing_now,
        'closing_until': closing_now and thai_datetime(stored['end']),
        'bypass_link': stored and stored['bypass_token'] and bypass_url(stored['bypass_token']),
        # ตัวอย่างแถบทั้งสองแบบที่ผู้ใช้จะเห็น: วันก่อนเริ่ม (เหลือง ปิดได้) และช่วงใกล้เวลา (ส้ม ปิดไม่ได้)
        'preview_banner': stored and describe_announcement(stored, stored['start'] - timedelta(days=1)),
        'preview_urgent': stored and describe_announcement(stored, stored['start'] - ANNOUNCE_URGENT / 2),
        'urgent_hours': int(ANNOUNCE_URGENT.total_seconds() // 3600),
        'start_value': typed.get('start') or (stored and f"{stored['start']:%Y-%m-%dT%H:%M}") or '',
        'end_value': typed.get('end') or (stored and f"{stored['end']:%Y-%m-%dT%H:%M}") or '',
        'message_value': typed.get('message') if typed else (stored and stored['message']) or '',
        # ระหว่างปิดอยู่ เวลาเริ่มเดิมผ่านไปแล้ว -- ไม่ตั้ง min ไม่งั้นเบราว์เซอร์ไม่ยอมส่งฟอร์มขยายเวลา
        'min_value': '' if closing_now else f'{timezone.localtime(now):%Y-%m-%dT%H:%M}',
        'announce_days': ANNOUNCE_DAYS,
        'error': error,
        'saved': request.GET.get('saved') == '1',
        'cleared': request.GET.get('cleared') == '1',
    })
