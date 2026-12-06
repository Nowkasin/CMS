(function () {
  const form = document.querySelector('[data-dashboard-period-form]');
  if (!form) return;
  const year = form.querySelector('select[name="fiscal_year"]');
  if (!year) return;
  const button = form.querySelector('[data-dashboard-period-submit]');
  if (button) button.hidden = true;
  year.addEventListener('change', function () {
    if (form.requestSubmit) form.requestSubmit();
    else form.submit();
  });
})();
