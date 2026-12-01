// หน้า edit_meter.html -- checkbox เปิด/ปิดการ์ดมิเตอร์น้ำ-ไฟ
// ปิดอยู่ = ทำให้ช่องในการ์ดนั้น disabled (ช่องที่ disabled จะไม่ถูกส่งไปกับฟอร์ม)
(function () {
  function wireToggle(checkboxId, fieldsId) {
    const checkbox = document.getElementById(checkboxId);
    const fields = document.getElementById(fieldsId);
    if (!checkbox || !fields) return;

    const inputs = fields.querySelectorAll('input, select');

    function sync() {
      const on = checkbox.checked;
      fields.classList.toggle('opacity-40', !on);
      fields.classList.toggle('pointer-events-none', !on);
      inputs.forEach((el) => {
        el.disabled = !on;
        if (el.matches('select[data-custom-select]')) {
          el.dispatchEvent(new Event('custom-select:refresh'));
        }
      });
    }

    checkbox.addEventListener('change', sync);
  }

  wireToggle('waterEnable', 'waterFields');
  wireToggle('electricEnable', 'electricFields');
})();

// ---------------------------------------------------------------------------
// คิดหน่วย/ยอดเงินตัวอย่างใต้ช่องเลขอ่าน (partials/reading_inputs.html [data-reading-calc])
// สูตรเดียวกับ meters/services/billing.py -- server คิดใหม่เองตอนบันทึกเสมอ ตรงนี้แค่ให้เห็นก่อน
// ---------------------------------------------------------------------------
(function () {
  const money = (n) => n.toLocaleString('th-TH', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const num = (n) => n.toLocaleString('th-TH', { maximumFractionDigits: 2 });
  const toInt = (v) => {
    const s = String(v || '').replace(/,/g, '').trim();
    return /^\d+$/.test(s) ? parseInt(s, 10) : null;
  };

  document.querySelectorAll('[data-reading-calc]').forEach((box) => {
    const before = box.querySelector('[data-reading-before]');
    const after = box.querySelector('[data-reading-after]');
    const out = box.querySelector('[data-calc-preview]');
    if (!before || !after || !out) return;
    const mul = parseFloat(box.dataset.multiplier) || 1;
    const price = parseFloat(box.dataset.unitPrice);
    const avg = parseFloat(box.dataset.avgUnits);

    const render = () => {
      const b = toInt(before.value);
      const a = toInt(after.value);
      out.className = out.className.replace(/\b(text-red-700|bg-red-50|ring-red-200|text-amber-800|bg-amber-50|ring-amber-200)\b/g, '').trim();
      if (b === null || a === null || before.disabled) {
        out.classList.add('hidden');
        return;
      }
      out.classList.remove('hidden');
      const dial = a - b;
      if (dial < 0) {
        out.classList.add('text-red-700', 'bg-red-50', 'ring-red-200');
        out.textContent = 'เลขอ่านหลังน้อยกว่าเลขอ่านก่อน -- ตรวจว่าสลับช่องหรือพิมพ์ผิด (ถ้ามิเตอร์ถูกเปลี่ยนใหม่ ให้กด "แก้เลขก่อน")';
        return;
      }
      const units = Math.round(dial * mul * 100) / 100;
      let text = 'ผลต่างหน้าปัด ' + num(dial);
      if (mul !== 1) text += ' × ' + num(mul) + ' = ' + num(units) + ' หน่วย';
      else text += ' หน่วย';
      if (Number.isFinite(price)) text += ' · ยอดเงิน ' + money(Math.round(units * price * 100) / 100) + ' บาท';
      let warn = '';
      if (units === 0) warn = 'หน่วยเป็น 0 -- ร้านปิด หรืออ่านเลขเดิมซ้ำ?';
      else if (Number.isFinite(avg) && avg > 0 && units > avg * 2) {
        warn = 'สูงกว่าค่าเฉลี่ย ' + (units / avg).toFixed(1) + ' เท่า -- ตรวจเลขอ่านอีกครั้ง';
      }
      if (warn) {
        out.classList.add('text-amber-800', 'bg-amber-50', 'ring-amber-200');
        text += ' · ' + warn;
      }
      out.textContent = text;
    };

    before.addEventListener('input', render);
    after.addEventListener('input', render);
    render();
  });

  // ปลดล็อกเลขอ่านก่อนที่ระบบเติมจากรอบก่อนหน้า (กรณีเปลี่ยนมิเตอร์/เลขรอบก่อนผิด)
  document.querySelectorAll('[data-unlock-before]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const input = document.getElementById(btn.dataset.unlockBefore);
      if (!input) return;
      input.readOnly = false;
      input.focus();
      input.select();
      btn.remove();
    });
  });
})();
