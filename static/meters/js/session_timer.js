// นับถอยหลังเวลาใช้งาน + เตือนเมื่อเหลือ 5 นาที (ผู้ใช้สั่ง 2026-12-21)
// เซิร์ฟเวอร์ต่ออายุ session ทุก request (SESSION_SAVE_EVERY_REQUEST) อายุ = body[data-session-seconds]
// เวลาใช้งานล่าสุดเก็บใน localStorage ร่วมกันทุกแท็บ: ใช้งานแท็บหนึ่ง แท็บอื่นนับใหม่ตามด้วย
// shortcut: fetch/AJAX ของหน้าอื่นไม่อัปเดตเวลาใช้งาน ตัวนับจึงอาจแสดงน้อยกว่าจริง (ปลอดภัย: เตือนเร็วไปไม่ใช่ช้าไป)
(function () {
  var age = parseInt(document.body.getAttribute('data-session-seconds'), 10);
  if (!age) return;
  var KEY = 'cms.lastActivity', WARN = 300;
  var warn = document.querySelector('[data-session-warning]');
  var closed = false;

  function now() { return Date.now(); }
  function mark(t) { try { localStorage.setItem(KEY, String(t)); } catch (e) { /* โหมดส่วนตัว: นับเฉพาะแท็บนี้ */ } last = t; }
  function stored() { try { return parseInt(localStorage.getItem(KEY), 10) || 0; } catch (e) { return 0; } }
  var last = now();
  mark(last); // หน้าเพิ่งโหลด = เพิ่งมี request

  function fmt(sec) {
    var m = Math.ceil(sec / 60);
    if (m >= 60) { var h = Math.floor(m / 60), mm = m % 60; return h + ':' + (mm < 10 ? '0' : '') + mm + ' ชม.'; }
    return m + ' นาที';
  }

  // เมนูบัญชี: ประกาศปิดปรับปรุง (announce_timer.js ตั้ง window.cmsAnnounceStart) มาถึงก่อน -> นับถึงเวลาปิดแทน
  var labelEl = document.querySelector('[data-session-label]');
  var hintEl = document.querySelector('[data-session-hint]');
  var leftEls = document.querySelectorAll('[data-session-left]');
  var defaults = { label: labelEl && labelEl.textContent, hint: hintEl && hintEl.textContent };
  function showMenu(sessionLeft) {
    var closeLeft = window.cmsAnnounceStart ? Math.round((window.cmsAnnounceStart - now()) / 1000) : Infinity;
    var closing = closeLeft > 0 && closeLeft < sessionLeft;
    if (labelEl) labelEl.textContent = closing ? 'ระบบจะปิดปรับปรุงใน' : defaults.label;
    if (hintEl) hintEl.textContent = closing ? 'ถึงเวลาแล้วทุกคนจะถูกพาออกจากระบบ' : defaults.hint;
    leftEls.forEach(function (el) {
      el.textContent = fmt(closing ? closeLeft : sessionLeft);
      el.classList.toggle('text-orange-700', closing);
      el.classList.toggle('text-gray-900', !closing);
    });
  }

  function tick() {
    last = Math.max(last, stored());
    var left = Math.round((last + age * 1000 - now()) / 1000);
    if (left <= 0) { location.reload(); return; } // หมดแล้ว: ให้เซิร์ฟเวอร์พาไปหน้าล็อกอิน
    showMenu(left);
    if (!warn) return;
    if (left <= WARN && !closed) {
      warn.querySelector('[data-session-warning-left]').textContent = fmt(left);
      warn.classList.remove('hidden');
    } else if (left > WARN) {
      warn.classList.add('hidden');
      closed = false;
    }
  }

  if (warn) {
    warn.querySelector('[data-session-warning-close]').addEventListener('click', function () { closed = true; warn.classList.add('hidden'); });
    var form = warn.querySelector('[data-session-keepalive]');
    form.addEventListener('submit', function (e) {
      e.preventDefault();
      fetch(form.action, { method: 'POST', body: new FormData(form), credentials: 'same-origin', redirect: 'manual' })
        .then(function (res) {
          if (res.status === 204) { mark(now()); tick(); } else { location.reload(); } // หลุดไปแล้ว/ถูกถอนสิทธิ์
        })
        .catch(function () { location.reload(); });
    });
  }

  window.addEventListener('storage', function (e) { if (e.key === KEY) tick(); });
  document.addEventListener('visibilitychange', function () { if (!document.hidden) tick(); });
  tick();
  setInterval(tick, 15000); // แสดงเป็นนาที ไม่ต้องอัปเดตทุกวินาที
})();
