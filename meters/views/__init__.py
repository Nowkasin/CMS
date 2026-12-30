# meters/views/__init__.py
"""
Re-export ทุก view จากโมดูลย่อย เพื่อให้ urls.py ที่เรียก views.xxx เหมือนเดิม
ยังทำงานได้ทุกจุดโดยไม่ต้องแก้ import

โครงสร้างไฟล์:
  steppage.py     -> step1_upload, step2_review, step3_confirm,
                      step4_done, restart, upload_demo
  dashboard.py    -> dashboard, edit_meter
  reading_unlock.py -> reading_unlock (ผู้ดูแลระบบ)
  export.py       -> export_meters_excel
  termination_search.py -> termination_search
  termination.py  -> termination_detail,
                      termination_toggle_installment,
                      termination_select_all_installments,
                      termination_delete
  download.py     -> download_form, download_excel
  meter_master.py -> meter_list, meter_form
  phase_master.py -> phase_list, phase_form
  home.py         -> home
"""
from .steppage import (
    step1_upload,
    step2_review,
    step3_confirm,
    step4_done,
    restart,
    upload_demo,
)

from .dashboard import (
    dashboard,
    edit_meter,
)

from .export import export_meters_excel

from .termination_search import termination_search
from .termination import (
    termination_detail,
    termination_toggle_installment,
    termination_select_all_installments,
    termination_delete,
    termination_close_meters,
)
from .activity_log import activity_log

from .download import download_form, download_excel

from .meter_master import meter_list, meter_form

from .phase_master import phase_list, phase_form
from .ct_master import ct_master
from .auth import login_view, logout_view, no_permission_view, session_keepalive
from .home import home
from .help import help_page
from .invoice import invoice_search, invoice_print

from .view_as import view_as, view_as_start, view_as_stop
from .group_permissions import group_permissions
from .reading_unlock import reading_unlock
from .maintenance_announce import maintenance_announce
from .sql_flows import sql_flows, sql_object_code
from .dishwash import dishwash

__all__ = [
    'step1_upload', 'step2_review', 'step3_confirm',
    'step4_done', 'restart', 'upload_demo',
    'dashboard', 'edit_meter', 'reading_unlock',
    'export_meters_excel',
    'termination_search', 'termination_detail', 'termination_toggle_installment',
    'termination_select_all_installments', 'termination_delete', 'termination_close_meters',
    'activity_log',
    'download_form', 'download_excel',
    'meter_list', 'meter_form',
    'phase_list', 'phase_form', 'ct_master',
    'home', 'help_page',
    'invoice_search', 'invoice_print',
    'login_view', 'logout_view', 'no_permission_view', 'session_keepalive',
    'view_as', 'view_as_start', 'view_as_stop', 'group_permissions', 'maintenance_announce', 'sql_flows', 'sql_object_code',
    'dishwash',
]
