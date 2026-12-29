from django.urls import path
from django.views.generic import RedirectView

from . import views
from .views.space_profile import space_profile_preview
from .views.space_comparison import space_period_comparison
from .views.system_settings import system_settings
from .views.space_dashboard import space_dashboard

urlpatterns = [
    path('dashboard/spaces/', space_dashboard, name='space_dashboard'),
    path('settings/', system_settings, name='system_settings'),
    path('spaces/form-preview/', space_profile_preview, name='space_profile_preview'),
    path('spaces/comparison/', space_period_comparison, name='space_period_comparison'),
    path('spaces/details/<str:subarea_id>/', space_profile_preview, name='space_profile_detail'),
    path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),
    path('session/keepalive/', views.session_keepalive, name='session_keepalive'),
    path('no-permission/', views.no_permission_view, name='no_permission'),
    path('', views.home, name='home'),
    path('help/', views.help_page, name='help'),
    path('upload/', views.step1_upload, name='step1'),
    path('review/', views.step2_review, name='step2'),
    path('confirm/', views.step3_confirm, name='step3'),
    path('done/', views.step4_done, name='step4'),
    path('restart/', views.restart, name='restart'),
    path('upload/demo/', views.upload_demo, name='upload_demo'),
    path('dashboard/', RedirectView.as_view(pattern_name='dashboard', query_string=True), name='dashboard_legacy'),
    path('dashboard/meters/', views.dashboard, name='dashboard'),
    path('dashboard/edit/<str:subarea_id>/', views.edit_meter, name='edit_meter'),
    path('dashboard/unlock/<int:reading_id>/', views.reading_unlock, name='reading_unlock'),
    path('dashboard/export/', views.export_meters_excel, name='export_meters'),

    # --- ยกเลิกสัญญา (ของใหม่) ---
    path('termination/', views.termination_search, name='termination_search'),
    path('termination/<int:contract_id>/', views.termination_detail, name='termination_detail'),
    path(
        'termination/<int:contract_id>/toggle/<str:period>/',
        views.termination_toggle_installment,
        name='termination_toggle',
    ),
    path(
        'termination/<int:contract_id>/toggle-all/',
        views.termination_select_all_installments,
        name='termination_toggle_all',
    ),
    path(
        'termination/<int:contract_id>/delete/',
        views.termination_delete,
        name='termination_delete',
    ),
    path(
        'termination/<int:contract_id>/close-meters/',
        views.termination_close_meters,
        name='termination_close_meters',
    ),
    # --- log เหตุการณ์รวมของระบบ ---
    # หน้าเดียวรวมทุกเหตุการณ์ กรองตามสัญญาด้วย ?contract=
    # (เดิมเป็น /termination/log/ ที่อ่านจากตารางยกเลิกสัญญาโดยตรง -- ย้ายมาอ่าน
    #  Contract_activity_log ที่รองรับเหตุการณ์จากทุกเมนูได้)
    path('log/', views.activity_log, name='activity_log'),
        # --- ดาวน์โหลด Excel รายชื่อสัญญา + เลขอ่านมิเตอร์ ---
    path('download/', views.download_form, name='download_form'),
    path('download/excel/', views.download_excel, name='download_excel'),
    path('meters/', views.meter_list, name='meter_list'),
    path('meters/new/', views.meter_form, name='meter_new'),
    path('meters/<int:meter_id>/edit/', views.meter_form, name='meter_edit'),

    # --- Master ระบบไฟฟ้า (1 เฟส / 3 เฟส) ---
    path('phases/', views.phase_list, name='phase_list'),
    path('ct-ratios/', views.ct_master, name='ct_master'),
    path('phases/new/', views.phase_form, name='phase_new'),
    path('phases/<int:phase_id>/edit/', views.phase_form, name='phase_edit'),

    # --- ใบแจ้งหนี้ (แทนฟอร์ม K2 FRM_4019_Invoice_CMS) ---
    path('invoice/', views.invoice_search, name='invoice_search'),
    path('invoice/print/', views.invoice_print, name='invoice_print'),

    # --- ค่าล้างจานรายเดือน (Contract_dishwash_tr) ---
    path('dishwash/', views.dishwash, name='dishwash'),

    # --- ผู้ดูแลระบบ: ดูในมุมมองกลุ่ม (จำลองสิทธิ์เมนู อ่านอย่างเดียว) ---
    path('admin/view-as/', views.view_as, name='view_as'),
    path('admin/view-as/start/', views.view_as_start, name='view_as_start'),
    path('admin/view-as/stop/', views.view_as_stop, name='view_as_stop'),
    path('admin/permissions/', views.group_permissions, name='group_permissions'),
    path('admin/announce/', views.maintenance_announce, name='maintenance_announce'),
    path('admin/sql/', views.sql_flows, name='sql_flows'),
    path('admin/sql/code/<str:name>/', views.sql_object_code, name='sql_object_code'),
]
