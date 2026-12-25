// static/meters/js/sql_flows.js -- ค้นหาในหน้าคำสั่ง SQL ของระบบ (templates/meters/sql_flows.html)
// กาง "ดูโค้ด" = โหลดโค้ดของ SP/View ตัวนั้นครั้งเดียว ถ้าพลาด กางใหม่เพื่อลองอีกครั้ง
// คำค้นตรงชื่องาน = แสดงทุกขั้นของงานนั้น / ตรงในขั้น = เหลือเฉพาะขั้นที่ตรง และกางงานให้
(function () {
  'use strict';
  const input = document.getElementById('sqlSearch');
  const empty = document.getElementById('sqlEmpty');
  const flows = Array.from(document.querySelectorAll('[data-sql-flow]')).map(function (el) {
    return {
      el: el,
      title: el.querySelector('summary').textContent.toLowerCase(),
      steps: Array.from(el.querySelectorAll('[data-sql-step]')).map(function (step) {
        return { el: step, text: step.textContent.toLowerCase() };
      }),
    };
  });

  document.querySelectorAll('[data-sql-code]').forEach(function (box) {
    const status = box.querySelector('[data-code-status]');
    let done = false;
    box.addEventListener('toggle', function () {
      if (!box.open || done) return;
      done = true;
      status.textContent = 'กำลังโหลด…';
      fetch(box.dataset.sqlCode, { credentials: 'same-origin' })
        .then(function (response) { return response.json(); })
        .then(function (data) {
          if (data.error) throw new Error(data.error);
          const pre = box.querySelector('pre');
          const copy = box.querySelector('[data-copy]');
          status.textContent = 'แก้ล่าสุดในฐานข้อมูล ' + data.modified;
          pre.textContent = data.code;
          copy.setAttribute('data-copy', data.code);
          pre.hidden = copy.hidden = false;
        })
        .catch(function (err) {
          done = false;
          status.textContent = err instanceof SyntaxError || err instanceof TypeError
            ? 'โหลดไม่สำเร็จ ปิดแล้วเปิดใหม่เพื่อลองอีกครั้ง' : err.message;
        });
    });
  });

  input.addEventListener('input', function () {
    const query = input.value.trim().toLowerCase();
    let shown = 0;
    flows.forEach(function (flow) {
      const whole = !query || flow.title.includes(query);
      let hits = 0;
      flow.steps.forEach(function (step) {
        const match = whole || step.text.includes(query);
        step.el.hidden = !match;
        if (match) hits += 1;
      });
      flow.el.hidden = hits === 0;
      flow.el.open = Boolean(query) && hits > 0;
      if (hits) shown += 1;
    });
    empty.classList.toggle('hidden', shown > 0);
  });
})();
