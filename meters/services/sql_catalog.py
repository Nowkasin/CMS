"""
รวบรวมคำสั่ง SQL ที่เว็บนี้ใช้ แยกตามงาน สำหรับหน้า "คำสั่ง SQL ของระบบ" (views/sql_flows.py)

อ่านจากซอร์สโค้ดใน meters/services/ ด้วย ast (ไม่ต่อฐานข้อมูล ไม่รัน SQL) คำสั่งที่แสดงจึงตรงกับโค้ดที่ใช้งานอยู่เสมอ
งานนอกเว็บ (EXTERNAL_FLOWS) เขียนเองจากการไล่โค้ด SP ส่วนโค้ดใน SP/View ดึงสดจากฐานข้อมูลทีละตัว (fetch_object_code)
FLOWS กำหนดแค่ว่าฟังก์ชันไหนอยู่งานไหน -- ฟังก์ชันใหม่ที่มี SQL ต้องเพิ่มที่นี่ (test_sql_flows.py ตรวจ)
"""
import ast
import re
import textwrap
from functools import lru_cache
from pathlib import Path

from .db import get_db_connection
from .invoice import DISHWASH_PRICE_TYPE, MAX_SEARCH_ROWS

SERVICES_DIR = Path(__file__).resolve().parent

_STATEMENT = re.compile(r'\s*(?:--[^\n]*\n\s*)*;?(SELECT|WITH|INSERT|UPDATE|DELETE|MERGE|EXEC|DECLARE|SET NOCOUNT|IF)\s', re.I)
_FRAGMENT = re.compile(r'\s*(AND|OR|WHERE|ORDER BY|GROUP BY|HAVING|(?:LEFT |INNER |OUTER )?JOIN|(?:OUTER|CROSS) APPLY|OFFSET|EXISTS|NOT EXISTS)\s', re.I)
_WRITE = re.compile(r'\b(INSERT|UPDATE|DELETE|MERGE)\s+(INTO\s+|FROM\s+)?dbo\.', re.I)
_WRITE_SP = re.compile(r'\bEXEC\s+dbo\.sp_\w*(Save|Add|Delete|Close|Set|Bind)')
_OBJECT = re.compile(r'\bdbo\]?\.\[?(\w+)')
_HAS_CODE = re.compile(r'(sp|v)_(?!sarabun)', re.I)  # v_sarabun_ess_Person อยู่ฐานข้อมูลอื่น อ่านโค้ดจากฐานนี้ไม่ได้


def _text(node, constants):
    """แปลงนิพจน์ข้อความเป็นข้อความ -- ส่วนที่โปรแกรมประกอบตอนทำงานแสดงเป็น {ชื่อ} / คืน None ถ้าไม่ใช่ข้อความ"""
    if isinstance(node, ast.Constant):
        return node.value if isinstance(node.value, str) else None
    if isinstance(node, ast.JoinedStr):
        return ''.join(v.value if isinstance(v, ast.Constant) else _slot(v.value, constants) for v in node.values)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        parts = [_text(side, constants) for side in (node.left, node.right)]
        if parts == [None, None]:
            return None
        return ''.join(_slot(side, constants) if part is None else part
                       for side, part in zip((node.left, node.right), parts))
    return None


def _slot(node, constants):
    if isinstance(node, ast.Name) and node.id in constants:
        return constants[node.id]
    return '{' + ast.unparse(node) + '}'


def _pieces(node, constants, docstrings):
    """ข้อความ SQL ชั้นนอกสุดในฟังก์ชัน ตามลำดับในโค้ด"""
    text = _text(node, constants)
    if text is None and isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
        text = constants.get(node.id)
    if text is not None and node not in docstrings:
        if _STATEMENT.match(text):
            # "EXEC sp_... @x={ค่า}" ที่ไม่มี ? คือข้อความสรุปให้คนอ่าน (meter_import.py) ไม่ใช่คำสั่งที่ส่งไปฐานข้อมูล
            if not (text.lstrip().upper().startswith('EXEC') and '?' not in text):
                yield 'statement', text
            return
        if _FRAGMENT.match(text):
            yield 'fragment', text
            return
    for child in ast.iter_child_nodes(node):
        yield from _pieces(child, constants, docstrings)


def _clean(text):
    lines = textwrap.dedent('\n' + text.strip('\n')).strip('\n').rstrip().splitlines()
    return '\n'.join(line.rstrip() for line in lines if line.strip())


@lru_cache(maxsize=1)
def read_functions():
    """{'module.function': {'statements': [...], 'fragments': [...]}} ของทุกฟังก์ชันใน services ที่มี SQL"""
    found = {}
    for path in sorted(SERVICES_DIR.glob('*.py')):
        if path.name == Path(__file__).name:
            continue
        tree = ast.parse(path.read_text(encoding='utf-8-sig'))
        constants = {}
        for node in tree.body:
            if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
                text = _text(node.value, constants)
                if text is not None:
                    constants[node.targets[0].id] = text
        for func in (n for n in tree.body if isinstance(n, ast.FunctionDef)):
            docstrings = {n.body[0].value for n in ast.walk(func)
                          if isinstance(n, ast.FunctionDef) and isinstance(n.body[0], ast.Expr)}
            entry = {'statements': [], 'fragments': []}
            for kind, text in _pieces(func, constants, docstrings):
                text = _clean(text)
                if text not in entry[kind + 's']:
                    entry[kind + 's'].append(text)
            if entry['statements']:
                found[f'{path.stem}.{func.name}'] = entry
    return found


# (ชื่องาน, เส้นทางข้อมูล, [(ฟังก์ชัน, ทำอะไร), ...]) เรียงตามลำดับที่ทำงานจริง
FLOWS = [
    ('เข้าสู่ระบบและสิทธิ์เมนู',
     'LDAP ตรวจรหัสผ่าน → ข้อมูลบุคลากรและกลุ่มใน K2 → เมนูที่ผู้ใช้เห็น',
     [('access.fetch_user_access', 'หาบุคลากร กลุ่ม และเมนูที่ผู้ใช้ได้รับสิทธิ์')]),
    ('อัปโหลด Excel เลขอ่านมิเตอร์',
     'ไฟล์ Excel → ตรวจกับทะเบียนมิเตอร์และสัญญา → ยืนยัน → ทะเบียนมิเตอร์ + ผูกสัญญา + เลขอ่าน (บันทึกพร้อมกันทั้งไฟล์)',
     [('excel_import.find_subarea', 'ตรวจว่าพื้นที่ในไฟล์มีจริง'),
      ('excel_import.find_contract_by_code', 'ตรวจรหัสสัญญา'),
      ('excel_import.find_registered_meter', 'ดูว่ามิเตอร์ลงทะเบียนแล้วหรือยัง พร้อมค่าที่ใช้คิดเงิน'),
      ('excel_import.flag_billed_readings', 'ดูว่าเลขอ่านรอบนี้ตั้งหนี้ SAP แล้วหรือยัง'),
      ('meter_import.find_existing_meter', 'หามิเตอร์เดิมในพื้นที่ เพื่อไม่สร้างซ้ำ'),
      ('meter_import.next_electric_meter_no', 'หาเลขถัดไป (E001...) ให้มิเตอร์ไฟใหม่ที่ไม่มีเลข'),
      ('meter_import.sp_meter_save', 'เพิ่มหรือแก้ทะเบียนมิเตอร์'),
      ('meter_import.commit_staged_rows', 'ตั้งหน่วยงานเจ้าของให้มิเตอร์ใหม่'),
      ('meter_import.sp_bind_to_contract', 'ผูกมิเตอร์กับสัญญา'),
      ('meter_import.sp_meter_reading_save', 'ตรวจว่ารอบนี้ยังไม่ตั้งหนี้ SAP แล้วบันทึกเลขก่อน–หลัง'),
      ('billing.apply_reading_billing', 'คิดหน่วยและยอดเงิน แล้วเก็บลงแถวเลขอ่าน'),
      ('meter_import.check_reading_overlap', 'ตรวจว่าเลขของสองสัญญาไม่ทับกัน ก่อนยืนยันบันทึก')]),
    ('แดชบอร์ดข้อมูลมิเตอร์',
     'ทะเบียนมิเตอร์ + สัญญา + เลขอ่านล่าสุด → ตารางและไฟล์ส่งออก',
     [('meters.fetch_dashboard_stats', 'ตัวเลขบนการ์ดสรุป'),
      ('meters.fetch_subareas', 'รายการพื้นที่พร้อมสัญญาและเลขมิเตอร์'),
      ('meters.fetch_latest_amounts', 'เลขอ่านและยอดของรอบล่าสุด')]),
    ('แก้ไขมิเตอร์และเลขอ่านทีละพื้นที่',
     'เลือกพื้นที่และรอบบิล → กรอกเลข → ทะเบียนมิเตอร์ + เลขอ่าน (ใช้คำสั่งบันทึกชุดเดียวกับการอัปโหลด)',
     [('meters.fetch_subarea_meters', 'ข้อมูลพื้นที่ มิเตอร์ และสัญญา'),
      ('meters.fetch_reading_periods', 'รอบบิลที่มีเลขอ่านแล้ว'),
      ('meters.fetch_period_contracts', 'สัญญาที่กรอกเลขได้ในรอบนั้น'),
      ('meters.fetch_readings_for_meters', 'เลขอ่านของรอบที่เปิด'),
      ('billing.fetch_reading_history', 'เลขรอบก่อนและค่าเฉลี่ยหน่วย'),
      ('meters.save_subarea_meters', 'ตั้งหน่วยงานเจ้าของให้มิเตอร์ใหม่ตอนบันทึก')]),
    ('ปลดล็อกเลขอ่านที่ตั้งหนี้แล้ว (ผู้ดูแลระบบ)',
     'เลขอ่าน → เอกสาร SAP และทุกมิเตอร์ในเอกสาร → ยืนยันพร้อมเหตุผล → ล้างการตั้งหนี้ + ประวัติ',
     [('reading_unlock._read_document', 'เลขอ่านทุกแถวในเอกสารเดียวกัน และรับเงินแล้วหรือยัง'),
      ('reading_unlock.fetch_billed_document', 'ดูว่าชุด F22 เดิมยังค้างอยู่ไหม'),
      ('reading_unlock.unlock_billed_document', 'ล้างเลขเอกสารและวันที่ตั้งหนี้')]),
    ('จัดการทะเบียนมิเตอร์',
     'ฟอร์มมิเตอร์ → ทะเบียนมิเตอร์ และค่าที่ใช้คิดเงิน (CT ค่าสูญเสีย ราคา)',
     [('meters.fetch_meters', 'รายการมิเตอร์ตามตัวกรอง'),
      ('meters.fetch_meter_by_id', 'ข้อมูลมิเตอร์หนึ่งตัว'),
      ('meters.fetch_subarea_options', 'พื้นที่ย่อยให้เลือก'),
      ('meters.save_standalone_meter', 'หาสถานที่ของพื้นที่ที่เลือก ก่อนบันทึกทะเบียน'),
      ('billing.save_meter_billing_settings', 'บันทึก CT ค่าสูญเสีย ราคา และหน่วยงาน')]),
    ('ดาวน์โหลด Excel สำหรับตั้งหนี้',
     'สัญญาที่ผูกมิเตอร์ + เลขอ่านของรอบ → ไฟล์ Excel (อ่านอย่างเดียว)',
     [('download.fetch_contracts_for_download', 'สัญญา มิเตอร์ เลขอ่าน และยอดของรอบบิล')]),
    ('ค่าล้างจาน',
     'ฟอร์มรายเดือน → ตารางค่าล้างจาน (แก้ไม่ได้เมื่อตั้งหนี้ SAP แล้ว)',
     [('dishwash.fetch_dishwash_month', 'สัญญาและยอดของรอบบิล'),
      ('dishwash.save_dishwash_month', 'เพิ่ม แก้ หรือลบยอดของรอบบิล')]),
    ('ใบแจ้งหนี้',
     'รายการที่ตั้งหนี้ใน SAP แล้ว + เลขอ่าน → ใบแจ้งหนี้ (อ่านอย่างเดียว)',
     [('invoice.fetch_invoice_periods', 'เดือนที่มีการตั้งหนี้'),
      ('invoice.fetch_invoice_years', 'ปีสัญญาในตัวกรอง'),
      ('invoice.fetch_invoice_locations', 'สถานที่ในตัวกรอง'),
      ('invoice.search_invoices', 'ค้นหาใบแจ้งหนี้'),
      ('invoice._fetch_header', 'ข้อมูลผู้เช่าบนหัวใบ'),
      ('invoice._fetch_doc_header_texts', 'ข้อความหัวเอกสาร'),
      ('invoice.fetch_invoice_documents', 'รายการในใบแจ้งหนี้')]),
    ('ยกเลิกสัญญา',
     'เลือกสัญญา → บันทึกยกเลิก + งวดที่ยังเรียกเก็บ → ปิดการตั้งหนี้มิเตอร์เมื่อพ้นงวดผ่อนผัน',
     [('termination.fetch_contract_statuses', 'สถานะสัญญาในตัวกรอง'),
      ('termination.fetch_contracts_for_termination', 'รายการสัญญา'),
      ('termination.fetch_contract_summary', 'ข้อมูลสัญญาที่เลือก'),
      ('meters.fetch_contract_meter_detail', 'มิเตอร์ที่ผูกกับสัญญา'),
      ('termination.fetch_termination_detail', 'ข้อมูลยกเลิกและงวด'),
      ('termination.fetch_termination_history', 'ประวัติรายการยกเลิกที่ถูกลบ'),
      ('termination.count_meter_bindings', 'จำนวนมิเตอร์ที่ยังตั้งหนี้อยู่'),
      ('termination.save_termination', 'บันทึกยกเลิกสัญญา'),
      ('termination.set_installment_selection', 'เลือกหรือไม่เลือกงวด'),
      ('termination.set_all_installment_selections', 'เลือกหรือไม่เลือกทุกงวด'),
      ('termination.close_meter_billing', 'ปิดการตั้งหนี้มิเตอร์'),
      ('termination.delete_termination', 'ลบรายการยกเลิกที่บันทึกผิด')]),
    ('ข้อมูลพื้นที่และร้านค้า',
     'สัญญา + รายละเอียดที่กรอก → ปิดรอบสิ้นเดือน → เก็บเป็นข้อมูลประจำเดือน → แดชบอร์ดพื้นที่เช่า',
     [('space_profile._live_rows', 'พื้นที่ทั้งหมดของรอบที่กำลังจัดทำ'),
      ('space_profile._working_date', 'หารอบที่กำลังจัดทำ'),
      ('space_profile._latest_closed', 'รอบที่ปิดล่าสุด'),
      ('space_profile._period_status', 'สถานะของรอบ'),
      ('space_profile.get_period_navigation', 'เดือนในประวัติ'),
      ('space_profile.load_space_period', 'ข้อมูลของรอบที่ปิดแล้ว'),
      ('space_detail_options.fetch_space_detail_suggestions', 'คำที่เคยกรอก ใช้เป็นตัวเลือก'),
      ('space_profile._lock', 'กันสองคนบันทึกรอบเดียวกันพร้อมกัน'),
      ('space_profile.save_space_details', 'บันทึกรายละเอียดร้านค้า'),
      ('space_profile._snapshot_rows', 'อ่านข้อมูลประจำเดือนที่เก็บไว้'),
      ('space_profile._close_space_period', 'ปิดรอบและเก็บข้อมูลประจำเดือน')]),
    ('แดชบอร์ดพื้นที่เช่า',
     'ข้อมูลประจำเดือนที่ปิดรอบแล้ว → กราฟและตาราง (อ่านอย่างเดียว)',
     [('space_dashboard.dashboard_reference_data', 'สถานที่ พื้นที่ และข้อมูลทุกรอบ')]),
    ('รอบข้อมูลพื้นที่ (ตั้งค่าระบบ)',
     'ผู้ดูแลเปิดหรือปิดรอบ → ตารางรอบข้อมูล',
     [('space_profile.list_space_periods', 'รายการรอบทั้งหมด'),
      ('space_profile.reopen_space_period', 'เปิดรอบย้อนหลัง')]),
    ('ระบบไฟฟ้าและอัตรา CT',
     'ฟอร์มข้อมูลหลัก → ตารางตัวเลือกที่หน้ามิเตอร์ใช้',
     [('phase.fetch_phase_types', 'รายการระบบไฟฟ้า'),
      ('phase.fetch_phase_type_by_id', 'ระบบไฟฟ้าหนึ่งรายการ'),
      ('phase.fetch_meters_by_phase_type', 'มิเตอร์ที่ใช้ระบบไฟฟ้านั้น'),
      ('phase.save_phase_type', 'ตรวจรหัสซ้ำ แล้วเพิ่มหรือแก้'),
      ('ct_master.fetch_ct_ratios', 'รายการอัตรา CT'),
      ('ct_master.add_ct_ratio', 'เพิ่มอัตรา CT หรือเปิดใช้อัตราเดิม'),
      ('ct_master.set_ct_active', 'เปิดหรือปิดใช้อัตรา CT')]),
    ('สิทธิ์เมนูและมุมมองกลุ่ม (ผู้ดูแลระบบ)',
     'ตารางสิทธิ์บนเว็บ → SysMenuGroupAssociate ใน K2',
     [('group_permissions.fetch_permission_matrix', 'เมนู กลุ่ม และสิทธิ์ปัจจุบัน'),
      ('group_permissions.fetch_active_groups', 'กลุ่มที่เพิ่มเป็นคอลัมน์ได้'),
      ('group_permissions.save_permission_changes', 'ให้หรือถอนสิทธิ์'),
      ('access.fetch_cms_groups', 'กลุ่มที่เลือกจำลองมุมมองได้'),
      ('access.fetch_group_access', 'เมนูของกลุ่มที่จำลอง')]),
    ('ประวัติการใช้งาน',
     'ทุกการกระทำบนเว็บ → Contract_activity_log → หน้าประวัติ',
     [('activity_log.add_activity_log', 'บันทึกเหตุการณ์'),
      ('activity_log.fetch_activity_log', 'รายการเหตุการณ์'),
      ('activity_log.count_activity_log', 'จำนวนรายการตามตัวกรอง'),
      ('activity_log.fetch_activity_users', 'ผู้ทำรายการในตัวกรอง'),
      ('activity_log.add_likely_users', 'เทียบ IP ของการล็อกอินผิดกับคนที่เคยเข้าสู่ระบบ'),
      ('activity_log._with_names', 'ชื่อบุคลากรของบัญชีที่พบจาก IP'),
      ('activity_log.fetch_users_by_ip', 'หาคนที่เคยเข้าสู่ระบบจาก IP ที่สแกน'),
      ('activity_log.fetch_login_history', 'ประวัติล็อกอินของบัญชี ใช้ดูว่ามาจากเครือข่ายใหม่ไหม'),
      ('activity_log.fetch_security_alerts', 'เหตุการณ์ความปลอดภัยที่เตือนผู้ดูแล'),
      ('activity_log.fetch_log_head', 'ตรวจว่ามีรายการใหม่หรือไม่'),
      ('activity_log.count_activity_by_action', 'จำนวนแยกตามประเภท')]),
    ('คำสั่งของผู้ดูแลเซิร์ฟเวอร์ (ไม่มีหน้าเว็บ)',
     'รันจากเครื่องเซิร์ฟเวอร์ → แก้ข้อมูลประจำเดือนที่ปิดรอบแล้วเฉพาะพื้นที่ที่ระบุ',
     [('space_snapshot_maintenance.cancellation_plan', 'ตรวจรายการที่จะแก้'),
      ('space_snapshot_maintenance.cancel_snapshot_details', 'เปลี่ยนรายละเอียดเป็นยกเลิก')]),
]


# งานที่ไม่ได้รันจากเว็บ ไล่จากโค้ด SP/View บน DEV เมื่อ 2026-12-25 -- SP เปลี่ยนชื่อหรือลำดับต้องแก้ที่นี่เอง
# (ชื่องาน, เส้นทางข้อมูล, [(ทำอะไร, เขียนข้อมูล? None = ไม่มี SQL, [ตาราง/SP/View], คำอธิบาย), ...])
EXTERNAL_FLOWS = [
    ('ตั้งหนี้ F22 → SAP (นอกเว็บ)',
     'เลขอ่านจากเว็บ + งวดของสัญญา → Contract_F22_tr → ไฟล์ Excel → SAP → เลขที่เอกสารกลับมาที่งวดและเลขอ่าน → ใบแจ้งหนี้ในเว็บ',
     [('สร้างรายการตั้งหนี้ของเดือน', True,
       ['sp_6000_Contract_F22', 'v_contract_price_tr', 'v_contract_price_tr_F22', 'Contract_mapping_gl', 'Contract_F22_tr'],
       'ตัวหลัก สร้างรายการของตัวเองก่อน แล้วเรียก F22_1, F22_2 และ F22_3 ต่อกัน '
       'ประเภทราคาไหนอยู่ตัวไหนดูที่ GL_Program ใน Contract_mapping_gl'),
      ('รายการกลุ่ม F22_1', True,
       ['sp_6000_Contract_F22_1', 'v_contract_price_tr_F22_1', 'Contract_F22_tr'], ''),
      ('รายการกลุ่ม F22_2', True,
       ['sp_6000_Contract_F22_2', 'v_contract_price_tr_F22_2', 'Contract_F22_tr'], ''),
      ('รายการค่าน้ำ–ค่าไฟ (F22_3)', True,
       ['sp_6000_Contract_F22_3', 'v_contract_price_tr_F22_3', 'Contract_meter_reading_tr', 'Contract_F22_tr'],
       'จุดที่เลขอ่านและยอดเงินจากเว็บเข้าสู่การตั้งหนี้ กฎว่ารายการไหนตั้งหนี้ได้อยู่ใน view'),
      ('ดึงรายการออกเป็นไฟล์ Excel', False,
       ['SP_6000_contract_Load_F22_Export', 'sp_6000_Contract_Load_F22', 'Contract_F22_tr'],
       'ทั้งสองตัวอ่านรายการของผู้ใช้จาก Contract_F22_tr ยังยืนยันไม่ได้ว่าหน้าจอ K2 เรียกตัวไหน'),
      ('นำไฟล์เข้า SAP แล้วส่งออกผล', None, [],
       'ทำใน SAP ไม่มีคำสั่ง SQL ผลที่ได้คือไฟล์ export_SAP.xlsx ที่วางบนเครื่องฐานข้อมูล'),
      ('อ่านผลจาก SAP แล้วเก็บเลขที่เอกสาร', True,
       ['sp_6000_Contract_load_F22_SAP', 'Contract_F22_tr_SAP_X', 'Contract_F22_tr_SAP', 'Contract_F22_tr',
        'Contract_Installment_tr', 'Contract_meter_reading_tr'],
       'ใส่เลขที่และวันที่เอกสารลงงวดของสัญญาและแถวเลขอ่าน หลังจากนี้ใบแจ้งหนี้จึงแสดงในเว็บ '
       'ค่าล้างจานยังไม่อยู่ในเส้นทางนี้'),
      ('เก็บเป็นประวัติแล้วล้างรายการ', True,
       ['sp_6000_Contract_Confirm_F22', 'Contract_F22_ms', 'Contract_F22_tr'],
       'ย้ายรายการของผู้ใช้ไป Contract_F22_ms')]),
    ('จุดเชื่อมกับ K2 (นอกเว็บ)',
     'สัญญา งวด บุคลากร และกลุ่มผู้ใช้จาก K2 → เว็บ (ลำดับอนุมัติอยู่ในฟอร์มและ workflow ของ K2 จึงไม่แสดงที่นี่)',
     [('สัญญา ผู้เช่า และงวด', None,
       ['Contract_hrd_tr', 'Contract_tr', 'Contract_Installment_tr'],
       'เว็บนี้ไม่มีหน้าสร้างสัญญา ใช้ข้อมูลที่มีอยู่แล้วในตารางเหล่านี้'),
      ('ฟอร์มค่าน้ำ–ค่าไฟเดิม (FORM_4023)', None,
       ['Contract_Installment_tr', 'Contract_Installment_tr_dt'],
       'กรอกทีละรายการแล้วกด "ยืนยันตั้งหนี้" (Contract_debt_cd = 11) เป็นคนละเส้นทางกับเว็บนี้ '
       'ซึ่งเก็บเลขใน Contract_meter_reading_tr และไม่มีขั้นยืนยัน ตรวจจากฟอร์มบน DEV'),
      ('บุคลากรและกลุ่มผู้ใช้', None,
       ['v_sarabun_ess_Person', 'SysGroup', 'SysUserGroupAssiciate', 'SysMenuGroupAssociate'],
       'เว็บอ่านเพื่อเข้าสู่ระบบและแสดงเมนู การเพิ่มคนเข้ากลุ่มทำที่ K2 ส่วนสิทธิ์เมนูของกลุ่มแก้ได้จากเว็บ')]),
]


def _writes(text):
    return bool(_WRITE.search(text) or _WRITE_SP.search(text))


# ? นอกข้อความใน '...' และ comment เท่านั้นที่เป็นช่องใส่ค่า
_PLACEHOLDER = re.compile(r"'(?:[^']|'')*'|--[^\n]*|/\*.*?\*/|\?", re.S)
_COMPARED = re.compile(r'([A-Za-z_]\w*)\]?[\s)]*(?:=|<>|<=|>=|<|>|LIKE|(?:NOT\s+)?IN(?=\s*\())\s*(?:\w+\(\s*)*$', re.I)

_IN_LIST = re.compile(r'\bIN\s*\(\s*\{[^{}]*\}\s*\)')
_OPTIONAL = '/* เว็บเพิ่มตัวกรองตรงนี้ */'
# ส่วน {...} ที่โปรแกรมประกอบในคำสั่งอ่าน -> ค่าที่ทำให้รันได้ (เจอส่วนใหม่ test_sql_flows.py จะล้ม)
_SLOT_VALUES = {
    '{group_filter}': _OPTIONAL, '{limit_sql}': _OPTIONAL, '{same_period_sql}': _OPTIONAL,
    '{contract_sql}': _OPTIONAL, '{owner_sql}': _OPTIONAL,
    '{where}': 'WHERE 1 = 1 ' + _OPTIONAL, '{conds}': '1 = 1 ' + _OPTIONAL,
    '{fields}': '*', '{int(limit)}': '100',
    '{DISHWASH_PRICE_TYPE}': str(DISHWASH_PRICE_TYPE), '{MAX_SEARCH_ROWS + 1}': str(MAX_SEARCH_ROWS + 1),
}


def _runnable(sql):
    """
    คำสั่งอ่าน: แทน ? ด้วยตัวแปรที่ประกาศไว้ข้างบน ให้คัดลอกไปรันใน SQL Server ได้ (ค่าเริ่มต้น NULL = ยังไม่เจอแถว)
    คำสั่งเขียน/เปิด transaction: คง ? ไว้และเตือน ไม่ทำให้รันเองได้ง่าย
    """
    if _writes(sql) or 'BEGIN TRAN' in sql.upper():
        return '-- ห้ามรันเอง: คำสั่งนี้เปลี่ยนหรือล็อกข้อมูล เว็บใส่ค่าแทน ? ให้ตอนบันทึก\n' + sql
    sql = _IN_LIST.sub('IN (?)', sql)
    for slot, value in _SLOT_VALUES.items():
        sql = sql.replace(slot, value)
    declared = {}

    def name_it(match):
        if match.group() != '?':
            return match.group()
        before = sql[:match.start()]
        if re.search(r'(OFFSET|NEXT|TOP\s*\(?)\s*$', before, re.I):
            base, kind = 'rows', 'int = 20'
        else:
            column = _COMPARED.search(before)
            base, kind = (column.group(1) if column else 'value'), 'nvarchar(100) = NULL'
        name, number = base, 2
        while name.lower() in (used.lower() for used in declared):
            name, number = f'{base}_{number}', number + 1
        declared[name] = kind
        return '@' + name

    text = _PLACEHOLDER.sub(name_it, sql)
    head = ''
    if declared:
        head = '-- ใส่ค่าแทน NULL ก่อนรัน เช่น N\'ค่า\'\n'
        head += 'DECLARE ' + ',\n        '.join(f'@{name} {kind}' for name, kind in declared.items()) + ';\n\n'
    return head + text


@lru_cache(maxsize=1)
def sql_flows():
    """ข้อมูลสำหรับหน้าเว็บ: งาน -> ขั้น -> คำสั่ง SQL พร้อมชื่อตาราง/SP ที่ใช้"""
    functions = read_functions()
    flows = []
    for number, (title, path, steps) in enumerate(FLOWS, start=1):
        rows, objects = [], []
        for key, label in steps:
            entry = functions[key]
            for name in _OBJECT.findall('\n'.join(entry['statements'])):
                if name not in objects:
                    objects.append(name)
            rows.append({
                'label': label,
                'source': key,
                'writes': any(_writes(text) for text in entry['statements']),
                'code': _with_code('\n'.join(entry['statements'])),
                'statements': [_runnable(text) for text in entry['statements']],
                'fragments': entry['fragments'],
            })
        flows.append({'key': f'flow-{number}', 'title': title, 'path': path, 'steps': rows, 'objects': objects})
    for number, (title, path, steps) in enumerate(EXTERNAL_FLOWS, start=len(flows) + 1):
        rows = [{'label': label, 'writes': writes, 'note': note, 'code': [n for n in names if _HAS_CODE.match(n)]}
                for label, writes, names, note in steps]
        objects = list(dict.fromkeys(name for step in steps for name in step[2]))
        flows.append({'key': f'flow-{number}', 'title': title, 'path': path, 'steps': rows, 'objects': objects})
    return flows


def _with_code(sql):
    """ชื่อ SP/View ที่คำสั่งเรียก (ตารางไม่มีโค้ดให้ดู)"""
    return list(dict.fromkeys(name for name in _OBJECT.findall(sql) if _HAS_CODE.match(name)))


def fetch_object_code(name):
    """
    โค้ดของ SP/View ที่อยู่ในหน้านี้เท่านั้น -- ชื่ออื่นคืน None (ฐานเดียวกันมี SP ของระบบอื่นที่จัดการรหัสผ่าน)
    'code' เป็น None เมื่อไม่พบ หรือบัญชีของเว็บไม่มีสิทธิ์ VIEW DEFINITION
    """
    if not any(name in step['code'] for flow in sql_flows() for step in flow['steps']):
        return None
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            'SELECT OBJECT_DEFINITION(object_id), modify_date FROM sys.objects WHERE object_id = OBJECT_ID(?)',
            f'dbo.{name}')
        row = cursor.fetchone()
    finally:
        conn.close()
    return {'code': row[0] if row else None, 'modified': row[1] if row else None}
