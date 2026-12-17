(function () {
  const dialog = document.getElementById('periodReasonDialog');
  if (!dialog || typeof dialog.showModal !== 'function') return;
  const input = document.getElementById('periodReasonInput');
  const title = document.getElementById('periodReasonTitle');
  const message = document.getElementById('periodReasonMessage');
  const label = document.getElementById('periodReasonLabel');
  const confirm = document.getElementById('periodReasonConfirm');
  let pending = null;
  let submitting = false;

  document.querySelectorAll('[data-period-reason-form]').forEach(function (form) {
    const field = form.querySelector('textarea[name="reason"]');
    const wrapper = form.querySelector('[data-period-reason-field]');
    const button = form.querySelector('button[type="submit"]');
    if (!field || !wrapper || !button) return;
    // เก็บ control จริงไว้ใน Form สำหรับส่งค่า และเหลือฟอร์มเดิมเมื่อ JS ใช้งานไม่ได้
    wrapper.hidden = true;
    field.required = false;
    button.type = 'button';
    button.addEventListener('click', function () {
      if (submitting) return;
      pending = { form: form, field: field };
      title.textContent = form.dataset.confirmTitle || 'ยืนยันดำเนินการ';
      message.textContent = form.dataset.confirmMessage || '';
      label.textContent = form.querySelector('[name="action"]').value === 'reopen' ? 'เหตุผลเปิดรอบ' : 'เหตุผลปิดก่อนกำหนด';
      input.placeholder = field.placeholder;
      input.value = field.value;
      input.setCustomValidity('');
      confirm.textContent = form.dataset.confirmYes || 'ยืนยัน';
      dialog.showModal();
      input.focus();
    });
  });

  dialog.querySelectorAll('[data-period-dialog-close]').forEach(function (button) {
    button.addEventListener('click', function () { dialog.close(); });
  });
  dialog.addEventListener('close', function () { pending = null; });
  input.addEventListener('input', function () { input.setCustomValidity(''); });
  confirm.addEventListener('click', function () {
    if (!pending || submitting) return;
    input.setCustomValidity(input.value.trim() ? '' : 'กรุณาระบุเหตุผล');
    if (!input.reportValidity()) return;
    const form = pending.form;
    pending.field.value = input.value.trim();
    submitting = true;
    confirm.disabled = true;
    dialog.close();
    if (form.requestSubmit) form.requestSubmit();
    else form.submit();
  });
})();
