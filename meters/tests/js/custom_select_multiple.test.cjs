const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

function element(tagName = 'DIV') {
  const classes = new Set();
  return {
    tagName, attrs: {}, children: [], listeners: {}, style: {}, dataset: {}, textContent: '', innerHTML: '',
    classList: {
      add: (...names) => names.forEach((n) => classes.add(n)),
      remove: (...names) => names.forEach((n) => classes.delete(n)),
      toggle: (n, on) => (on ? classes.add(n) : classes.delete(n)),
      contains: (n) => classes.has(n),
    },
    addEventListener(name, fn) { this.listeners[name] = fn; },
    setAttribute(key, value) { this.attrs[key] = String(value); },
    removeAttribute(key) { delete this.attrs[key]; },
    appendChild(child) { this.children.push(child); return child; },
    insertBefore(child) { this.children.push(child); },
    contains(target) { return target === this || this.children.some((c) => c.contains && c.contains(target)); },
    getBoundingClientRect() { return { left: 10, top: 100, bottom: 145, width: 300 }; },
    focus() { focused = this; },
    get offsetHeight() { return 200; },
  };
}

let focused = null;

function option(value, text, selected = false) {
  return { tagName: 'OPTION', value, textContent: text, selected, disabled: false, hidden: false };
}

function setup(multiple) {
  const options = multiple
    ? [option('value:ชลประทาน', 'ชลประทาน'), option('value:องครักษ์', 'องครักษ์', true), option('missing', 'ไม่ระบุ')]
    : [option('', 'ทั้งหมด', true), option('value:ชลประทาน', 'ชลประทาน')];
  const select = Object.assign(element('SELECT'), {
    id: 'filter-location', multiple, disabled: false, options, children: options,
    dataset: { customSelectLabel: 'สถานที่ตั้ง', ...(multiple ? { customSelectEmpty: 'ทั้งหมด' } : {}) },
    changes: 0,
    dispatchEvent() { this.changes += 1; },
  });
  // Object.assign คัดลอกเฉพาะค่าของ getter จึงต้องกำหนด accessor แยก
  Object.defineProperties(select, {
    selectedOptions: { get: () => options.filter((o) => o.selected) },
    selectedIndex: { get: () => options.findIndex((o) => o.selected) },
    value: { set: (v) => options.forEach((o) => { o.selected = o.value === v; }) },
  });
  select.parentNode = element();
  const body = element('BODY');
  const document = {
    body,
    documentElement: { clientWidth: 1024, clientHeight: 800 },
    querySelectorAll: (q) => (q.startsWith('select') ? [select] : []),
    createElement: (tag) => element(tag.toUpperCase()),
    createElementNS: () => element('SVG'),
    addEventListener() {},
  };
  vm.runInNewContext(fs.readFileSync(path.resolve(__dirname, '../../../static/meters/js/custom_select.js'), 'utf8'), {
    document, window: { addEventListener() {} }, Event: class {}, MutationObserver: class { observe() {} },
  });
  const wrapper = select.parentNode.children[0];
  return { select, options, button: wrapper.children[0], list: body.children[0] };
}

// เลือกหลายค่า: แถวแรกคือ "ทั้งหมด" ตามด้วยทุก option พร้อม checkbox
const multi = setup(true);
assert.equal(multi.list.attrs['aria-multiselectable'], 'true');
assert.equal(multi.list.children.length, 4);
assert.equal(multi.list.children[0].children[1].textContent, 'ทั้งหมด');
assert.equal(multi.button.children[0].textContent, 'องครักษ์');
assert.equal(multi.list.children[2].attrs['aria-selected'], 'true');
assert.match(multi.list.children[2].children[0].innerHTML, /svg/);

// คลิกเพิ่มอีกค่า: รายการยังเปิดอยู่ ปุ่มสรุปจำนวน และส่ง change
multi.button.listeners.click();
multi.list.children[1].listeners.click();
assert.equal(multi.options[0].selected, true);
assert.equal(multi.options[1].selected, true);
assert.equal(multi.button.children[0].textContent, 'เลือก 2 รายการ');
assert.equal(multi.button.attrs['aria-expanded'], 'true');
assert.equal(multi.select.changes, 1);

// คลิกซ้ำเพื่อยกเลิกค่า
multi.list.children[2].listeners.click();
assert.equal(multi.options[1].selected, false);
assert.equal(multi.button.children[0].textContent, 'ชลประทาน');

// แป้นพิมพ์: Space สลับค่าที่ focus อยู่
multi.list.listeners.keydown({ key: ' ', target: { closest: () => multi.list.children[3] }, preventDefault() {} });
assert.equal(multi.options[2].selected, true);

// "ทั้งหมด" ล้างทุกค่า
multi.list.children[0].listeners.click();
assert.equal(multi.select.selectedOptions.length, 0);
assert.equal(multi.button.children[0].textContent, 'ทั้งหมด');
assert.equal(multi.list.children[0].attrs['aria-selected'], 'true');
assert.equal(multi.list.children[1].children[0].innerHTML, '');

// select เดี่ยวยังทำงานแบบเดิม: เลือกแล้วปิด ไม่มี checkbox
const single = setup(false);
assert.equal(single.list.attrs['aria-multiselectable'], undefined);
assert.equal(single.list.children.length, 2);
assert.equal(single.list.children[1].textContent, 'ชลประทาน');
single.button.listeners.click();
single.list.children[1].listeners.click();
assert.equal(single.options[1].selected, true);
assert.equal(single.options[0].selected, false);
assert.equal(single.button.attrs['aria-expanded'], 'false');

console.log('Custom select multiple checkbox mode and single mode passed');
