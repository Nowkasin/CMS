// ปุ่มย่อ/ขยายแถบเมนูบนจอคอม (id=sidebarCollapse ใน base.html)
// สถานะเก็บใน localStorage ของเบราว์เซอร์ -- base.html อ่านค่าตั้งแต่ใน <head> เพื่อไม่ให้แถบกระพริบ
// ตอนย่อ ชื่อเมนูซ่อนด้วย CSS แต่ยังอยู่ใน DOM จึงใส่ title ให้ลิงก์ไว้โชว์เมื่อเอาเมาส์ชี้
(function () {
  var KEY = 'cms.sidebarCollapsed';
  var root = document.documentElement;
  var btn = document.getElementById('sidebarCollapse');
  if (!btn) return;
  var btnLabel = btn.querySelector('[data-sidebar-label]');

  function apply(collapsed) {
    root.classList.toggle('sidebar-collapsed', collapsed);
    var text = collapsed ? 'ขยายเมนู' : 'ย่อเมนู';
    btn.setAttribute('aria-expanded', collapsed ? 'false' : 'true');
    btn.setAttribute('aria-label', text);
    btn.title = text;
    if (btnLabel) btnLabel.textContent = text;
    document.querySelectorAll('#sidebarPanel nav a').forEach(function (link) {
      var label = link.querySelector('[data-sidebar-label]');
      if (collapsed && label) link.title = label.textContent.trim();
      else link.removeAttribute('title');
    });
  }

  apply(root.classList.contains('sidebar-collapsed'));
  btn.addEventListener('click', function () {
    var collapsed = !root.classList.contains('sidebar-collapsed');
    apply(collapsed);
    try { localStorage.setItem(KEY, collapsed ? '1' : '0'); } catch (e) { /* โหมดส่วนตัว: ไม่จำสถานะ */ }
  });
})();

// Spotlight เมนูที่เลือก: วงแสงพื้นแบรนด์ (#sidebarSpot, CSS ใน tools/tailwind.input.css) วางหลังลิงก์ aria-current
// เปิดหน้าใหม่แล้ววงแสงเลื่อนจากตำแหน่งเมนูของหน้าก่อน (จำใน sessionStorage) มาที่เมนูปัจจุบัน
// ไม่มี JavaScript = ลิงก์ที่เลือกยังมีพื้นแบรนด์ของตัวเองเหมือนเดิม
(function () {
  var KEY = 'cms.sidebarSpot';
  var nav = document.querySelector('#sidebarPanel nav');
  var current = nav && nav.querySelector('a[aria-current="page"]');
  if (!current) return;
  var spot = document.createElement('div');
  spot.id = 'sidebarSpot';
  spot.setAttribute('aria-hidden', 'true');
  nav.insertBefore(spot, nav.firstChild);

  function rectOf(el) {
    var a = el.getBoundingClientRect(), n = nav.getBoundingClientRect();
    return { x: a.left - n.left + nav.scrollLeft, y: a.top - n.top + nav.scrollTop, w: a.width, h: a.height };
  }
  function put(r) {
    spot.style.width = r.w + 'px';
    spot.style.height = r.h + 'px';
    spot.style.transform = 'translate(' + r.x + 'px,' + r.y + 'px)';
  }
  // เมนูที่เลือกถูกซ่อน (พับกลุ่ม details) = ซ่อนวงแสง ไม่งั้นค้างตำแหน่งเดิมแล้วทับเมนูถัดไปที่เลื่อนขึ้นมาแทน
  // Chrome ยังให้ offsetParent/ขนาดกับลิงก์ใน details ที่พับอยู่ จึงต้องเช็ก details เอง
  function shown() { return !!current.offsetParent && !current.closest('details:not([open])'); }
  function place() {
    var vis = shown();
    spot.style.visibility = vis ? '' : 'hidden';
    if (vis) put(rectOf(current));
  }

  var prev = null;
  try { prev = JSON.parse(sessionStorage.getItem(KEY) || 'null'); } catch (e) { /* ค่าเสีย: เริ่มที่เมนูปัจจุบัน */ }
  spot.style.transition = 'none';
  if (prev && prev.w && shown()) put(prev); else place();
  nav.classList.add('spot-on');
  void spot.offsetWidth; // ให้เบราว์เซอร์วาดตำแหน่งเดิมก่อน ไม่งั้นไม่เห็นการเลื่อน
  spot.style.transition = '';
  requestAnimationFrame(place);

  window.addEventListener('resize', place);
  nav.querySelectorAll('details').forEach(function (d) { d.addEventListener('toggle', place); });
  var panel = document.getElementById('sidebarPanel');
  if (panel) panel.addEventListener('transitionend', place); // ย่อ/ขยายแถบเมนู
  window.addEventListener('pagehide', function () {
    try { if (shown()) sessionStorage.setItem(KEY, JSON.stringify(rectOf(current))); } catch (e) { /* โหมดส่วนตัว */ }
  });
})();
