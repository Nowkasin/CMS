# meters/services/__init__.py
"""
Re-export ทุกฟังก์ชัน/ค่าคงที่จากโมดูลย่อย เพื่อให้โค้ดเดิมที่เรียก services.xxx()
(เช่นใน views.py) ยังทำงานได้เหมือนเดิมทุกจุด โดยไม่ต้องแก้ import ที่อื่นเลย

โครงสร้างไฟล์:
  db.py            -> get_db_connection()
  excel_import.py  -> STATUS_MAP, COL_KEYS, parse_excel_staged, build_column_map,
                       find_contract_sheet, find_subarea, find_contract_by_code,
                       find_registered_meter
  meter_import.py  -> commit_staged_rows, ImportRowError, sp_meter_save,
                       sp_bind_to_contract, sp_meter_reading_save, find_existing_meter
  meters.py        -> fetch_*, save_*, fetch_meter_by_id, save_standalone_meter
  sql_utils.py     -> to_sql_like_pattern (ใช้ร่วมกันหลาย service)
  excel_export.py  -> build_subareas_workbook
  download_workbook.py -> build_download_workbook (ไฟล์เมนูดาวน์โหลด)
  termination.py   -> fetch_contracts_for_termination, fetch_contract_statuses,
                       save_termination, delete_termination, fetch_termination_detail,
                       close_meter_billing, count_meter_bindings,
                       set_installment_selection, set_all_installment_selections,
                       fetch_contract_summary, BLOCKED_CONTRACT_STATUSES
  activity_log.py  -> add_activity_log, fetch_activity_log, count_activity_by_action,
                       ACTIVITY_ACTIONS, ACTION_LABELS
  download.py      -> fetch_contracts_for_download
  phase.py         -> fetch_phase_types, fetch_phase_options, fetch_phase_type_by_id,
                       save_phase_type, MAX_PHASE_TYPE_LEN
"""
from .db import get_db_connection

from .excel_import import (
    STATUS_MAP,
    COL_KEYS,
    build_column_map,
    find_subarea,
    find_contract_by_code,
    find_contract_sheet,
    find_registered_meter,
    parse_excel_staged,
    flag_readings_below_previous,
    flag_billed_readings,
    period_warnings,
)

from .meter_import import (
    sp_meter_save,
    sp_bind_to_contract,
    find_existing_meter,
    commit_staged_rows,
    ImportRowError,
    ReadingOverlapError,
    ReadingBilledError,
)

from .meters import (
    fetch_subareas,
    fetch_latest_amounts,
    fetch_subarea_options,
    fetch_contract_meter_detail,
    fetch_subarea_meters,
    save_subarea_meters,
    fetch_readings_for_meters,
    fetch_period_contracts,
    fetch_reading_periods,
    fetch_meters,
    fetch_dashboard_stats,
    save_meter_reading,
    fetch_meter_by_id,
    save_standalone_meter,
    MAX_METER_NO_LEN,
    MAX_METER_REMARK_LEN,
)

from .billing import (
    CT_SECONDARY,
    DEFAULT_UNIT_PRICE,
    apply_reading_billing,
    compute_reading,
    ct_loss_columns,
    effective_unit_price,
    fetch_reading_history,
    meter_billing_info,
    parse_ct_settings,
    parse_loss_settings,
    doc_type_of,
    owner_unit_of,
    OWNER_LABELS,
    OWNER_SUSTAIN,
    DEFAULT_LOSS_PCT,
    unusual_reason,
)

from .excel_export import build_subareas_workbook
from .download_workbook import (
    build_download_workbook,
    combined_key,
    merge_water_electric,
    same_meter_key,
)

from .termination import (
    BLOCKED_CONTRACT_STATUSES,
    fetch_contracts_for_termination,
    fetch_contract_statuses,
    fetch_contract_summary,
    save_termination,
    delete_termination,
    close_meter_billing,
    count_meter_bindings,
    fetch_termination_history,
    fetch_termination_detail,
    set_installment_selection,
    set_all_installment_selections,
)

from .activity_log import (
    ACTIVITY_ACTIONS,
    ACTION_LABELS,
    ACTION_UPLOAD_COMMIT,
    add_activity_log,
    fetch_activity_log,
    count_activity_by_action,
)

from .download import fetch_contracts_for_download

from .phase import (
    MAX_PHASE_TYPE_LEN,
    fetch_phase_types,
    fetch_phase_options,
    fetch_phase_type_by_id,
    save_phase_type,
    fetch_meters_by_phase_type,
)

__all__ = [
    'get_db_connection',
    'STATUS_MAP', 'COL_KEYS', 'build_column_map', 'find_subarea',
    'find_contract_by_code', 'find_contract_sheet', 'find_registered_meter',
    'parse_excel_staged', 'period_warnings', 'flag_readings_below_previous', 'flag_billed_readings',
    'sp_meter_save', 'sp_bind_to_contract',
    'find_existing_meter', 'commit_staged_rows', 'ImportRowError', 'ReadingOverlapError', 'ReadingBilledError', 'fetch_period_contracts',
    'fetch_subareas', 'fetch_latest_amounts', 'fetch_subarea_options',
    'fetch_contract_meter_detail', 'fetch_subarea_meters',
    'save_subarea_meters', 'fetch_readings_for_meters', 'fetch_reading_periods', 'fetch_meters',
    'fetch_dashboard_stats', 'save_meter_reading',
    'fetch_meter_by_id', 'save_standalone_meter',
    'MAX_METER_NO_LEN', 'MAX_METER_REMARK_LEN',
    'CT_SECONDARY', 'DEFAULT_UNIT_PRICE', 'apply_reading_billing',
    'compute_reading', 'fetch_reading_history', 'meter_billing_info', 'parse_ct_settings',
    'parse_loss_settings', 'ct_loss_columns', 'effective_unit_price', 'doc_type_of', 'owner_unit_of', 'OWNER_LABELS', 'OWNER_SUSTAIN', 'DEFAULT_LOSS_PCT',
    'unusual_reason',
    'build_subareas_workbook',
    'build_download_workbook', 'combined_key', 'merge_water_electric', 'same_meter_key',
    'BLOCKED_CONTRACT_STATUSES',
    'fetch_contracts_for_termination', 'fetch_contract_statuses',
    'fetch_contract_summary',
    'delete_termination', 'close_meter_billing', 'count_meter_bindings',
    'fetch_termination_history',
    'save_termination',
    'fetch_termination_detail', 'set_installment_selection',
    'set_all_installment_selections',
    'ACTIVITY_ACTIONS', 'ACTION_LABELS', 'ACTION_UPLOAD_COMMIT',
    'add_activity_log', 'fetch_activity_log', 'count_activity_by_action',
    'fetch_contracts_for_download',
    'MAX_PHASE_TYPE_LEN', 'fetch_phase_types', 'fetch_phase_options',
    'fetch_phase_type_by_id', 'save_phase_type',
]
