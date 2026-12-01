import logging

from django.shortcuts import render
from django.views.decorators.http import require_GET

from ..services.space_profile import get_period_navigation, load_space_period, SpaceProfileError
from ..services.space_dashboard import summarize_spaces, grouped_spaces, dashboard_reference_data, fiscal_year_start, fiscal_months, occupancy_performance
from .dashboard import THAI_MONTHS
from ..permissions import has_menu_permission


logger = logging.getLogger(__name__)

PERFORMANCE_STYLES = {
    'urgent': {'text': 'text-red-700', 'surface': 'bg-red-50 border-red-200', 'chart': 'text-red-500'},
    'watch': {'text': 'text-orange-700', 'surface': 'bg-orange-50 border-orange-200', 'chart': 'text-orange-500'},
    'target': {'text': 'text-sky-700', 'surface': 'bg-sky-50 border-sky-200', 'chart': 'text-sky-500'},
    'above': {'text': 'text-emerald-700', 'surface': 'bg-emerald-50 border-emerald-200', 'chart': 'text-emerald-500'},
    'empty': {'text': 'text-gray-500', 'surface': 'bg-gray-50 border-gray-200', 'chart': 'text-gray-300'},
}


def performance_context(summary):
    result = occupancy_performance(summary)
    return {**result, **PERFORMANCE_STYLES[result['status']]}


@require_GET
def space_dashboard(request):
    if not has_menu_permission(request.session.get('cms_permissions', {}), 'space_dashboard_view'):
        return render(request, 'meters/404.html', status=404)
    context = {}
    try:
        active, closed = get_period_navigation()
        dates = sorted(set(closed + ([active] if active else [])), reverse=True)
        selected = request.GET.get('period')
        if 'month' in request.GET or 'year' in request.GET:
            try:
                month, year = int(request.GET.get('month', '')), int(request.GET.get('year', '')) - 543
            except (TypeError, ValueError):
                raise SpaceProfileError('กรุณาเลือกเดือนและปีที่ถูกต้อง')
            target = next((day for day in dates if (day.year, day.month) == (year, month)), None)
            if target is None:
                raise SpaceProfileError('ไม่พบรอบข้อมูลของเดือนและปีที่เลือก')
        else:
            target = next((day for day in dates if day.isoformat() == selected), None) if selected else (active or next(iter(dates), None))
        context['periods'] = [{'value': day.isoformat(), 'label': f'{THAI_MONTHS[day.month - 1]} {day.year + 543}'} for day in dates]
        context['calendar_periods'] = [
            {'year': day.year + 543, 'month': day.month, 'label': THAI_MONTHS[day.month - 1]}
            for day in sorted(dates)
        ]
        context['calendar_years'] = sorted({day.year + 543 for day in dates}, reverse=True)
        context['calendar_months'] = list(enumerate(THAI_MONTHS, 1))
        if selected and target is None:
            raise SpaceProfileError('ไม่พบรอบข้อมูลที่เลือก')
        if target:
            period = load_space_period(target)
            rows = period['rows']
            summary = summarize_spaces(rows)
            start_year = fiscal_year_start(target)
            locations, areas, months = dashboard_reference_data(start_year)
            if not period['closed']:
                months[(target.year, target.month)] = rows
            trend = [{'label': f'{THAI_MONTHS[month - 1]} {year + 543}', 'month': month,
                      'selected': (year, month) == (target.year, target.month),
                      'summary': summarize_spaces(months[(year, month)]) if (year, month) in months else None}
                     for year, month in fiscal_months(target)]
            short_months = ('ม.ค.', 'ก.พ.', 'มี.ค.', 'เม.ย.', 'พ.ค.', 'มิ.ย.',
                            'ก.ค.', 'ส.ค.', 'ก.ย.', 'ต.ค.', 'พ.ย.', 'ธ.ค.')
            for index, point in enumerate(trend):
                rate = point['summary']['rate'] if point['summary'] else None
                height = (rate or 0) * 1.4
                point.update({'short_label': short_months[point['month'] - 1], 'x': 52 + index * 51,
                              'bar_x': 39 + index * 51, 'bar_y': 180 - height,
                              'label_y': 173 - height, 'bar_height': height})
                point['performance'] = performance_context(point['summary']) if point['summary'] else None
            context.update({
                'pending_start': period.get('pending_start', False),
                'selected_month': target.month, 'selected_calendar_year': target.year + 543,
                'data_date_label': f'{target.day} {THAI_MONTHS[target.month - 1]} {target.year + 543}',
                'fiscal_year_be': start_year + 1 + 543,
                'fiscal_range': f'ต.ค. {start_year + 543} – ก.ย. {start_year + 1 + 543}',
                'performance': performance_context(summary),
                'selected_period': target.isoformat(), 'period_label': f'{THAI_MONTHS[target.month - 1]} {target.year + 543}',
                'year_be': target.year + 543, 'closed': period['closed'], 'summary': summary, 'trend': trend,
                'groups': [
                    {'title': 'วิทยาเขต / สถานที่ตั้ง', 'rows': grouped_spaces(rows, ('Location_id',), locations)},
                    {'title': 'ประเภทธุรกิจ', 'rows': grouped_spaces(rows, ('Business_Types_BI',))},
                    {'title': 'อาคาร / พื้นที่เช่า', 'rows': grouped_spaces(rows, ('Location_id', 'Area_id'), areas)},
                ],
                'cards': [('พื้นที่ทั้งหมด', summary['total']), ('เช่าอยู่', summary['occupied']),
                          ('ว่าง', summary['vacant']), ('สถานะอื่น / ไม่ระบุ', summary['other'])],
                'ring_offset': 100 - (summary['rate'] or 0),
            })
    except SpaceProfileError as exc:
        context['error'] = str(exc)
    except Exception as exc:
        logger.error('Space dashboard read failed error_type=%s', type(exc).__name__)
        context['error'] = 'ไม่สามารถโหลดข้อมูลสรุปได้ กรุณาลองใหม่'
    return render(request, 'meters/space_dashboard.html', context)
