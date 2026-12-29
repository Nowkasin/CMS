// หน้าล็อกอิน: โจทย์คำนวณคู่กับภาพ CAPTCHA (meters/captcha.py _work_done)
// หาเลข n ที่ SHA-256 ของ "<captcha_id>:<n>" ขึ้นต้นด้วยบิต 0 ครบ data-bits ตัว ทำเบื้องหลังระหว่างที่ผู้ใช้อ่านภาพ
// เขียน SHA-256 เองเพราะ crypto.subtle ใช้ไม่ได้บน http:// และเรียกทีละครั้งช้าเกินไป
(function () {
  const K = [], START = [];
  for (let n = 2; K.length < 64; n++) {
    let prime = true;
    for (let d = 2; d * d <= n; d++) if (n % d === 0) { prime = false; break; }
    if (!prime) continue;
    const fraction = (x) => ((x - Math.floor(x)) * 0x100000000) | 0;
    if (START.length < 8) START.push(fraction(Math.sqrt(n)));
    K.push(fraction(Math.cbrt(n)));
  }
  const w = new Int32Array(64);
  const rotate = (x, n) => (x >>> n) | (x << (32 - n));

  // 32 บิตแรกของ SHA-256 -- ข้อความ ASCII ไม่เกิน 55 ตัว (บล็อกเดียว)
  function firstWord(text) {
    w.fill(0);
    for (let i = 0; i < text.length; i++) w[i >> 2] |= text.charCodeAt(i) << (24 - (i % 4) * 8);
    w[text.length >> 2] |= 0x80 << (24 - (text.length % 4) * 8);
    w[15] = text.length * 8;
    for (let i = 16; i < 64; i++) {
      const x = w[i - 15], y = w[i - 2];
      w[i] = w[i - 16] + (rotate(x, 7) ^ rotate(x, 18) ^ (x >>> 3)) + w[i - 7] + (rotate(y, 17) ^ rotate(y, 19) ^ (y >>> 10));
    }
    let [a, b, c, d, e, f, g, h] = START;
    for (let i = 0; i < 64; i++) {
      const t1 = (h + (rotate(e, 6) ^ rotate(e, 11) ^ rotate(e, 25)) + ((e & f) ^ (~e & g)) + K[i] + w[i]) | 0;
      const t2 = ((rotate(a, 2) ^ rotate(a, 13) ^ rotate(a, 22)) + ((a & b) ^ (a & c) ^ (b & c))) | 0;
      h = g; g = f; f = e; e = (d + t1) | 0; d = c; c = b; b = a; a = (t1 + t2) | 0;
    }
    return (a + START[0]) >>> 0;
  }

  if (typeof document === 'undefined') { module.exports = firstWord; return; }   // ทดสอบด้วย node
  const output = document.querySelector('input[name="captcha_work"]');
  if (!output) return;
  const form = output.form;
  const button = form.querySelector('button[type="submit"]');
  const id = form.querySelector('input[name="captcha_id"]').value;
  const shift = 32 - parseInt(output.dataset.bits, 10);
  let n = 0;
  let waiting = false;

  // กดส่งก่อนคำนวณเสร็จ: รอแล้วส่งให้เอง (capture = ทำก่อนตัวกันกดซ้ำใน login.html)
  form.addEventListener('submit', (event) => {
    if (output.value) return;
    event.preventDefault();
    event.stopImmediatePropagation();
    waiting = true;
    button.textContent = 'กำลังตรวจสอบ…';
  }, true);

  (function work() {
    const until = performance.now() + 25;   // ทำทีละช่วงสั้นๆ ให้พิมพ์ได้ลื่น
    while (performance.now() < until) {
      for (let i = 0; i < 200; i++, n++) {
        if (firstWord(id + ':' + n) >>> shift === 0) {
          output.value = n;
          if (waiting) form.requestSubmit();
          return;
        }
      }
    }
    setTimeout(work, 0);
  })();
})();
