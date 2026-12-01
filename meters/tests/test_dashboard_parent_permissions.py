from unittest.mock import patch

from django.contrib.auth.models import User
from django.template.loader import render_to_string
from django.test import RequestFactory, SimpleTestCase
from django.urls import resolve, reverse

from meters.permission_middleware import CMSMenuPermissionMiddleware
from meters.permissions import first_allowed_url_name, has_menu_permission, start_view_as
from meters.views.auth import no_permission_view, _safe_next_url


class DashboardParentPermissionTests(SimpleTestCase):
    def request(self, path, permissions, method='get'):
        request = getattr(RequestFactory(), method)(path, HTTP_HOST='localhost')
        request.user = User(username='tester')
        request.session = {'cms_permissions': permissions}
        request.resolver_match = resolve(path)
        return request

    def test_direct_urls_require_parent_and_correct_child(self):
        paths = [('dashboard', 'dashboard_view'), ('dashboard_legacy', 'dashboard_view'),
                 ('export_meters', 'dashboard_view'), ('space_dashboard', 'space_dashboard_view')]
        middleware = CMSMenuPermissionMiddleware(lambda request: None)
        for name, child in paths:
            for permissions, allowed in [
                ({child: True}, False), ({'dashboard_group': True}, False),
                ({'dashboard_group': True, child: True}, True),
            ]:
                with self.subTest(name=name, permissions=permissions):
                    request = self.request(reverse(name), permissions)
                    with patch.object(middleware, '_refresh_access', return_value=True):
                        response = middleware.process_view(request, None, (), {})
                    if allowed:
                        self.assertIsNone(response)
                    else:
                        self.assertEqual(response.status_code, 404)

    def test_edit_post_cannot_bypass_parent(self):
        request = self.request(reverse('edit_meter', args=['A1']), {'dashboard_view': True}, 'post')
        middleware = CMSMenuPermissionMiddleware(lambda request: None)
        with patch.object(middleware, '_refresh_access', return_value=True):
            self.assertEqual(middleware.process_view(request, None, (), {}).status_code, 404)

    def test_sidebar_shows_only_children_with_both_permissions(self):
        for permissions, meter, space in [
            ({'dashboard_view': True, 'space_dashboard_view': True}, False, False),
            ({'dashboard_group': True}, False, False),
            ({'dashboard_group': True, 'dashboard_view': True}, True, False),
            ({'dashboard_group': True, 'space_dashboard_view': True}, False, True),
            ({'dashboard_group': True, 'dashboard_view': True, 'space_dashboard_view': True}, True, True),
        ]:
            request = self.request(reverse('dashboard'), permissions)
            html = render_to_string('meters/partials/sidebar.html', request=request)
            self.assertEqual(reverse('dashboard') in html, meter)
            self.assertEqual(reverse('space_dashboard') in html, space)

    def test_no_usable_child_does_not_redirect_in_a_loop(self):
        for permissions in ({'dashboard_group': True}, {'dashboard_view': True}):
            self.assertIsNone(first_allowed_url_name(permissions))
            request = self.request(reverse('no_permission'), permissions)
            self.assertEqual(no_permission_view(request).status_code, 403)
            request.GET = request.GET.copy()
            request.GET['next'] = reverse('dashboard')
            self.assertEqual(_safe_next_url(request), reverse('no_permission'))

    def test_simulated_group_keeps_parent_requirement(self):
        session = {'cms_permissions': {'dashboard_group': True, 'dashboard_view': True}}
        start_view_as(session, {'id': 'G', 'name': 'Staff', 'permissions': {'dashboard_view': True}})
        self.assertFalse(has_menu_permission(session['cms_permissions'], 'dashboard_view'))
        self.assertEqual(session['cms_home_url'], reverse('no_permission'))
