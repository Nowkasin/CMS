// Combobox ค้นหาได้สำหรับ Master ที่มีรายการยาวในหน้ารายละเอียดพื้นที่ (วัตถุประสงค์, ประเภทธุรกิจ)
// ใช้: <select data-space-combobox="ชื่อช่อง"> โดย select เดิมเป็นตัวส่งค่าและ fallback
(() => {
  document.querySelectorAll('select[data-space-combobox]').forEach(setup);
  function setup(select) {
    const name = select.dataset.spaceCombobox || 'วัตถุประสงค์';
    const input = document.createElement('input');
    input.type = 'text';
    input.id = `${select.id}-search`;
    input.className = select.className;
    input.placeholder = `ค้นหาและเลือก${name}`;
    input.autocomplete = 'off';
    input.required = select.required;
    input.disabled = select.matches(':disabled');
    input.setAttribute('role', 'combobox');
    input.setAttribute('aria-label', name);
    input.setAttribute('aria-autocomplete', 'list');
    input.setAttribute('aria-expanded', 'false');
    const list = document.createElement('ul');
    list.id = `${select.id}-options`;
    list.setAttribute('role', 'listbox');
    list.setAttribute('aria-label', `ตัวเลือก${name}`);
    list.className = 'fixed hidden overflow-y-auto rounded-lg border border-gray-200 bg-white py-1 text-sm text-gray-700 shadow-lg';
    list.style.zIndex = '1000';
    input.setAttribute('aria-controls', list.id);
    const options = Array.from(select.options).filter(option => option.value && !option.disabled);
    let matches = [];
    let active = -1;
    let opened = false;
    const close = () => {
      opened = false;
      list.classList.add('hidden');
      input.setAttribute('aria-expanded', 'false');
      input.removeAttribute('aria-activedescendant');
    };
    const position = () => {
      if (!opened) return;
      const rect = input.getBoundingClientRect();
      const below = window.innerHeight - rect.bottom - 12;
      const height = Math.max(80, Math.min(280, below >= 160 ? below : rect.top - 12));
      list.style.left = `${rect.left}px`;
      list.style.width = `${rect.width}px`;
      list.style.maxHeight = `${height}px`;
      list.style.top = `${below >= 160 ? rect.bottom + 4 : Math.max(4, rect.top - Math.min(list.scrollHeight, height) - 4)}px`;
    };
    const sync = () => {
      const option = select.options[select.selectedIndex];
      input.value = option && option.value ? option.textContent.trim() : '';
      input.setCustomValidity('');
    };
    const choose = option => {
      select.value = option.value;
      select.dispatchEvent(new Event('change', { bubbles: true }));
      sync();
      close();
      input.focus();
    };
    const highlight = index => {
      active = index;
      Array.from(list.children).forEach((row, i) => {
        row.classList.toggle('bg-brand-50', i === index);
        row.setAttribute('aria-selected', i === index ? 'true' : 'false');
      });
      if (index >= 0) {
        const row = list.children[index];
        input.setAttribute('aria-activedescendant', row.id);
        row.scrollIntoView({ block: 'nearest' });
      }
    };
    const show = (query = '') => {
      if (input.disabled) return;
      matches = options.filter(option => option.textContent.toLocaleLowerCase().includes(query.trim().toLocaleLowerCase()));
      list.replaceChildren();
      active = -1;
      input.removeAttribute('aria-activedescendant');
      matches.forEach((option, index) => {
        const row = document.createElement('li');
        row.id = `${list.id}-${index}`;
        row.setAttribute('role', 'option');
        row.setAttribute('aria-selected', 'false');
        row.className = 'cursor-pointer whitespace-normal px-3 py-2.5 hover:bg-brand-50';
        row.textContent = option.textContent;
        row.addEventListener('mousedown', event => event.preventDefault());
        row.addEventListener('click', () => choose(option));
        list.appendChild(row);
      });
      if (!matches.length) {
        const empty = document.createElement('li');
        empty.className = 'px-3 py-2.5 text-gray-500';
        empty.setAttribute('role', 'presentation');
        empty.textContent = `ไม่พบ${name}ที่ค้นหา`;
        list.appendChild(empty);
      }
      opened = true;
      list.classList.remove('hidden');
      input.setAttribute('aria-expanded', 'true');
      position();
    };
    input.addEventListener('focus', () => show());
    input.addEventListener('click', () => { if (!opened) show(); });
    input.addEventListener('input', () => {
      const exact = options.find(option => option.textContent.trim() === input.value.trim());
      select.value = exact ? exact.value : '';
      select.dispatchEvent(new Event('change', { bubbles: true }));
      input.setCustomValidity(exact || !input.value ? '' : `กรุณาเลือก${name}จากรายการ`);
      show(input.value);
    });
    input.addEventListener('keydown', event => {
      if (event.key === 'Escape') { close(); event.preventDefault(); }
      if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
        event.preventDefault();
        if (!opened) show(input.value);
        if (matches.length) highlight((active + (event.key === 'ArrowDown' ? 1 : -1) + matches.length) % matches.length);
      }
      if (event.key === 'Enter' && opened && active >= 0) {
        event.preventDefault();
        choose(matches[active]);
      }
    });
    input.addEventListener('blur', close);
    select.addEventListener('invalid', event => { event.preventDefault(); input.focus(); });
    window.addEventListener('resize', position);
    window.addEventListener('scroll', position, true);
    select.insertAdjacentElement('afterend', input);
    document.body.appendChild(list);
    const label = document.querySelector(`label[for="${select.id}"]`);
    if (label) label.htmlFor = input.id;
    sync();
    select.hidden = true;
  }
})();
