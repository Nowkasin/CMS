// ปุ่มสลับโหมดกลางวัน/กลางคืน [data-theme-toggle]: #themeToggle ในแถบบน (จอ sm ขึ้นไป) และปุ่มท้ายลิ้นชักเมนูบนมือถือ (base.html)
// html.dark ถูกใส่ตั้งแต่ <head> ของ base.html ไฟล์นี้แค่สลับ จำค่า และเปลี่ยนไอคอน/ป้ายกำกับ -- สีอยู่ใน tools/tailwind.input.css
(function () {
  var KEY = 'cms.theme';
  var root = document.documentElement;
  var btns = document.querySelectorAll('[data-theme-toggle]');
  if (!btns.length) return;

  function show(dark) {
    // aria-label คงที่ "โหมดกลางคืน" + aria-pressed บอกว่าเปิดอยู่ไหม ส่วน title บอกว่ากดแล้วจะเป็นโหมดไหน
    btns.forEach(function (btn) {
      btn.setAttribute('aria-pressed', dark ? 'true' : 'false');
      btn.title = dark ? 'เปลี่ยนเป็นโหมดกลางวัน' : 'เปลี่ยนเป็นโหมดกลางคืน';
      btn.querySelectorAll('[data-theme-icon="moon"]').forEach(function (i) { i.classList.toggle('hidden', dark); });
      btn.querySelectorAll('[data-theme-icon="sun"]').forEach(function (i) { i.classList.toggle('hidden', !dark); });
    });
  }

  show(root.classList.contains('dark'));
  btns.forEach(function (btn) {
    btn.addEventListener('click', function () {
      var dark = root.classList.toggle('dark');
      show(dark);
      try { localStorage.setItem(KEY, dark ? 'dark' : 'light'); } catch (e) { /* โหมดส่วนตัว: ไม่จำค่า */ }
    });
  });
})();
