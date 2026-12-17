const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const source = fs.readFileSync(path.resolve(__dirname, '../../../static/meters/js/space_comparison.js'), 'utf8');
function element() {
  return {
    listeners: {}, style: {}, children: [],
    addEventListener(event, fn) { this.listeners[event] = fn; },
    replaceChildren(...nodes) { this.children = nodes; },
  };
}
function setup(supported = true) {
  const close = element(), dialog = element(), title = {}, name = {}, content = element();
  let opened = 0, closed = 0;
  if (supported) dialog.showModal = () => { opened += 1; };
  dialog.close = () => { closed += 1; dialog.listeners.close(); };
  dialog.querySelectorAll = () => [close];
  dialog.getBoundingClientRect = () => ({ left: 10, right: 100, top: 10, bottom: 100 });
  const buttons = ['A1', 'A2'].map(code => {
    const fields = { cloneNode: () => ({ code }) };
    const fallback = { hidden: false, querySelector: () => fields };
    const button = Object.assign(element(), {
      dataset: { code, name: '<script>untrusted</script>' },
      parentElement: { querySelector: () => fallback },
      classList: { remove(value) { button.visible = value === 'hidden'; } },
      focus(options) { button.focusOptions = options; },
      fallback,
    });
    return button;
  });
  const elements = {
    'comparison-dialog': dialog, 'comparison-dialog-title': title,
    'comparison-dialog-name': name, 'comparison-dialog-content': content,
  };
  const document = { body: { style: { overflow: 'auto' } }, getElementById: key => elements[key], querySelectorAll: () => buttons };
  vm.runInNewContext(source, { document });
  return { dialog, title, name, content, buttons, close, document, counts: () => ({ opened, closed }) };
}
const page = setup();
assert.equal(page.buttons[0].fallback.hidden, true);
assert.equal(page.buttons[0].visible, true);
page.buttons[0].listeners.click();
assert.equal(page.title.textContent, 'การเปลี่ยนแปลงพื้นที่ A1');
assert.equal(page.name.textContent, '<script>untrusted</script>');
assert.equal(page.content.children[0].code, 'A1');
assert.equal(page.document.body.style.overflow, 'hidden');
page.close.listeners.click();
assert.equal(page.document.body.style.overflow, 'auto');
assert.equal(page.buttons[0].focusOptions.preventScroll, true);
assert.equal(page.content.children.length, 0);
page.buttons[1].listeners.click();
assert.equal(page.content.children[0].code, 'A2');
page.dialog.listeners.click({ target: page.dialog, clientX: 50, clientY: 50 });
assert.equal(page.counts().closed, 1);
page.dialog.listeners.click({ target: page.dialog, clientX: 0, clientY: 0 });
assert.equal(page.counts().closed, 2);
assert.equal(page.buttons[1].focusOptions.preventScroll, true);
const fallback = setup(false);
assert.equal(fallback.buttons[0].fallback.hidden, false);
assert.equal(fallback.buttons[0].visible, undefined);
console.log('Comparison modal content, close, focus, backdrop and unsupported fallback passed');
