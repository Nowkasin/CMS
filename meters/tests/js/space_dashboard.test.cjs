const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
for (const nativeSubmit of [true, false]) {
  const listeners = {};
  let submissions = 0;
  const year = { addEventListener: (name, fn) => { listeners[name] = fn; } };
  const button = { hidden: false };
  const form = {
    querySelector: selector => selector.includes('fiscal_year') ? year : button,
    submit: () => { submissions += 1; },
  };
  if (nativeSubmit) form.requestSubmit = () => { submissions += 1; };
  vm.runInNewContext(fs.readFileSync(path.resolve(__dirname, '../../../static/meters/js/space_dashboard.js'), 'utf8'), {
    document: { querySelector: () => form },
  });
  assert.equal(submissions, 0);
  assert.equal(button.hidden, true);
  listeners.change();
  assert.equal(submissions, 1);
}
console.log('Dashboard fiscal year auto-submit and fallback passed');
