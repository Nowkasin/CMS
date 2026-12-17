const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
function element() {
  return { value: '', disabled: false, listeners: {}, addEventListener(name, fn) { this.listeners[name] = fn; } };
}
const input = Object.assign(element(), {
  setCustomValidity(message) { this.error = message; },
  reportValidity() { return !this.error; },
  focus() {},
});
const confirm = element(), close = element(), field = { value: '', required: true, placeholder: 'เหตุผล' };
const wrapper = {}, trigger = element();
let submitted = 0, opened = 0;
const form = {
  dataset: { confirmTitle: 'ปิดรอบพฤศจิกายน', confirmMessage: 'รอรอบถัดไปถึงวันที่ 1', confirmYes: 'ยืนยันปิดก่อนกำหนด' },
  querySelector(selector) {
    if (selector.includes('textarea')) return field;
    if (selector.includes('data-period-reason-field')) return wrapper;
    if (selector.includes('button')) return trigger;
    return { value: 'close_early' };
  },
  requestSubmit() { submitted += 1; },
};
const dialog = Object.assign(element(), {
  querySelectorAll: () => [close],
  showModal() { opened += 1; },
  close() { this.listeners.close(); },
});
const elements = {
  periodReasonDialog: dialog, periodReasonInput: input, periodReasonConfirm: confirm,
  periodReasonTitle: {}, periodReasonMessage: {}, periodReasonLabel: {},
};
vm.runInNewContext(fs.readFileSync(path.resolve(__dirname, '../../../static/meters/js/system_settings.js'), 'utf8'), {
  document: { getElementById: name => elements[name], querySelectorAll: () => [form] },
});
assert.equal(wrapper.hidden, true);
assert.equal(field.required, false);
assert.equal(trigger.type, 'button');
trigger.listeners.click();
assert.equal(opened, 1);
assert.equal(submitted, 0);
input.value = '   ';
confirm.listeners.click();
assert.equal(submitted, 0);
assert.ok(input.error);
close.listeners.click();
assert.equal(submitted, 0);
trigger.listeners.click();
input.value = ' ทดสอบก่อนกำหนด ';
confirm.listeners.click();
assert.equal(submitted, 1);
assert.equal(field.value, 'ทดสอบก่อนกำหนด');
confirm.listeners.click();
assert.equal(submitted, 1);
console.log('Period reason modal validation/cancel/submit passed');
