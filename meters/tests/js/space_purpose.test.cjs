const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
function element() {
  return {
    value: '', attrs: {}, children: [], listeners: {}, style: {},
    classList: { add() {}, remove() {}, toggle() {} },
    addEventListener(name, fn) { this.listeners[name] = fn; },
    setAttribute(key, value) { this.attrs[key] = value; },
    removeAttribute(key) { delete this.attrs[key]; },
    setCustomValidity(message) { this.error = message; },
    appendChild(child) { this.children.push(child); },
    replaceChildren() { this.children = []; },
    getBoundingClientRect() { return { left: 10, top: 100, bottom: 145, width: 400 }; },
    scrollIntoView() {}, focus() {},
  };
}
function setup(disabled = false, name = 'วัตถุประสงค์') {
  const select = Object.assign(element(), {
    id: 'space-purpose', dataset: { spaceCombobox: name }, required: true, selectedIndex: 1, className: 'test',
    options: [{ value: '', textContent: '-- เลือก --' }, { value: 'old', textContent: 'old (ค่าเดิม)' },
      { value: 'food', textContent: 'อาหารหลัก' }, { value: 'ยกเลิก', textContent: 'ยกเลิก' }],
    matches: () => disabled,
    dispatchEvent() {},
    insertAdjacentElement(_, el) { this.input = el; },
  });
  const label = {};
  const document = {
    querySelector: () => label,
    querySelectorAll: () => [select],
    createElement: element, body: element(),
  };
  vm.runInNewContext(fs.readFileSync(path.resolve(__dirname, '../../../static/meters/js/space_purpose.js'), 'utf8'), {
    document, window: { innerHeight: 800, addEventListener() {} }, Event: class {},
  });
  return { select, input: select.input, list: document.body.children[0], label };
}
const { select, input, list, label } = setup();
assert.equal(select.hidden, true);
assert.equal(label.htmlFor, input.id);
assert.equal(input.value, 'old (ค่าเดิม)');
input.listeners.focus();
assert.equal(list.children.length, 3);
input.value = 'อาหาร';
input.listeners.input();
assert.equal(list.children.length, 1);
assert.equal(select.value, '');
assert.ok(input.error);
input.listeners.keydown({ key: 'ArrowDown', preventDefault() {} });
input.listeners.keydown({ key: 'Enter', preventDefault() {} });
assert.equal(select.value, 'food');
assert.equal(input.error, '');
assert.equal(input.attrs['aria-expanded'], 'false');
input.value = 'ยกเลิก';
input.listeners.input();
assert.equal(select.value, 'ยกเลิก');
input.value = 'ไม่อยู่ในรายการ';
input.listeners.input();
assert.equal(select.value, '');
assert.equal(list.children[0].textContent, 'ไม่พบวัตถุประสงค์ที่ค้นหา');
input.listeners.keydown({ key: 'Escape', preventDefault() {} });
assert.equal(input.attrs['aria-expanded'], 'false');
const readonly = setup(true);
assert.equal(readonly.input.disabled, true);
readonly.input.listeners.focus();
assert.equal(readonly.list.children.length, 0);
const business = setup(false, 'ประเภทธุรกิจ');
assert.equal(business.input.placeholder, 'ค้นหาและเลือกประเภทธุรกิจ');
business.input.value = 'ไม่อยู่ในรายการ';
business.input.listeners.input();
assert.equal(business.list.children[0].textContent, 'ไม่พบประเภทธุรกิจที่ค้นหา');
console.log('Objective/business combobox search, keyboard, selection, invalid and readonly passed');
