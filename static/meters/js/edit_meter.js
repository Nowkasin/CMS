// หน้า edit_meter.html
//  1) checkbox #waterEnable / #electricEnable เปิด-ปิดแผงมิเตอร์ (ช่องที่ disabled จะไม่ถูกส่งไปกับฟอร์ม)
//  2) คิดหน่วย/ยอดเงินตัวอย่างใต้แถวเลขอ่าน (partials/reading_inputs.html [data-reading-calc])
//     สูตรเดียวกับ meters/services/billing.py -- server คิดใหม่เองตอนบันทึกเสมอ ตรงนี้แค่ให้เห็นก่อน
//  3) ยอดรวมในแถบล่าง #meterTotals
//  4) ปุ่ม "แก้เลขก่อน" ปลดล็อกเลขอ่านก่อนที่ระบบเติมจากรอบก่อนหน้า
(function () {
  const money = (n) => n.toLocaleString('th-TH', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const num = (n) => n.toLocaleString('th-TH', { maximumFractionDigits: 2 });
  const toInt = (v) => {
    const s = String(v || '').replace(/,/g, '').trim();
    return /^\d+$/.test(s) ? parseInt(s, 10) : null;
  };

  // ช่องเลขอ่านรับเฉพาะตัวเลข (ผู้ใช้ขอ 2026-12-17): ตัดตัวอักษร จุด ลูกน้ำ ช่องว่างทิ้งทันทีที่พิมพ์/วาง
  // เลขไทย ๐–๙ (คีย์บอร์ดไทย) แปลงเป็น 0–9 ให้ server ยังตรวจซ้ำด้วย safe_int เสมอ
  const THAI_DIGITS = '๐๑๒๓๔๕๖๗๘๙';
  const digitsOnly = (input) => {
    input.addEventListener('input', () => {
      const raw = input.value;
      const clean = raw.replace(/[๐-๙]/g, (d) => String(THAI_DIGITS.indexOf(d))).replace(/\D/g, '');
      if (clean === raw) return;
      // คงตำแหน่งเคอร์เซอร์ไว้หลังตัวเลขที่เพิ่งพิมพ์ ไม่กระโดดไปท้ายช่อง
      const caret = input.selectionStart == null ? clean.length
        : raw.slice(0, input.selectionStart).replace(/[๐-๙]/g, '0').replace(/\D/g, '').length;
      input.value = clean;
      try { input.setSelectionRange(caret, caret); } catch (e) { /* บางเบราว์เซอร์ไม่รองรับ */ }
    });
  };

  const TONES = {
    neutral: ['bg-gray-50', 'text-gray-600'],
    warn: ['bg-amber-50', 'text-amber-900', 'ring-1', 'ring-amber-300'],
    error: ['bg-red-50', 'text-red-800', 'ring-1', 'ring-red-300'],
  };
  const ALL_TONE_CLASSES = [...new Set(Object.values(TONES).flat())];

  const boxes = [];
  const totalsEl = document.getElementById('meterTotals');

  function updateTotals() {
    if (!totalsEl) return;
    const parts = [];
    const bad = boxes.filter((b) => b.enabled() && b.backwards).map((b) => b.label);
    let amount = 0;
    let hasAmount = false;
    boxes.forEach((b) => {
      if (!b.enabled() || b.units === null) return;
      parts.push(b.label + ' ' + num(b.units) + ' หน่วย');
      if (b.amount !== null) {
        amount += b.amount;
        hasAmount = true;
      }
    });
    if (bad.length) {
      totalsEl.textContent = 'เลขหลังของ' + bad.join(' และ ') + 'น้อยกว่าเลขก่อน ตรวจก่อนบันทึก';
      return;
    }
    if (!parts.length) {
      totalsEl.textContent = 'ยอดจะคิดให้เมื่อกรอกเลขอ่านครบ';
      return;
    }
    if (hasAmount) parts.push('รวม ' + money(Math.round(amount * 100) / 100) + ' บาท');
    totalsEl.textContent = parts.join(' · ');
  }

  document.querySelectorAll('[data-reading-calc]').forEach((box) => {
    const before = box.querySelector('[data-reading-before]');
    const after = box.querySelector('[data-reading-after]');
    const out = box.querySelector('[data-calc-preview]');
    if (!before || !after || !out) return;
    const formula = out.querySelector('[data-calc-formula]');
    const result = out.querySelector('[data-calc-result]');
    const warnEl = out.querySelector('[data-calc-warn]');
    const mul = parseFloat(box.dataset.multiplier) || 1;
    const lossPct = parseFloat(box.dataset.lossPct) || 0;
    const price = parseFloat(box.dataset.unitPrice);
    const avg = parseFloat(box.dataset.avgUnits);
    const state = { label: box.dataset.label || '', units: null, amount: null, backwards: false, enabled: () => !after.disabled };
    boxes.push(state);

    const setTone = (tone) => {
      out.classList.remove(...ALL_TONE_CLASSES);
      out.classList.add(...TONES[tone]);
    };
    const show = (tone, f, r, w) => {
      setTone(tone);
      formula.textContent = f;
      result.textContent = r || '';
      warnEl.textContent = w || '';
      warnEl.classList.toggle('hidden', !w);
    };

    const render = () => {
      state.units = null;
      state.amount = null;
      state.backwards = false;
      const b = toInt(before.value);
      const a = toInt(after.value);
      if (after.disabled) {
        show('neutral', 'ไม่ได้แก้ไขมิเตอร์นี้');
      } else if (b === null || a === null) {
        show('neutral', b === null ? 'กรอกเลขก่อนและเลขหลังเพื่อคิดหน่วย' : 'กรอกเลขหลังเพื่อคิดหน่วย');
      } else if (a < b) {
        state.backwards = true;
        show('error', 'เลขหลังน้อยกว่าเลขก่อน ' + num(b - a), '',
          'ตรวจว่าสลับช่องหรือพิมพ์ผิด ถ้ามิเตอร์ถูกเปลี่ยนใหม่ ให้กด "แก้เลขก่อน"');
      } else {
        const dial = a - b;
        // ปัดหน่วยสูญเสียเป็น 2 ตำแหน่งก่อนคูณ CT เหมือน billing.compute_reading
        const loss = Math.round(dial * lossPct) / 100;
        const units = Math.round((dial + loss) * mul * 100) / 100;
        state.units = units;
        // ไม่มี CT/ค่าสูญเสีย ผลต่าง = หน่วย อยู่แล้ว ไม่ต้องโชว์สูตร
        let f = 'ใช้ไป';
        if (lossPct) {
          f = 'ผลต่าง ' + num(dial) + ' + สูญเสีย ' + num(lossPct) + '% ' + num(loss) + (mul !== 1 ? ' แล้ว × ' + num(mul) : '') + ' =';
        } else if (mul !== 1) {
          f = 'ผลต่าง ' + num(dial) + ' × ' + num(mul) + ' =';
        }
        let r = num(units) + ' หน่วย';
        if (Number.isFinite(price)) {
          state.amount = Math.round(units * price * 100) / 100;
          r += ' · ' + money(state.amount) + ' บาท';
        }
        let w = '';
        if (units === 0) w = 'หน่วยเป็น 0 -- ร้านปิด หรืออ่านเลขเดิมซ้ำ?';
        else if (Number.isFinite(avg) && avg > 0 && units > avg * 2) {
          w = 'สูงกว่าค่าเฉลี่ย ' + (units / avg).toFixed(1) + ' เท่า -- ตรวจเลขอ่านอีกครั้ง';
        }
        show(w ? 'warn' : 'neutral', f, r, w);
      }
      updateTotals();
    };

    state.render = render;
    digitsOnly(before);
    digitsOnly(after);
    before.addEventListener('input', render);
    after.addEventListener('input', render);
    render();
  });

  function wireToggle(checkboxId, fieldsId) {
    const checkbox = document.getElementById(checkboxId);
    const fields = document.getElementById(fieldsId);
    if (!checkbox || !fields) return;
    const inputs = fields.querySelectorAll('input, select');

    checkbox.addEventListener('change', () => {
      const on = checkbox.checked;
      fields.classList.toggle('opacity-40', !on);
      fields.classList.toggle('pointer-events-none', !on);
      inputs.forEach((el) => {
        el.disabled = !on;
        if (el.matches('select[data-custom-select]')) {
          el.dispatchEvent(new Event('custom-select:refresh'));
        }
      });
      boxes.forEach((b) => b.render());
    });
  }

  wireToggle('waterEnable', 'waterFields');
  wireToggle('electricEnable', 'electricFields');

  document.querySelectorAll('[data-unlock-before]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const input = document.getElementById(btn.dataset.unlockBefore);
      if (!input) return;
      input.readOnly = false;
      input.removeAttribute('title');
      input.focus();
      input.select();
      btn.remove();
    });
  });
})();
