import logging
from urllib.parse import urlencode

from django.core.paginator import Paginator
from django.shortcuts import render
from django.views.decorators.http import require_GET

from ..services.space_comparison import compare_closed_space_periods
from ..services.space_profile import get_period_navigation, SpaceProfileError
from ..forms import SpaceComparisonFilterForm
from .dashboard import THAI_MONTHS


logger = logging.getLogger(__name__)


@require_GET
def space_period_comparison(request):
    if not request.session.get('cms_permissions', {}).get('space_profile_view'):
        return render(request, 'meters/404.html', status=404)
    form = SpaceComparisonFilterForm(request.GET)
    context = {'tab': 'comparison', 'comparison_query': '', 'comparison_page': None, 'comparison_filter': form}
    if not form.is_valid():
        context['comparison_error'] = 'กรุณาตรวจสอบประเภทการเปลี่ยนแปลงและคำค้นไม่เกิน 200 ตัวอักษร'
        return render(request, 'meters/space_period_comparison.html', context)
    kind, query = form.cleaned_data['kind'] or 'all', form.cleaned_data['q']
    context.update({'selected_kind': kind, 'search_query': query})
    try:
        _, dates = get_period_navigation()
        dates = sorted(set(dates), reverse=True)
        if dates:
            latest = dates[0]
            context['period_label'] = f'{THAI_MONTHS[latest.month - 1]} {latest.year + 543}'
        if len(dates) >= 2:
            previous = dates[1]
            context['comparison_previous_label'] = f'{THAI_MONTHS[previous.month - 1]} {previous.year + 543}'
            result = compare_closed_space_periods(latest, previous)
            context['comparison'] = result
            rows = result.get('unchanged_rows', []) if kind == 'unchanged' else result['changes']
            if kind not in ('all', 'unchanged'):
                rows = [row for row in rows if row['kind'] == kind]
            tokens = query.casefold().split()
            rows = [row for row in rows if all(token in f"{row['code']} {row.get('name') or ''}".casefold() for token in tokens)]
            context['comparison_page'] = Paginator(rows, 20).get_page(request.GET.get('diff_page'))
            context['filtered_count'] = len(rows)
            context['comparison_query'] = urlencode({'kind': kind, 'q': query})
            definitions = (
                ('added', 'เพิ่มในรอบล่าสุด', 'border-brand-100 border-t-brand-500 from-brand-50 text-brand-700', 'ring-brand-100', 'M12 8v8m-4-4h8M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0'),
                ('changed', 'ข้อมูลเปลี่ยนแปลง', 'border-amber-100 border-t-amber-500 from-amber-50 text-amber-800', 'ring-amber-100', 'M8 3h7l4 4v14H5V3h3m6 0v5h5M8 12h7m-7 4h5'),
                ('cancelled', 'ยกเลิกในรอบล่าสุด', 'border-red-100 border-t-red-600 from-red-50 text-red-700', 'ring-red-100', 'M18.364 18.364A9 9 0 0 0 5.636 5.636m12.728 12.728A9 9 0 0 1 5.636 5.636m12.728 12.728L5.636 5.636'),
                ('removed', 'ไม่พบในรอบล่าสุด', 'border-rose-100 border-t-rose-500 from-rose-50 text-rose-700', 'ring-rose-100', 'M12 8v5m0 3h.01M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0'),
                ('unchanged', 'ไม่เปลี่ยนแปลง', 'border-gray-200 border-t-slate-400 from-slate-50 text-gray-700', 'ring-gray-200', 'm8 12 3 3 5-6M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0'),
            )
            context['comparison_cards'] = [
                {'kind': key, 'label': label, 'count': result['counts'][key], 'style': style,
                 'active_style': active_style, 'icon': icon, 'active': key == kind,
                 'url': '?' + urlencode({'kind': key, 'q': query}) + '#period-comparison'}
                for key, label, style, active_style, icon in definitions
            ]
    except SpaceProfileError as exc:
        context['comparison_error'] = str(exc)
    except Exception as exc:
        logger.error('Space period comparison failed error_type=%s', type(exc).__name__)
        context['comparison_error'] = 'ไม่สามารถเปรียบเทียบข้อมูลได้ กรุณาลองใหม่อีกครั้ง'
    return render(request, 'meters/space_period_comparison.html', context)
