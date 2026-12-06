// static/meters/js/invoice.js -- หน้าใบแจ้งหนี้ (invoice_search.html / invoice_print.html)
//   - เลือกทั้งหมด / นับจำนวนใบที่เลือก (ใบเดียวกันอาจมีหลายแถว นับตามค่า doc ที่ไม่ซ้ำ)
//   - ปุ่มพิมพ์กดได้เมื่อเลือกอย่างน้อย 1 ใบ
//   - ป้ายเดือน พ.ศ. ใต้ช่องประจำงวด (202611 -> พฤศจิกายน 2569)
//   - หน้าพิมพ์: ปุ่ม [data-print] สั่ง window.print()
(function () {
  'use strict';

  var THAI_MONTHS = ['มกราคม', 'กุมภาพันธ์', 'มีนาคม', 'เมษายน', 'พฤษภาคม', 'มิถุนายน',
    'กรกฎาคม', 'สิงหาคม', 'กันยายน', 'ตุลาคม', 'พฤศจิกายน', 'ธันวาคม'];

  var checks = Array.prototype.slice.call(document.querySelectorAll('[data-invoice-check]'));
  var selectAll = document.getElementById('invoiceSelectAll');
  var printBtn = document.getElementById('invoicePrintBtn');
  var counter = document.getElementById('invoiceSelectedCount');
  // แถบลอยด้านล่าง (invoice_search.html #invoicePrintBar) -- จำนวน/ยอดรวมที่เลือก + ปุ่มพิมพ์
  var bar = document.getElementById('invoicePrintBar');
  var barCount = document.getElementById('invoiceBarCount');
  var barTotal = document.getElementById('invoiceBarTotal');
  var barLimit = document.getElementById('invoiceBarLimit');
  var barClear = document.getElementById('invoiceBarClear');
  var form = document.getElementById('invoicePrintForm');
  var maxPrint = form ? parseInt(form.getAttribute('data-max-print') || '0', 10) : 0;

  function sync() {
    var docs = {};
    var total = 0;
    checks.forEach(function (c) {
      if (!c.checked || docs[c.value]) return;
      docs[c.value] = true;
      total += parseFloat(c.getAttribute('data-amount')) || 0;
    });
    var count = Object.keys(docs).length;
    checks.forEach(function (c) {
      var row = c.closest('[data-invoice-row]');
      if (row) row.classList.toggle('bg-brand-50', c.checked);
    });
    if (counter) counter.textContent = count;
    if (printBtn) printBtn.disabled = count === 0;
    if (bar) {
      bar.classList.toggle('hidden', count === 0);  // class ไม่ใช่ attribute -- .flex ทับ [hidden]
      if (barCount) barCount.textContent = count.toLocaleString('th-TH');
      if (barTotal) {
        barTotal.textContent = total.toLocaleString('th-TH', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
      }
      if (barLimit) barLimit.classList.toggle('hidden', !(maxPrint && count > maxPrint));
    }
    if (selectAll) {
      var checked = checks.filter(function (c) { return c.checked; }).length;
      selectAll.checked = checked > 0 && checked === checks.length;
      selectAll.indeterminate = checked > 0 && checked < checks.length;
    }
  }

  checks.forEach(function (c) {
    c.addEventListener('change', function () {
      // ติ๊กแถวหนึ่ง = ติ๊กทุกแถวของใบแจ้งหนี้เดียวกัน ให้เห็นชัดว่าจะพิมพ์รวมกัน
      checks.forEach(function (other) { if (other.value === c.value) other.checked = c.checked; });
      sync();
    });
  });
  if (selectAll) {
    selectAll.addEventListener('change', function () {
      checks.forEach(function (c) { c.checked = selectAll.checked; });
      sync();
    });
  }
  // กดที่แถวไหนก็ได้ = ติ๊ก/เอาติ๊กออกของแถวนั้น (บนมือถือช่องสี่เหลี่ยมเล็ก จิ้มพลาดง่าย)
  // คลิกที่ตัวช่องเองปล่อยให้เบราว์เซอร์จัดการ ไม่งั้นจะสลับสองรอบ; ลากเลือกข้อความไว้คัดลอกเลขเอกสารไม่นับเป็นคลิก
  document.querySelectorAll('[data-invoice-row]').forEach(function (row) {
    var box = row.querySelector('[data-invoice-check]');
    if (!box) return;
    row.addEventListener('click', function (e) {
      if (e.target.closest('input, a, button, label')) return;
      var sel = window.getSelection && window.getSelection();
      if (sel && String(sel).trim()) return;
      box.checked = !box.checked;
      box.dispatchEvent(new Event('change', { bubbles: true }));
    });
  });

  if (barClear) {
    barClear.addEventListener('click', function () {
      checks.forEach(function (c) { c.checked = false; });
      sync();
    });
  }
  if (checks.length) sync();

  var period = document.querySelector('[data-period-for]');
  if (period) {
    var label = document.getElementById(period.getAttribute('data-period-for'));
    var syncPeriod = function () {
      var m = /^(\d{4})(\d{2})$/.exec(period.value.trim());
      var month = m ? parseInt(m[2], 10) : 0;
      label.textContent = (m && month >= 1 && month <= 12)
        ? THAI_MONTHS[month - 1] + ' ' + (parseInt(m[1], 10) + 543) : '';
    };
    period.addEventListener('input', syncPeriod);
    syncPeriod();
  }

  document.querySelectorAll('[data-print]').forEach(function (btn) {
    btn.addEventListener('click', function () { window.print(); });
  });
})();
