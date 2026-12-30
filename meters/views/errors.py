from django.shortcuts import redirect, render

from .. import scan_guard


def page_not_found(request, exception=None):
    """ใช้หน้าเดียวกับการปฏิเสธสิทธิ์เพื่อไม่เปิดเผยว่า URL มีอยู่จริง"""
    if request.resolver_match is None:   # ไม่นับไฟล์ static ที่หาไม่เจอ และเมนูที่ไม่มีสิทธิ์
        scan_guard.count_missing_page(request)
    if not request.user.is_authenticated:
        return redirect('login')
    if not request.session.get('cms_permissions', {}):
        return redirect('no_permission')
    return render(request, 'meters/404.html', status=404)

