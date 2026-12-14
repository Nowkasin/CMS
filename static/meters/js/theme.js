// ปุ่มสลับโหมดกลางวัน/กลางคืน (#themeToggle ใน partials/top_nav.html)
// html.dark ถูกใส่ตั้งแต่ <head> ของ base.html ไฟล์นี้แค่สลับ จำค่า และเปลี่ยนไอคอน/ป้ายกำกับ -- สีอยู่ใน tools/tailwind.input.css
(function () {
  var KEY = 'cms.theme';
  var root = document.documentElement;
  var btn = document.getElementById('themeToggle');
  if (!btn) return;

  function show(dark) {
    // aria-label คงที่ "โหมดกลางคืน" + aria-pressed บอกว่าเปิดอยู่ไหม ส่วน title บอกว่ากดแล้วจะเป็นโหมดไหน
    btn.setAttribute('aria-pressed', dark ? 'true' : 'false');
    btn.title = dark ? 'เปลี่ยนเป็นโหมดกลางวัน' : 'เปลี่ยนเป็นโหมดกลางคืน';
    btn.querySelector('[data-theme-icon="moon"]').classList.toggle('hidden', dark);
    btn.querySelector('[data-theme-icon="sun"]').classList.toggle('hidden', !dark);
  }

  show(root.classList.contains('dark'));
  btn.addEventListener('click', function () {
    var dark = root.classList.toggle('dark');
    show(dark);
    try { localStorage.setItem(KEY, dark ? 'dark' : 'light'); } catch (e) { /* โหมดส่วนตัว: ไม่จำค่า */ }
  });
})();
