const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const monthListeners = {}, yearListeners = {};
let submissions = 0, refreshes = 0;
const month = {
  value: '10',
  options: Array.from({ length: 12 }, (_, i) => ({ value: String(i + 1) })),
  addEventListener: (name, fn) => { monthListeners[name] = fn; },
  dispatchEvent: () => { refreshes += 1; },
};
const year = { value: '2569', addEventListener: (name, fn) => { yearListeners[name] = fn; } };
const button = { hidden: false };
const form = {
  querySelector: (selector) => selector.includes('month') ? month : selector.includes('year') ? year : button,
  requestSubmit: () => { submissions += 1; },
};
const periods = [{ year: 2569, month: 10 }, { year: 2569, month: 11 }, { year: 2570, month: 1 }];
vm.runInNewContext(fs.readFileSync(path.resolve(__dirname, '../../../static/meters/js/space_dashboard.js'), 'utf8'), {
  document: { querySelector: () => form, getElementById: () => ({ textContent: JSON.stringify(periods) }) },
  Event: class Event {},
});
assert.equal(submissions, 0);
assert.equal(button.hidden, true);
assert.deepEqual(month.options.filter(o => !o.hidden).map(o => o.value), ['10', '11']);
year.value = '2570';
yearListeners.change();
assert.equal(month.value, '1');
assert.equal(submissions, 1);
assert.deepEqual(month.options.filter(o => !o.disabled).map(o => o.value), ['1']);
monthListeners.change();
assert.equal(submissions, 2);
assert.equal(refreshes, 2);
console.log('Dashboard month/year interaction passed');
