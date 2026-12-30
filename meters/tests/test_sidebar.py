from django.contrib.auth.models import User
from django.contrib.sessions.backends.signed_cookies import SessionStore
from django.template.loader import render_to_string
from django.test import RequestFactory, override_settings
from django.urls import resolve, reverse

from meters.templatetags.cms_text import is_one_of

from .helpers import NoDbTestCase


def render_partial(name, path, permissions):
    req = RequestFactory().get(path, HTTP_HOST='localhost')
    req.user = User(username='tester')
    req.session = SessionStore()
    req.session['cms_permissions'] = permissions
    req.resolver_match = resolve(path)
    return render_to_string(f'meters/partials/{name}.html', request=req)


class SidebarTests(NoDbTestCase):
    def test_is_one_of(self):
        self.assertTrue(is_one_of('meter_new', 'meter_list, meter_new'))
        self.assertFalse(is_one_of('meter', 'meter_list,meter_new'))
        self.assertFalse(is_one_of(None, 'meter_list'))

    def test_active_menu_has_aria_current(self):
        html = render_partial('sidebar', '/invoice/', {'invoice_print': True, 'dashboard_view': True})
        self.assertEqual(html.count('aria-current="page"'), 1)
        active = html.split('aria-current="page"')[0].rsplit('<a href=', 1)[1]
        self.assertIn('/invoice/', active)
        self.assertIn('focus-visible:ring-2', html)

    @override_settings(CMS_ENVIRONMENT='DEV')
    def test_environment_badge_on_dev(self):
        html = render_partial('top_nav', '/invoice/', {'invoice_print': True})
        self.assertIn('data-env-badge', html)
        self.assertIn('>DEV<', html)

    @override_settings(CMS_ENVIRONMENT='')
    def test_no_badge_on_production(self):
        html = render_partial('top_nav', '/invoice/', {'invoice_print': True})
        self.assertNotIn('data-env-badge', html)


ADMIN_GROUP = {'id': '9b148353-6383-40d7-b3b8-f04fc8c5a4c5', 'name': 'ผู้ดูแลระบบ ( Admin )'}
STAFF_GROUP = {'id': '31200B53-36EC-47A1-88F2-4463A597C0F9', 'name': 'ทดสอบ หน้าบ้านสร้างสัญญา'}


@override_settings(CMS_ADMIN_GROUP_IDS=['9B148353-6383-40D7-B3B8-F04FC8C5A4C5'])
class RoleBadgeTests(NoDbTestCase):
    def render_nav(self, groups):
        req = RequestFactory().get('/invoice/', HTTP_HOST='localhost')
        req.user = User(username='tester')
        req.session = SessionStore()
        req.session['cms_permissions'] = {'invoice_print': True}
        req.session['cms_groups'] = groups
        req.resolver_match = resolve('/invoice/')
        return render_to_string('meters/partials/top_nav.html', request=req)

    def test_admin_group_shows_badge(self):
        html = self.render_nav([STAFF_GROUP, ADMIN_GROUP])   # GroupId ตัวพิมพ์เล็กก็ต้องตรง
        self.assertIn('data-role-badge>', html)
        self.assertNotIn('data-role-badge-staff', html)
        self.assertIn('กลุ่มผู้ใช้: ทดสอบ หน้าบ้านสร้างสัญญา, ผู้ดูแลระบบ ( Admin )', html)

    def test_other_groups_show_staff_badge(self):
        html = self.render_nav([STAFF_GROUP])
        self.assertNotIn('data-role-badge>', html)
        self.assertIn('data-role-badge-staff>เจ้าหน้าที่<', html)

    def test_no_groups_in_session(self):
        html = self.render_nav([])
        self.assertNotIn('data-role-badge>', html)
        self.assertIn('data-role-badge-staff', html)
        self.assertNotIn('กลุ่มผู้ใช้:', html)


ALL_MENUS = {k: True for k in (
    'dashboard_group', 'dashboard_view', 'space_dashboard_view', 'excel_upload', 'dishwash_fee', 'excel_download', 'invoice_print',
    'space_profile_view', 'contract_termination', 'meter_management', 'phase_management', 'ct_management', 'activity_log_view')}


class SidebarOrderTests(NoDbTestCase):
    """ลำดับเมนูตามขั้นตอนงาน (ผู้ใช้กำหนด 2026-12-02) และกลุ่มตั้งค่าที่พับไว้"""

    def labels(self, html):
        import re
        return re.findall(r'<span data-sidebar-label>([^<]+)</span>', html)

    def test_menu_order_follows_monthly_workflow(self):
        labels = self.labels(render_partial('sidebar', '/invoice/', ALL_MENUS))
        expected = ['แดชบอร์ด', 'ข้อมูลมิเตอร์', 'ภาพรวมพื้นที่เช่า',
                    'อัปโหลดไฟล์', 'ค่าล้างจาน', 'ดาวน์โหลด Excel', 'ใบแจ้งหนี้',
                    'ข้อมูลพื้นที่และร้านค้า', 'ยกเลิกสัญญา',
                    'ตั้งค่าและข้อมูลหลัก', 'จัดการมิเตอร์', 'จัดการระบบไฟฟ้า', 'อัตรา CT', 'ประวัติการใช้งาน',
                    'คู่มือการใช้งาน']
        self.assertEqual(labels, expected)

    def test_settings_group_closed_on_daily_pages_open_inside(self):
        closed = render_partial('sidebar', '/invoice/', ALL_MENUS)
        self.assertRegex(closed, r'data-sidebar-group="settings" data-tour="menu-settings"\s*>')
        opened = render_partial('sidebar', '/meters/', ALL_MENUS)
        self.assertRegex(opened, r'data-sidebar-group="settings" data-tour="menu-settings"\s*open>')

    def test_empty_groups_have_no_heading(self):
        html = render_partial('sidebar', '/invoice/', {'invoice_print': True})
        self.assertIn('งานประจำเดือน', html)
        for heading in ('สัญญาและพื้นที่', 'ตั้งค่าและข้อมูลหลัก', '>ภาพรวม<'):
            self.assertNotIn(heading, html)


@override_settings(CMS_ADMIN_GROUP_IDS=['9B148353-6383-40D7-B3B8-F04FC8C5A4C5'])
class MobileDrawerTests(NoDbTestCase):
    """ลิ้นชักเมนูบนมือถือ: ชื่อ ป้ายบทบาท เมนูผู้ดูแล โหมดสี และออกจากระบบ ย้ายมาจากแถบบน"""

    def render(self, partial, groups, dept=None):
        req = RequestFactory().get('/invoice/', HTTP_HOST='localhost')
        req.user = User(username='tester')
        req.session = SessionStore()
        req.session['cms_permissions'] = {'invoice_print': True}
        req.session['cms_groups'] = groups
        req.session['cms_display_name'] = 'ทดสอบ ระบบ'
        if dept:
            req.session['cms_dept_code'] = dept
        req.resolver_match = resolve('/invoice/')
        return render_to_string(f'meters/partials/{partial}.html', request=req)

    def test_admin_header_and_admin_links(self):
        self.assertIn('data-drawer-role>ผู้ดูแลระบบ<', self.render('drawer_user', [ADMIN_GROUP]))
        html = self.render('drawer_actions', [ADMIN_GROUP])
        self.assertIn('data-drawer-admin', html)
        self.assertIn(reverse('group_permissions'), html)

    @override_settings(CMS_OWNER_DEPT_CODES={'PHY': ['5024'], 'SUS': ['5025']})
    def test_unit_label_for_staff_only(self):
        req_unit = self.render('drawer_user', [STAFF_GROUP], dept='5025')
        self.assertIn('data-drawer-unit>ส่วนพัฒนาความยั่งยืน<', req_unit)
        self.assertNotIn('data-drawer-unit', self.render('drawer_user', [ADMIN_GROUP], dept='5025'))
        self.assertNotIn('data-drawer-unit', self.render('drawer_user', [STAFF_GROUP], dept='9999'))

    def test_staff_has_no_admin_links(self):
        self.assertIn('data-drawer-role>เจ้าหน้าที่<', self.render('drawer_user', [STAFF_GROUP]))
        self.assertNotIn('data-drawer-admin', self.render('drawer_actions', [STAFF_GROUP]))

    def test_logout_is_post_with_csrf_and_theme_toggle(self):
        html = self.render('drawer_actions', [STAFF_GROUP])
        self.assertIn(f'<form method="post" action="{reverse("logout")}">', html)
        self.assertIn('csrfmiddlewaretoken', html)
        self.assertIn('data-theme-toggle', html)
