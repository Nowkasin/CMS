// ปุ่มเปิด/ปิดใช้งานของหน้าแก้ไข master (meter_form.html, phase_form.html) -- ใช้กับ partials/disable_modal.html
// เปิดใช้งาน (#enableBtn): ตั้ง #useOrNotField = 'on' แล้วส่งฟอร์มทันที (ไม่เสี่ยง)
// ปิดใช้งาน (#openDisableBtn): ต้องยืนยันใน #confirmModal ก่อน แล้วตั้งค่าเป็น '' จึงส่ง
// ค่าต้องเป็น 'on' / '' ให้ตรงกับ view (request.POST.get('use_or_not') == 'on')
// form.submit() ไม่ยิง event 'submit' จึงไม่ขึ้นกล่องยืนยันของ confirm_submit.js ซ้ำอีกชั้น
(function () {
  const hiddenField = document.getElementById('useOrNotField');
  const form = hiddenField && hiddenField.form;
  if (!form) return;

  const enableBtn = document.getElementById('enableBtn');
  if (enableBtn) {
    enableBtn.addEventListener('click', () => {
      hiddenField.value = 'on';
      form.submit();
    });
  }

  const openBtn = document.getElementById('openDisableBtn');
  const modal = document.getElementById('confirmModal');
  if (!openBtn || !modal) return;
  const backdrop = document.getElementById('confirmBackdrop');
  const box = document.getElementById('confirmBox');
  const btnNo = document.getElementById('confirmNo');
  const btnYes = document.getElementById('confirmYes');

  function openModal() {
    modal.classList.remove('hidden');
    modal.classList.add('flex');
    btnNo.focus();
    requestAnimationFrame(() => {
      backdrop.classList.replace('opacity-0', 'opacity-100');
      box.classList.remove('opacity-0', 'scale-90');
      box.classList.add('opacity-100', 'scale-100');
    });
  }

  function closeModal() {
    backdrop.classList.replace('opacity-100', 'opacity-0');
    box.classList.remove('opacity-100', 'scale-100');
    box.classList.add('opacity-0', 'scale-90');
    setTimeout(() => {
      modal.classList.add('hidden');
      modal.classList.remove('flex');
    }, 200);
  }

  // ยังไม่มีเลขอ่านรอบนี้ (meter_form.html) -- ต้องติ๊กยืนยันก่อน view ก็ตรวจซ้ำอีกชั้น
  const finalConfirm = document.getElementById('confirmNoFinalReading');
  if (finalConfirm) {
    const sync = () => { btnYes.disabled = !finalConfirm.checked; btnYes.classList.toggle('opacity-50', !finalConfirm.checked); };
    finalConfirm.addEventListener('change', sync);
    sync();
  }

  openBtn.addEventListener('click', openModal);
  btnNo.addEventListener('click', closeModal);
  backdrop.addEventListener('click', closeModal);
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && !modal.classList.contains('hidden')) closeModal();
  });
  btnYes.addEventListener('click', () => {
    hiddenField.value = '';
    closeModal();
    form.submit();
  });
})();
