(function () {
  const form = document.querySelector('[data-dashboard-period-form]');
  if (!form) return;
  const month = form.querySelector('select[name="month"]');
  const year = form.querySelector('select[name="year"]');
  const data = document.getElementById('dashboard-calendar-periods');
  if (!month || !year || !data) return;
  let periods;
  try { periods = JSON.parse(data.textContent); } catch (_) { return; }
  function updateMonths() {
    const previous = month.value;
    const available = periods.filter(function (period) { return String(period.year) === year.value; });
    Array.from(month.options).forEach(function (option) {
      const enabled = available.some(function (period) { return String(period.month) === option.value; });
      option.disabled = !enabled;
      option.hidden = !enabled;
    });
    if (available.some(function (period) { return String(period.month) === previous; })) {
      month.value = previous;
    } else {
      month.value = available.length ? String(available[0].month) : '';
    }
    month.dispatchEvent(new Event('custom-select:refresh'));
  }
  updateMonths();
  const button = form.querySelector('[data-dashboard-period-submit]');
  if (button) button.hidden = true;
  function submit() {
    if (form.requestSubmit) form.requestSubmit();
    else form.submit();
  }
  month.addEventListener('change', submit);
  year.addEventListener('change', function () {
    updateMonths();
    submit();
  });
})();
