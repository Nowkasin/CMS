(() => {
  const dialog = document.getElementById('comparison-dialog');
  if (!dialog || typeof dialog.showModal !== 'function') return;
  const title = document.getElementById('comparison-dialog-title');
  const name = document.getElementById('comparison-dialog-name');
  const content = document.getElementById('comparison-dialog-content');
  let opener = null;
  let previousOverflow = '';
  document.querySelectorAll('[data-comparison-open]').forEach(button => {
    const fallback = button.parentElement.querySelector('[data-comparison-fallback]');
    const fields = fallback && fallback.querySelector('[data-comparison-fields]');
    if (!fields) return;
    // ค่าในตารางผ่าน Django escaping แล้ว เก็บรายละเอียดเดิมไว้เป็น fallback เมื่อไม่มี JS
    fallback.hidden = true;
    button.classList.remove('hidden');
    button.addEventListener('click', () => {
      title.textContent = `การเปลี่ยนแปลงพื้นที่ ${button.dataset.code}`;
      name.textContent = button.dataset.name;
      content.replaceChildren(fields.cloneNode(true));
      opener = button;
      previousOverflow = document.body.style.overflow;
      dialog.showModal();
      document.body.style.overflow = 'hidden';
    });
  });
  dialog.querySelectorAll('[data-comparison-close]').forEach(button => {
    button.addEventListener('click', () => dialog.close());
  });
  dialog.addEventListener('click', event => {
    if (event.target !== dialog) return;
    const rect = dialog.getBoundingClientRect();
    if (event.clientX < rect.left || event.clientX > rect.right || event.clientY < rect.top || event.clientY > rect.bottom) dialog.close();
  });
  dialog.addEventListener('close', () => {
    document.body.style.overflow = previousOverflow;
    content.replaceChildren();
    if (opener) opener.focus({ preventScroll: true });
    opener = null;
  });
})();
