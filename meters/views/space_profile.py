import calendar
import logging
from datetime import date

from django.core.paginator import Paginator
from django.shortcuts import render, redirect
from django.urls import reverse
from urllib.parse import urlencode
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from .dashboard import THAI_MONTHS
from ..services.space_profile import (
    load_space_period, save_space_details, close_space_period, get_period_navigation, SpaceProfileError,
    space_filter_options, filter_space_rows, cancelled_space_details, is_cancelled_row, space_fill_status,
    FILL_STATUS_COMPLETE, FILL_STATUS_INCOMPLETE, FILL_STATUS_CANCELLED,
)
from ..forms import SpacePeriodForm, SpaceDetailsForm, SpaceFilterForm, SpacePeriodActionForm
from ..services.business_types import fetch_business_types
from ..services.space_objectives import fetch_space_objectives


logger = logging.getLogger(__name__)


@require_http_methods(['GET', 'POST'])
def space_profile_preview(request, subarea_id=None):
    """รายการตรวจข้อมูลรายเดือน และหน้ารายละเอียดพื้นที่แยกจากรายการ"""
    today = timezone.localdate()
    permissions = request.session.get('cms_permissions', {})
    if not permissions.get('space_profile_view'):
        return render(request, 'meters/404.html', status=404)
    can_edit = True
    if request.method == 'POST':
        action = request.POST.get('action')
        if action not in ('save', 'close') or (action == 'close' and (subarea_id is not None or request.POST.get('tab') == 'history')):
            return render(request, 'meters/404.html', status=404)
    active_date = None
    closed_dates = []
    navigation_error = ''
    try:
        active_date, closed_dates = get_period_navigation()
    except Exception as exc:
        logger.error('Space periods query failed error_type=%s', type(exc).__name__)
        navigation_error = 'ไม่สามารถโหลดรอบข้อมูลได้ กรุณาลองใหม่'
    default_date = active_date or today
    month, year_be = default_date.month, default_date.year + 543
    period_error = ''
    params = request.POST if request.method == 'POST' else request.GET
    # สถานที่ตั้งเลือกได้หลายค่า จึงเก็บเป็น list และต้อง urlencode แบบ doseq ทุกจุด
    filter_params = {
        name: [value for value in params.getlist(name) if value] if name == 'location' else params.get(name, '')
        for name in ('business', 'location', 'area_status', 'fill_status', 'q')
    }
    if not filter_params['q'].strip():
        filter_params.pop('q')
    if not filter_params['fill_status']:
        filter_params.pop('fill_status')
    filter_hidden = [(name, value) for name, values in filter_params.items()
                     for value in (values if isinstance(values, list) else [values])]
    tab = 'history' if params.get('tab') == 'history' else 'work'
    if tab == 'history':
        requested = params.get('period', '')
        selected_date = next((d for d in closed_dates if d.isoformat() == requested), None)
        if not requested and closed_dates:
            selected_date = closed_dates[0]
        if selected_date:
            month, year_be = selected_date.month, selected_date.year + 543
        elif requested:
            period_error = 'ไม่พบรอบประวัติที่เลือก'
    period_form = SpacePeriodForm({'month': params.get('month', month) if tab == 'work' else month, 'year': params.get('year', year_be) if tab == 'work' else year_be})
    if period_form.is_valid():
        month, year_be = period_form.cleaned_data['month'], period_form.cleaned_data['year']
    else:
        period_error = 'กรุณาเลือกเดือนและปีที่ถูกต้อง'

    year = year_be - 543
    target_date = date(year, month, calendar.monthrange(year, month)[1])
    rows = []
    data_error = navigation_error
    closed = editable = False
    period_open = reopened = False
    pending_start = False
    cancelled_rows = []
    action_error = ''
    details_form = None
    if request.method == 'POST' and not period_error and not data_error:
        try:
            action = request.POST.get('action')
            if tab == 'history':
                raise SpaceProfileError('ประวัติรายเดือนเปิดดูได้อย่างเดียว')
            if action == 'close':
                close_form = SpacePeriodActionForm(request.POST)
                if not close_form.is_valid() or close_form.cleaned_data['period'] != target_date or target_date != active_date:
                    raise SpaceProfileError('กรุณาปิดเฉพาะรอบที่กำลังจัดทำ และตรวจสอบเดือนที่เลือก')
                close_space_period(target_date, request.user.get_username())
                request.activity_result = {'space_period': target_date.isoformat(), 'period_action': 'close'}
                return redirect(reverse('space_profile_preview') + '?' + urlencode({
                    'tab': 'history', 'period': target_date.isoformat(), 'result': 'close',
                }))
            elif action == 'save':
                if subarea_id is None:
                    raise SpaceProfileError('กรุณาเปิดพื้นที่ที่ต้องการแก้ไขจากรายการ')
                cancel_area = request.POST.get('cancel_area') == '1'
                if cancel_area:
                    # ปุ่ม "ยกเลิกพื้นที่": ไม่อ่านค่าที่กรอกในฟอร์ม ใช้ค่า "ยกเลิก" ทั้ง 5 ช่องจาก server
                    save_space_details(target_date, subarea_id, cancelled_space_details(), request.user.get_username())
                else:
                    details_form = SpaceDetailsForm(request.POST)
                    if details_form.is_valid():
                        save_space_details(target_date, subarea_id, details_form.as_details(), request.user.get_username())
                    else:
                        raise SpaceProfileError('กรุณาตรวจสอบข้อมูลที่กรอกให้ครบและไม่เกินความยาวที่กำหนด')
            else:
                raise SpaceProfileError('ไม่พบการดำเนินการที่ระบุ')
            result = {'result': 'cancel_area', 'area': subarea_id} if action == 'save' and cancel_area else {'result': action}
            query = urlencode({'month': month, 'year': year_be, 'page': params.get('page', '1'), **result, **filter_params}, doseq=True)
            return redirect(f"{reverse('space_profile_preview')}?{query}")
        except SpaceProfileError as exc:
            action_error = str(exc)
        except Exception as exc:
            logger.error('Space profile write failed error_type=%s', type(exc).__name__)
            action_error = 'บันทึกไม่สำเร็จ กรุณาลองใหม่อีกครั้ง'
    if not period_error and not data_error and (tab == 'work' or closed_dates):
        try:
            if tab == 'work' and target_date != active_date:
                raise SpaceProfileError('กรุณาจัดทำรอบปัจจุบันให้เสร็จก่อนเริ่มเดือนถัดไป')
            if tab == 'history' and target_date not in closed_dates:
                raise SpaceProfileError('ไม่พบรอบที่ปิดแล้ว')
            period = load_space_period(target_date, report=tab == 'history')
            rows, closed, editable = period['rows'], period['closed'], period['editable']
            period_open = editable
            reopened = period.get('reopened', False)
            pending_start = period.get('pending_start', False)
            cancelled_rows = period.get('cancelled_rows', []) if tab == 'history' else []
            if tab == 'history':
                editable = False
            editable = editable and can_edit
        except SpaceProfileError as exc:
            period_error = str(exc)
        except Exception as exc:
            logger.error('Space snapshot query failed error_type=%s', type(exc).__name__)
            data_error = 'ไม่สามารถโหลดข้อมูลพื้นที่ได้ กรุณาลองใหม่อีกครั้ง'
    # แท็บประวัติ: รวมรายการยกเลิกจาก Snapshot เพื่อให้เลือกดูได้ แต่ซ่อนไว้จนกว่าจะกรอง "ยกเลิก"
    display_rows = sorted(rows + cancelled_rows, key=lambda row: str(row.get('SubArea_id') or ''))
    for row in display_rows:
        row['fill_status'] = space_fill_status(row)
    selected_id = subarea_id or ''
    selected_space = next((row for row in display_rows if str(row['SubArea_id']) == selected_id), None)
    filter_form = SpaceFilterForm(filter_params, options=space_filter_options(display_rows), history=tab == 'history')
    filters_valid = filter_form.is_valid()
    include_cancelled = tab == 'work'
    filtered_rows = filter_space_rows(display_rows, filter_form.cleaned_data, include_cancelled=include_cancelled) if filters_valid else []
    # ยอดแต่ละสถานะคิดจากตัวกรองอื่นทั้งหมด ยกเว้นสถานะการกรอก เพื่อให้กดสลับดูแต่ละกลุ่มได้
    facet_rows = filter_space_rows(display_rows, {**filter_form.cleaned_data, 'fill_status': ''}) if filters_valid else []
    status_counts = {status: sum(row['fill_status'] == status for row in facet_rows)
                     for status in (FILL_STATUS_COMPLETE, FILL_STATUS_INCOMPLETE, FILL_STATUS_CANCELLED)}
    page_obj = Paginator(filtered_rows, 20).get_page(params.get('page'))
    if details_form is None:
        selected = selected_space or {}
        details_form = SpaceDetailsForm(initial={
            'floor': selected.get('Floor_BI'), 'products': selected.get('Shop_Sell_BI'),
            'business_type': selected.get('Business_Types_BI'), 'shop_name': selected.get('Shop_name_BI'),
            'purpose': selected.get('Objective_Desc_BI'),
        })
    business_types_error = False
    business_type_selected = str(details_form['business_type'].value() or '').strip()
    objectives_error = False
    purpose_selected = str(details_form['purpose'].value() or '').strip()
    if subarea_id is not None and selected_space:
        try:
            business_types = fetch_business_types() if editable else []
        except Exception as exc:
            logger.error('Business type lookup failed error_type=%s', type(exc).__name__)
            business_types = []
            business_types_error = True
        details_form.set_business_types(
            business_types,
            details_form['business_type'].value() or selected_space.get('Business_Types_BI'),
        )
        try:
            objectives = fetch_space_objectives() if editable else []
        except Exception as exc:
            logger.error('Space objective lookup failed error_type=%s', type(exc).__name__)
            objectives = []
            objectives_error = True
        details_form.set_objectives(objectives, purpose_selected)
    base_query = {'month': month, 'year': year_be, 'tab': tab, 'period': target_date.isoformat()}
    list_query = urlencode({**base_query, **filter_params}, doseq=True)
    current_status = filter_params.get('fill_status') or ''
    status_links = [
        {'key': key, 'label': label, 'count': status_counts.get(key, 0), 'active': current_status == key,
         'url': '?' + urlencode({**base_query, **filter_params, 'fill_status': '' if current_status == key else key}, doseq=True)}
        for key, label in ((FILL_STATUS_COMPLETE, 'กรอกครบ'), (FILL_STATUS_INCOMPLETE, 'ยังไม่ครบ'), (FILL_STATUS_CANCELLED, 'ยกเลิก'))
    ]
    return_query = urlencode({**base_query, **filter_params, 'page': page_obj.number}, doseq=True)
    return render(request, 'meters/space_profile_detail.html' if subarea_id is not None else 'meters/space_profile_preview.html', {
        'return_url': f"{reverse('space_profile_preview')}?{return_query}",
        'list_query': list_query,
        'clear_filter_url': '?' + urlencode(base_query),
        'filter_form': filter_form,
        'filter_params': filter_params,
        'filter_hidden': filter_hidden,
        'filter_error': not filters_valid,
        'has_filters': any(filter_params.values()),
        'total_count': len(display_rows),
        'period_total_count': len(rows),
        'tab': tab,
        'active_period_label': f'{THAI_MONTHS[default_date.month - 1]} {default_date.year + 543}',
        'closed_periods': [{'value': d.isoformat(), 'label': f'{THAI_MONTHS[d.month - 1]} {d.year + 543}'} for d in closed_dates],
        'selected_period': target_date.isoformat(),
        'has_history': bool(closed_dates),
        'closed': closed, 'editable': editable,
        'can_close': editable and target_date <= today and bool(rows),
        'just_closed': request.GET.get('result') == 'close',
        'reopened': reopened,
        'pending_start': pending_start,
        'period_start_label': f'1 {THAI_MONTHS[month - 1]} {year_be}',
        'status_links': status_links,
        'viewing_cancelled': current_status == FILL_STATUS_CANCELLED,
        'action_error': action_error,
        'details_form': details_form,
        'business_types_error': business_types_error,
        'business_type_selected': business_type_selected,
        'objectives_error': objectives_error,
        'purpose_selected': purpose_selected,
        'saved': request.GET.get('result') == 'save',
        'cancelled_area': request.GET.get('area', '') if request.GET.get('result') == 'cancel_area' else '',
        'area_cancelled': bool(selected_space) and is_cancelled_row(selected_space),
        'page_obj': page_obj,
        'selected_space': selected_space,
        'data_error': data_error,
        'selection_error': bool(subarea_id is not None and not selected_space and not data_error and not period_error),
        'months': list(enumerate(THAI_MONTHS, start=1)),
        'years': sorted(set(range(today.year + 543 - 10, today.year + 543 + 2)) | {year_be}, reverse=True),
        'selected_month': month,
        'selected_year': year_be,
        'period_label': f'{THAI_MONTHS[month - 1]} {year_be}',
        'snapshot_date_label': f'{target_date.day} {THAI_MONTHS[month - 1]} {year_be}',
        'target_date_value': target_date.strftime('%Y%m%d'),
        'period_error': period_error,
    })
