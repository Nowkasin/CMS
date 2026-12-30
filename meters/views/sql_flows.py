"""
หน้า "คำสั่ง SQL ของระบบ" /admin/sql/ (ผู้ใช้สั่ง 2026-12-25) -- ดูอย่างเดียว ไม่รันคำสั่งที่แสดง

เข้าได้เฉพาะผู้ดูแลระบบที่อยู่หน่วยงาน CMS_ANNOUNCE_DEPT_CODES (ANNOUNCE_URL_NAMES ใน permissions.py)
ตัวหน้าไม่ต่อฐานข้อมูล ต่อเฉพาะตอนกด "ดูโค้ด" ของ SP/View (sql_object_code)
"""
import logging

import pyodbc
from django.http import JsonResponse
from django.shortcuts import render

from ..services.sql_catalog import fetch_object_code, sql_flows as load_flows
from ..utils import thai_datetime

logger = logging.getLogger(__name__)


def sql_flows(request):
    return render(request, 'meters/sql_flows.html', {'flows': load_flows()})


def sql_object_code(request, name):
    try:
        found = fetch_object_code(name)
    except pyodbc.Error:
        logger.exception('read object code failed name=%s', name)
        return JsonResponse({'error': 'ต่อฐานข้อมูลไม่ได้ ลองใหม่อีกครั้ง'}, status=503)
    if found is None:
        return JsonResponse({'error': 'ไม่มีรายการนี้ในหน้าคำสั่ง SQL'}, status=404)
    if not found['code']:
        return JsonResponse({'error': 'อ่านโค้ดไม่ได้: ไม่พบในฐานข้อมูลนี้ หรือบัญชีของเว็บไม่มีสิทธิ์ VIEW DEFINITION'})
    return JsonResponse({'code': found['code'], 'modified': thai_datetime(found['modified'])})
