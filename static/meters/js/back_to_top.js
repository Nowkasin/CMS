// static/meters/js/back_to_top.js -- ปุ่มลูกศรกลับขึ้นด้านบน (ปุ่ม #backToTop ใน base.html ใช้ทุกหน้าภายใน)
//   - โผล่เมื่อเลื่อนลงเกิน SHOW_AFTER px ซ่อนเมื่ออยู่ใกล้ด้านบน
//   - หลายหน้ามีแถบคำสั่งลอยติดขอบล่าง (class sticky + bottom-*) เช่นปุ่มบันทึกค่าล้างจาน / แถบพิมพ์ใบแจ้งหนี้
//     ปุ่มนี้ยกตัวขึ้นไปอยู่เหนือแถบนั้นเสมอ จะได้ไม่บังปุ่มบันทึก -- หาแถบเองจาก class ไม่ต้องติดป้ายในทุกหน้า
//   - ผู้ใช้ที่ตั้งลดการเคลื่อนไหว เลื่อนขึ้นทันทีไม่ใช้ smooth scroll
(function () {
  'use strict';

  var button = document.getElementById('backToTop');
  if (!button) return;

  var SHOW_AFTER = 400;
  var GAP = 12;          // ระยะห่างจากขอบล่าง / จากแถบลอย (px)
  var reduceMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var ticking = false;

  function stickyBottomBars() {
    return Array.prototype.filter.call(
      document.querySelectorAll('main [class*="sticky"][class*="bottom-"]'),
      function (el) {
        if (el.classList.contains('hidden')) return false;
        var style = window.getComputedStyle(el);
        return style.position === 'sticky' && style.display !== 'none' && style.visibility !== 'hidden';
      }
    );
  }

  function update() {
    ticking = false;
    var show = window.scrollY > SHOW_AFTER;
    button.classList.toggle('opacity-0', !show);
    button.classList.toggle('pointer-events-none', !show);
    button.classList.toggle('translate-y-2', !show);
    button.setAttribute('aria-hidden', show ? 'false' : 'true');
    button.tabIndex = show ? 0 : -1;

    // ยกขึ้นเหนือแถบลอยที่กำลังติดขอบล่างของจอ (แถบที่ยังไม่ถึงขอบล่างไม่นับ)
    var viewH = window.innerHeight;
    var lift = 0;
    stickyBottomBars().forEach(function (bar) {
      var r = bar.getBoundingClientRect();
      if (r.height && r.bottom > viewH - 40 && r.top < viewH) {
        lift = Math.max(lift, viewH - r.top);
      }
    });
    button.style.bottom = (lift ? lift + GAP : 20) + 'px';
  }

  function onScroll() {
    if (!ticking) {
      ticking = true;
      window.requestAnimationFrame(update);
    }
  }

  button.addEventListener('click', function () {
    window.scrollTo({ top: 0, behavior: reduceMotion ? 'auto' : 'smooth' });
    // ย้ายโฟกัสไปหัวข้อหน้า คนใช้คีย์บอร์ด/โปรแกรมอ่านหน้าจอจะไม่ค้างอยู่ที่ปุ่มซึ่งกำลังจะหายไป
    var heading = document.querySelector('main h1');
    if (heading) {
      if (!heading.hasAttribute('tabindex')) heading.setAttribute('tabindex', '-1');
      heading.focus({ preventScroll: true });
    }
  });

  window.addEventListener('scroll', onScroll, { passive: true });
  window.addEventListener('resize', onScroll);
  // แถบลอยบางหน้าโผล่/หายตามการเลือก (เช่นแถบพิมพ์ใบแจ้งหนี้) -- คลิกที่ใดก็คำนวณตำแหน่งใหม่
  document.addEventListener('click', onScroll, true);
  update();
})();
