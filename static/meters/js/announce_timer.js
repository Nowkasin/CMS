// นับถอยหลังแถบประกาศปิดปรับปรุง + กล่องเตือนเมื่อเหลือ 5 นาที (partials/maintenance_announce.html)
// ใช้เวลาเซิร์ฟเวอร์ (data-announce-now) ชดเชยนาฬิกาเครื่องผู้ใช้ที่อาจเพี้ยน
// ถึงเวลาเริ่ม รีโหลดหน้า -> เซิร์ฟเวอร์ตอบหน้าปิดปรับปรุง (maintenance.scheduled_closure) = พาผู้ใช้ออก
(function () {
  var bar = document.querySelector('[data-announce-start]');
  if (!bar) return;
  var start = parseInt(bar.getAttribute('data-announce-start'), 10) * 1000;
  var skew = parseInt(bar.getAttribute('data-announce-now'), 10) * 1000 - Date.now();
  var WARN = 300;
  var warn = document.querySelector('[data-announce-warning]');
  var closed = false;

  // รูปแบบเดียวกับ _time_left_label ใน meters/maintenance.py
  function label(sec) {
    var total = Math.max(1, Math.ceil(sec / 60)), h = Math.floor(total / 60), m = total % 60;
    if (!h) return m + ' นาที';
    return h + ' ชั่วโมง' + (m ? ' ' + m + ' นาที' : '');
  }

  function tick() {
    var left = Math.round((start - (Date.now() + skew)) / 1000);
    if (left <= 0) { location.reload(); return; }
    document.querySelectorAll('[data-announce-left]').forEach(function (el) { el.textContent = label(left); });
    if (!warn) return;
    if (left > WARN) { warn.classList.add('hidden'); return; }
    warn.querySelector('[data-announce-warning-left]').textContent = label(left);
    if (!closed) warn.classList.remove('hidden');
  }

  // ให้ session_timer.js ใช้นับในเมนูบัญชี (เวลาเครื่องผู้ใช้ที่ชดเชยแล้ว ms)
  window.cmsAnnounceStart = start - skew;

  if (warn) {
    warn.querySelector('[data-announce-warning-close]').addEventListener('click', function () {
      closed = true;
      warn.classList.add('hidden');
    });
  }
  document.addEventListener('visibilitychange', function () { if (!document.hidden) tick(); });
  tick();
  setInterval(tick, 5000); // ถี่กว่าตัวนับเวลาใช้งาน -- พาออกให้ใกล้เวลาเริ่มจริง
})();
