// static/meters/js/group_permissions.js -- หน้า "สิทธิ์เมนูตามกลุ่ม" (group_permissions.html)
//   - ไฮไลต์ช่องที่ติ๊กต่างจากค่าเดิม (data-orig) และนับจำนวนที่แก้บนแถบล่าง
//   - เขียนรายการ "ให้สิทธิ์ / ถอนสิทธิ์ กลุ่ม → เมนู" ลง #permSummary ให้ confirm_submit.js แสดงในกล่องยืนยัน
//   - ไม่มีการแก้เลย กดบันทึกแล้วไม่ส่งฟอร์ม (บอกในแถบแทน)
// ไม่มี JS ฟอร์มยังส่งได้ปกติ view หาช่องที่เปลี่ยนเองจากค่าใน DB
(function () {
  'use strict';

  var form = document.getElementById('permForm');
  if (!form) return;
  var boxes = Array.prototype.slice.call(form.querySelectorAll('input[name="grant"]'));
  var dirtyEl = document.getElementById('permDirty');
  var summary = document.getElementById('permSummary');

  function changed() {
    return boxes.filter(function (b) { return (b.checked ? '1' : '0') !== b.getAttribute('data-orig'); });
  }

  function sync() {
    var list = changed();
    boxes.forEach(function (b) {
      var cell = b.closest('[data-perm-cell]');
      var isChanged = list.indexOf(b) !== -1;
      if (cell) {
        cell.classList.toggle('bg-amber-50', isChanged);
        cell.classList.toggle('ring-2', isChanged);
        cell.classList.toggle('ring-amber-400', isChanged);
      }
    });
    if (dirtyEl) {
      dirtyEl.textContent = list.length ? 'แก้ ' + list.length + ' จุด' : 'ยังไม่มีการแก้ไข';
      dirtyEl.classList.toggle('font-medium', list.length > 0);
      dirtyEl.classList.toggle('text-gray-900', list.length > 0);
    }
    if (summary) {
      summary.value = list.map(function (b) {
        return (b.checked ? 'ให้สิทธิ์ ' : 'ถอนสิทธิ์ ') + b.getAttribute('data-label');
      }).join(' · ');
    }
    return list;
  }

  form.addEventListener('change', sync);
  // ไม่มีอะไรเปลี่ยน -- ไม่ต้องเปิดกล่องยืนยัน (capture ก่อน confirm_submit.js)
  form.addEventListener('submit', function (e) {
    if (!sync().length) {
      e.preventDefault();
      e.stopImmediatePropagation();
      if (dirtyEl) dirtyEl.textContent = 'ยังไม่มีการแก้ไข -- ติ๊กช่องที่ต้องการก่อนบันทึก';
    }
  }, true);
  sync();
})();
