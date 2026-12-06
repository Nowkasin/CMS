const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
function element() {
  return {
    value: '', attrs: {}, children: [], listeners: {}, style: {}, dataset: {},
    classList: { add() {}, remove() {}, toggle() {} },
    addEventListener(name, fn) { this.listeners[name] = fn; },
    setAttribute(key, value) { this.attrs[key] = value; },
    removeAttribute(key) { delete this.attrs[key]; },
    setCustomValidity(message) { this.error = message; },
    appendChild(child) { this.children.push(child); },
    replaceChildren() { this.children = []; },
    getBoundingClientRect() { return { left: 10, top: 100, bottom: 145, width: 400 }; },
    scrollIntoView() {}, focus() {}, remove() { this.removed = true; },
    insertAdjacentElement(_, el) { this.next = el; },
  };
}
function setup(disabled = false, name = 'วัตถุประสงค์', allowNew = false) {
  const select = Object.assign(element(), {
    id: 'space-purpose', dataset: { spaceCombobox: name }, required: true, selectedIndex: 1, className: 'test',
    options: [{ value: '', textContent: '-- เลือก --' }, { value: 'old', textContent: 'old (ค่าเดิม)' },
      { value: 'food', textContent: 'อาหารหลัก' }, { value: 'ยกเลิก', textContent: 'ยกเลิก' }],
    matches: () => disabled,
    hasAttribute: attr => allowNew && attr === 'data-space-combobox-allow-new',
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
const free = setup(false, 'ประเภทธุรกิจ', true);
free.input.value = ' ร้านใหม่ ';
free.input.listeners.input();
const created = free.select.children[0];
assert.equal(created.value, 'ร้านใหม่');
assert.equal(free.select.value, 'ร้านใหม่');
assert.equal(free.input.error, '');
const hint = free.input.next;
assert.ok(hint.children[0].textContent.includes('ร้านใหม่'));
assert.equal(hint.children.length, 1);  // ไม่มีค่าใกล้เคียง
assert.ok(free.list.children[0].textContent.includes('ค่าใหม่'));
// ค่าใหม่ที่มีค่าเดิมอยู่ข้างใน เสนอค่าเดิมให้กดเลือกแทน
free.input.value = 'ตู้  food';
free.input.listeners.input();
assert.equal(free.select.value, 'ตู้ food');
const similarRow = hint.children[1];
const similarButton = similarRow.children[1];
assert.equal(similarButton.textContent, 'food');
assert.equal(similarButton.type, 'button');
similarButton.listeners.click();
assert.equal(free.select.value, 'food');
assert.equal(hint.children.length, 0);
// ต่างแค่ตัวพิมพ์เล็กใหญ่หรือช่องว่าง ใช้ค่าเดิม ไม่สร้างค่าใหม่
free.input.value = '  FOOD ';
free.input.listeners.input();
assert.equal(free.select.value, 'food');
free.input.value = 'อาหารหลัก';
free.input.listeners.input();
assert.equal(free.select.value, 'food');
assert.equal(created.removed, true);
assert.equal(hint.children.length, 0);
console.log('Objective/business combobox, allow-new, similar-value search, keyboard, selection, invalid and readonly passed');
