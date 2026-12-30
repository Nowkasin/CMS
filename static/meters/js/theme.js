// ปุ่มสลับโหมดกลางวัน/กลางคืน [data-theme-toggle]: #themeToggle ในเมนูบัญชีบนแถบบน (จอ sm ขึ้นไป) และปุ่มท้ายลิ้นชักเมนูบนมือถือ (base.html)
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

  function apply() {
    var dark = root.classList.toggle('dark');
    show(dark);
    try { localStorage.setItem(KEY, dark ? 'dark' : 'light'); } catch (e) { /* โหมดส่วนตัว: ไม่จำค่า */ }
  }

  // ธีมใหม่ขยายเป็นวงกลมออกจากปุ่มที่กดจนเต็มจอ (ผู้ใช้ขอ 2026-12-18 ตามคลิปตัวอย่าง)
  // ใช้ View Transitions: เบราว์เซอร์ถ่ายภาพหน้าเดิมไว้ แล้วเผยหน้าใหม่ทีละวง -- งานอยู่ที่การ์ดจอ ไม่มีลูปใน JS
  // เบราว์เซอร์ที่ไม่รองรับ (Firefox รุ่นเก่า) หรือผู้ใช้ตั้งลดการเคลื่อนไหว: สลับทันทีแบบเดิม
  var reduceMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  function toggle(btn) {
    if (reduceMotion || !document.startViewTransition) { apply(); return; }
    var r = btn.getBoundingClientRect();
    var x = r.left + r.width / 2;
    var y = r.top + r.height / 2;
    // รัศมีถึงมุมจอที่ไกลที่สุด วงกลมจึงคลุมทั้งจอพอดีไม่ว่าปุ่มอยู่ตรงไหน (แถบบน/ท้ายลิ้นชักมือถือ)
    var radius = Math.hypot(Math.max(x, window.innerWidth - x), Math.max(y, window.innerHeight - y));
    var transition = document.startViewTransition(apply);
    transition.ready.then(function () {
      root.animate(
        { clipPath: ['circle(0px at ' + x + 'px ' + y + 'px)', 'circle(' + radius + 'px at ' + x + 'px ' + y + 'px)'] },
        { duration: 650, easing: 'cubic-bezier(.4, 0, .2, 1)', pseudoElement: '::view-transition-new(root)' }
      );
    }).catch(function () { /* ถูกยกเลิกกลางทาง (กดซ้ำเร็ว ๆ) ธีมสลับแล้ว ไม่ต้องทำอะไร */ });
  }

  show(root.classList.contains('dark'));
  btns.forEach(function (btn) {
    btn.addEventListener('click', function () { toggle(btn); });
  });
})();
