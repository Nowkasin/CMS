import glob
import importlib
import os
from unittest import mock

from django.conf import settings
from django.contrib.auth.models import User
from django.contrib.sessions.backends.signed_cookies import SessionStore
from django.template.loader import get_template
from django.test import RequestFactory

from meters import services
from meters.services.excel_export import build_subareas_workbook

from .helpers import NoDbTestCase

dashboard_view = importlib.import_module('meters.views.dashboard')
steppage_view = importlib.import_module('meters.views.steppage')
HOST = {'HTTP_HOST': 'localhost'}


def make_request(method, path, data=None):
    req = getattr(RequestFactory(), method)(path, data or {}, **HOST)
    req.user = User(username='bob')
    req.session = SessionStore()
    return req


class TemplateCompileTests(NoDbTestCase):
    def test_all_templates_compile(self):
        root = os.path.join(settings.BASE_DIR, 'templates')
        for path in glob.glob(os.path.join(root, 'meters', '**', '*.html'), recursive=True):
            name = os.path.relpath(path, root).replace(os.sep, '/')
            with self.subTest(template=name):
                get_template(name)


class RestartTests(NoDbTestCase):
    def test_get_does_not_clear_staged_data(self):
        req = make_request('get', '/restart/')
        req.session['staged'] = {'rows': []}
        steppage_view.restart(req)
        self.assertIn('staged', req.session)

    def test_post_clears_staged_data(self):
        req = make_request('post', '/restart/')
        req.session['staged'] = {'rows': []}
        req.session['committed'] = {'rows': []}
        steppage_view.restart(req)
        self.assertNotIn('staged', req.session)
        self.assertNotIn('committed', req.session)


class ReviewStatusTabTests(NoDbTestCase):
    def staged(self):
        rows = [
            {'idx': i, 'status': status, 'type_cd': 9, 'type_label': 'น้ำ', 'subarea_id': f'S{i}',
             'contract_code': f'C{i}', 'meter_no': f'M{i}', 'message': ''}
            for i, status in enumerate(['ok', 'error', 'error', 'duplicate', 'skip'], start=1)
        ]
        return {'filename': 'f.xlsx', 'billing_period': 'x', 'rows': rows,
                'summary': {'ok': 1, 'error': 2, 'duplicate': 1, 'skip': 1}}

    def render(self, query=''):
        req = make_request('get', '/review/' + query)
        req.session['staged'] = self.staged()
        return steppage_view.step2_review(req)

    def test_opens_error_tab_first_when_file_has_errors(self):
        resp = self.render()
        self.assertEqual(resp.status_code, 200)
        body = resp.content.decode()
        self.assertIn('แถวที่ 2', body)
        self.assertIn('แถวที่ 3', body)
        self.assertNotIn('แถวที่ 1<', body)

    def test_explicit_status_and_all(self):
        self.assertIn('แถวที่ 4', self.render('?status=duplicate').content.decode())
        body = self.render('?status=all').content.decode()
        for i in range(1, 6):
            self.assertIn(f'แถวที่ {i}<', body)

    def test_amount_mismatch_tab_only_when_present(self):
        self.assertNotIn('ยอดไม่ตรง', self.render('?status=all').content.decode())
        staged = self.staged()
        staged['rows'][0].update(amount=1400, amount_calc=1320.0,
                                 amount_warning='ยอดในไฟล์ 400.00 บาท ไม่ตรงกับที่ระบบคิด 320.00 บาท')
        staged['summary']['amount_mismatch'] = 1
        req = make_request('get', '/review/?status=amount_mismatch')
        req.session['staged'] = staged
        body = steppage_view.step2_review(req).content.decode()
        self.assertIn('data-amount-mismatch', body)
        self.assertIn('>1,400.00</span>', body)
        self.assertIn('>1,320.00</span>', body)
        self.assertIn('ไม่ตรงกับที่ระบบคิด 320.00 บาท', body)
        self.assertIn('แถวที่ 1<', body)
        self.assertNotIn('แถวที่ 2<', body)


class StepThreeTests(NoDbTestCase):
    def test_import_row_error_shows_row_and_keeps_staged(self):
        req = make_request('post', '/confirm/', {'confirm': 'on'})
        req.session['staged'] = {'filename': 'f.xlsx', 'billing_period': 'x', 'rows': []}
        err = services.ImportRowError(7, 'S7', 'น้ำ')
        err.__cause__ = RuntimeError('raw driver text')
        with mock.patch.object(services, 'commit_staged_rows', side_effect=err):
            resp = steppage_view.step3_confirm(req)
        body = resp.content.decode()
        self.assertEqual(resp.status_code, 200)
        self.assertIn('แถวที่ 7', body)
        self.assertNotIn('raw driver text', body)
        self.assertIn('staged', req.session)


class EditMeterTests(NoDbTestCase):
    SUBAREA = {
        'Location_id': 'L1', 'Area_id': 'A1', 'SubArea_id': 'S1', 'SubArea_name': 'n',
        'Area_name': 'a', 'Location_name': 'l', 'contract_code': None, 'contract_no': None,
        'customer_id': None, 'customer_name': None,
        'water': {'Meter_id': 1, 'Meter_type_cd': 9, 'Meter_no': 'W1', 'Phase_type': None},
        'electric': None,
    }

    def test_db_error_on_save_renders_message_instead_of_500(self):
        req = make_request('post', '/dashboard/edit/S1/', {
            'water_enable': 'on', 'water_meter_no': 'W1',
            'billing_year': '2569', 'billing_month': '11',
        })
        with mock.patch.object(services, 'fetch_subarea_meters', return_value=self.SUBAREA), \
                mock.patch.object(services, 'fetch_reading_periods', return_value=[]), \
                mock.patch.object(services, 'fetch_period_contracts', return_value=[]), \
                mock.patch.object(services, 'fetch_readings_for_meters', return_value={}), \
                mock.patch.object(services, 'fetch_reading_history', return_value={}), \
                mock.patch.object(services, 'fetch_phase_options', return_value=[]), \
                mock.patch.object(services, 'save_subarea_meters', side_effect=RuntimeError('db')):
            resp = dashboard_view.edit_meter(req, 'S1')
        self.assertEqual(resp.status_code, 200)
        self.assertIn('บันทึกมิเตอร์และเลขอ่านไม่สำเร็จ', resp.content.decode())


class ExportTests(NoDbTestCase):
    def test_formula_like_text_is_written_as_text(self):
        wb = build_subareas_workbook([{'customer_name': '=HYPERLINK("http://x")'}])
        self.assertEqual(wb.active['E2'].data_type, 's')


class PeriodWarningViewTests(NoDbTestCase):
    """เตือนเลือกรอบบิลผิด: เก็บตอนขั้นที่ 1 แสดงขั้นที่ 2 และขั้นที่ 3 บอกรอบในช่องยืนยัน"""

    def upload(self, **warn_kw):
        import io
        from django.core.files.uploadedfile import SimpleUploadedFile
        from openpyxl import Workbook
        buf = io.BytesIO()
        Workbook().save(buf)
        f = SimpleUploadedFile('a.xlsx', buf.getvalue(),
                               content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        req = make_request('post', '/upload/', {'billing_month': '11', 'billing_year': '2569', 'excel_file': f})
        with mock.patch.object(services, 'parse_excel_staged', return_value={'rows': [], 'summary': {}}), \
                mock.patch.object(services, 'period_warnings', **warn_kw) as warn:
            resp = steppage_view.step1_upload(req)
        return req, resp, warn

    def test_step1_stores_warnings(self):
        req, resp, warn = self.upload(return_value=['ไฟล์เป็นเดือนอื่น'])
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(req.session['staged']['period_warnings'], ['ไฟล์เป็นเดือนอื่น'])
        self.assertEqual(warn.call_args.args[1:3], (2569, 11))

    def test_step1_check_failure_does_not_block(self):
        req, resp, _ = self.upload(side_effect=RuntimeError('db'))
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(req.session['staged']['period_warnings'], [])

    def test_step1_previous_reading_check_runs_and_failure_does_not_block(self):
        with mock.patch.object(services, 'flag_readings_below_previous') as flag:
            req, resp, _ = self.upload(return_value=[])
        self.assertEqual(flag.call_args.args[1:], (2569, 11))
        with mock.patch.object(services, 'flag_readings_below_previous', side_effect=RuntimeError('db')):
            req, resp, _ = self.upload(return_value=[])
        self.assertEqual(resp.status_code, 302)

    def test_step1_billed_check_runs_and_failure_does_not_block(self):
        with mock.patch.object(services, 'flag_billed_readings', side_effect=RuntimeError('db')) as flag:
            _, resp, _ = self.upload(return_value=[])
        self.assertEqual(flag.call_args.args[1:], (2569, 11))
        self.assertEqual(resp.status_code, 302)

    def test_step2_shows_warning_and_step3_names_period(self):
        req = make_request('get', '/review/')
        req.session['staged'] = {'filename': 'f.xlsx', 'billing_period': 'พฤศจิกายน 2569', 'rows': [],
                                 'summary': {}, 'period_warnings': ['ไฟล์เป็นเดือนอื่น']}
        body = steppage_view.step2_review(req).content.decode()
        self.assertIn('data-period-warning', body)
        self.assertIn('ไฟล์เป็นเดือนอื่น', body)
        req.session['staged']['period_warnings'] = []
        self.assertNotIn('data-period-warning', steppage_view.step2_review(req).content.decode())
        body = steppage_view.step3_confirm(make_request_with(req.session, 'get', '/confirm/')).content.decode()
        self.assertIn('บันทึกเป็นรอบบิล <strong class="font-semibold text-gray-900">พฤศจิกายน 2569</strong>', body)


def make_request_with(session, method, path):
    req = make_request(method, path)
    req.session = session
    return req
