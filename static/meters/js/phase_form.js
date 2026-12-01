// หน้า phase_form.html (Master ระบบไฟฟ้า)
//   - ช่องรหัสล็อก (readonly) เมื่อมีมิเตอร์ใช้อยู่ ปุ่ม "แก้รหัส" ปลดล็อก
//   - ขณะพิมพ์: ตรวจรหัสว่าง/ยาวเกิน/ซ้ำ (ไม่สนช่องว่าง ตัวพิมพ์เล็กใหญ่) และเตือนผลกระทบต่อมิเตอร์
//     ตรวจซ้ำที่นี่เป็นแค่ตัวช่วย service ตรวจอีกชั้นตอนบันทึกเสมอ
//   - หัวหน้า ตัวอย่างชื่อที่แสดง และแถบ "แก้อะไรไปแล้ว" อัปเดตตามที่พิมพ์
//   - ปุ่มเปิด/ปิดใช้งาน: เปิด = ตั้ง hidden field แล้ว submit ทันที, ปิด = ยืนยันผ่าน modal ก่อน
//     ค่าใน hidden field ต้องเป็น 'on' / '' ตรงกับที่ view อ่าน (request.POST.get('use_or_not') == 'on')
(function () {
  const form = document.getElementById('phaseForm');
  const hiddenField = document.getElementById('useOrNotField');
  if (!form || !hiddenField) return;

  const codeInput = document.getElementById('phaseTypeInput');
  const descInput = document.getElementById('phaseDescInput');
  const unlockBtn = document.getElementById('phaseUnlockBtn');
  const codeNote = document.getElementById('phaseCodeNote');
  const codeWarn = document.getElementById('phaseCodeWarn');
  const preview = document.getElementById('phasePreview');
  const headCode = document.getElementById('phaseHeadCode');
  const headDesc = document.getElementById('phaseHeadDesc');
  const dirty = document.getElementById('phaseDirty');
  const original = document.getElementById('phaseOriginal');
  const othersEl = document.getElementById('phaseOtherCodes');

  const isEdit = !!headDesc;
  const orig = {
    code: original ? original.dataset.code : '',
    desc: original ? original.dataset.desc : '',
    meters: original ? parseInt(original.dataset.meters || '0', 10) : 0,
    max: original ? parseInt(original.dataset.max || '10', 10) : 10,
  };
  let others = [];
  try { others = othersEl ? JSON.parse(othersEl.textContent) : []; } catch (e) { others = []; }
  const norm = (s) => String(s || '').replace(/\s+/g, '').toLowerCase();

  function note(kind, text) {
    const cls = kind === 'error'
      ? 'mt-2 rounded-lg bg-red-50 px-3 py-2 text-xs text-red-700'
      : 'mt-2 rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-800';
    const div = document.createElement('div');
    div.className = cls;
    div.textContent = text;
    return div;
  }

  function render() {
    if (!codeInput) return;
    const code = codeInput.value.trim();
    const desc = descInput ? descInput.value.trim() : '';
    if (isEdit && headCode) headCode.textContent = code || '—';
    if (headDesc) headDesc.textContent = desc;
    if (preview) preview.textContent = desc || code || '—';

    let problem = null;
    let warning = null;
    const dup = others.find((o) => norm(o) === norm(code));
    if (!code) problem = 'กรอกรหัส';
    else if (code.length > orig.max) problem = 'ยาวได้ไม่เกิน ' + orig.max + ' ตัวอักษร (ตอนนี้ ' + code.length + ')';
    else if (dup) problem = 'ซ้ำกับ “' + dup + '” ที่มีอยู่แล้ว (ต่างกันแค่ช่องว่างก็ถือว่าซ้ำ)';
    else if (isEdit && orig.meters && code !== orig.code) {
      warning = 'มิเตอร์ ' + orig.meters + ' ตัวจะยังเป็น “' + orig.code + '” ระบบไม่แก้ตามให้';
    }
    codeWarn.textContent = '';
    // ช่องว่างตอนเปิดหน้าเพิ่มใหม่ยังไม่ต้องฟ้อง -- รอให้ผู้ใช้เริ่มพิมพ์ก่อน
    if (problem && (code || codeInput.dataset.touched)) codeWarn.appendChild(note('error', problem));
    else if (warning) codeWarn.appendChild(note('warn', warning));
    codeInput.setAttribute('aria-invalid', problem ? 'true' : 'false');

    if (dirty && isEdit) {
      const changes = [];
      if (code !== orig.code) changes.push('รหัส');
      if (desc !== orig.desc) changes.push('ชื่อที่แสดง');
      dirty.textContent = changes.length ? 'แก้ ' + changes.join(', ') : 'ยังไม่มีการแก้ไข';
      dirty.classList.toggle('text-gray-900', changes.length > 0);
      dirty.classList.toggle('font-medium', changes.length > 0);
    } else if (dirty) {
      dirty.textContent = '';
    }
    form.dataset.invalid = problem ? '1' : '';
  }

  if (unlockBtn && codeInput) {
    unlockBtn.addEventListener('click', () => {
      codeInput.readOnly = false;
      codeInput.focus();
      codeInput.select();
      unlockBtn.remove();
      if (codeNote) codeNote.textContent = 'ปลดล็อกแล้ว ผลกระทบจะขึ้นทันทีที่พิมพ์';
    });
  }
  if (codeInput) {
    codeInput.addEventListener('input', () => { codeInput.dataset.touched = '1'; render(); });
  }
  if (descInput) descInput.addEventListener('input', render);

  // บล็อกการส่งเมื่อรหัสผิด -- ทำใน capture phase ก่อน confirm_submit.js จะเปิดกล่องยืนยัน
  form.addEventListener('submit', (e) => {
    render();
    if (form.dataset.invalid) {
      if (codeInput) codeInput.dataset.touched = '1';
      render();
      e.preventDefault();
      e.stopImmediatePropagation();
      if (codeInput) codeInput.focus();
    }
  }, true);
  render();

  const enableBtn = document.getElementById('enableBtn');
  if (enableBtn) {
    enableBtn.addEventListener('click', function () {
      hiddenField.value = 'on';
      form.submit();
    });
  }

  const openBtn = document.getElementById('openDisableBtn');
  if (!openBtn) return;

  const modal = document.getElementById('confirmModal');
  const backdrop = document.getElementById('confirmBackdrop');
  const box = document.getElementById('confirmBox');
  const btnNo = document.getElementById('confirmNo');
  const btnYes = document.getElementById('confirmYes');

  function openModal() {
    modal.classList.remove('hidden');
    modal.classList.add('flex');
    btnNo.focus();
    requestAnimationFrame(() => {
      backdrop.classList.remove('opacity-0');
      backdrop.classList.add('opacity-100');
      box.classList.remove('opacity-0', 'scale-90');
      box.classList.add('opacity-100', 'scale-100');
    });
  }

  function closeModal() {
    backdrop.classList.remove('opacity-100');
    backdrop.classList.add('opacity-0');
    box.classList.remove('opacity-100', 'scale-100');
    box.classList.add('opacity-0', 'scale-90');
    setTimeout(() => {
      modal.classList.add('hidden');
      modal.classList.remove('flex');
    }, 200);
  }

  openBtn.addEventListener('click', openModal);
  btnNo.addEventListener('click', closeModal);
  backdrop.addEventListener('click', closeModal);
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && !modal.classList.contains('hidden')) closeModal(); });
  btnYes.addEventListener('click', () => {
    hiddenField.value = '';
    closeModal();
    form.submit();
  });
})();
