// Combobox ค้นหาได้สำหรับ Master ที่มีรายการยาวในหน้ารายละเอียดพื้นที่ (วัตถุประสงค์, ประเภทธุรกิจ)
// ใช้: <select data-space-combobox="ชื่อช่อง"> โดย select เดิมเป็นตัวส่งค่าและ fallback
// เพิ่ม data-space-combobox-allow-new เพื่อให้พิมพ์ค่าที่ไม่อยู่ในรายการได้ (เพิ่ม option ใหม่ใน select จริง)
// Dashboard จัดกลุ่มตามข้อความตรง ๆ จึงจับคู่โดยไม่สนตัวพิมพ์/ช่องว่างซ้ำ และเสนอค่าเดิมที่ใกล้เคียงก่อนใช้ค่าใหม่
(() => {
  const normalize = text => String(text || '').replace(/\s+/g, ' ').trim();
  const sameKey = text => normalize(text).toLocaleLowerCase();
  const looseKey = text => sameKey(text).replace(/ /g, '');
  // ค่าเดิมที่ใกล้เคียง: คำหนึ่งอยู่ในอีกคำ (เช่น "ตู้ Vending Machine" กับ "Vending Machine")
  const isSimilar = (typed, existing) => {
    const a = looseKey(typed);
    const b = looseKey(existing);
    if (!a || !b || a === b) return a === b && a !== '';
    return Math.min(a.length, b.length) >= 2 && (a.includes(b) || b.includes(a));
  };
  document.querySelectorAll('select[data-space-combobox]').forEach(setup);
  function setup(select) {
    const name = select.dataset.spaceCombobox || 'วัตถุประสงค์';
    const allowNew = select.hasAttribute('data-space-combobox-allow-new');
    const input = document.createElement('input');
    input.type = 'text';
    input.id = `${select.id}-search`;
    input.className = select.className;
    input.placeholder = `ค้นหาและเลือก${name}`;
    input.autocomplete = 'off';
    input.maxLength = 255;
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
    let newOption = null;
    const hint = document.createElement('div');
    hint.id = `${select.id}-new-hint`;
    hint.className = 'mt-1.5 hidden text-xs text-amber-700';
    hint.setAttribute('aria-live', 'polite');
    // choose ถูกประกาศด้านล่าง ปุ่มเรียกตอนคลิกเท่านั้นจึงอ้างถึงได้
    const setHint = (text, similar = []) => {
      hint.replaceChildren();
      hint.classList.toggle('hidden', !text);
      if (!text) return;
      const message = document.createElement('p');
      message.textContent = text;
      hint.appendChild(message);
      if (!similar.length) return;
      const row = document.createElement('p');
      row.className = 'mt-1 flex flex-wrap items-center gap-1.5';
      const label = document.createElement('span');
      label.textContent = 'มีค่าใกล้เคียง เลือกแทนได้:';
      row.appendChild(label);
      similar.forEach(option => {
        const button = document.createElement('button');
        button.type = 'button';
        button.className = 'rounded-full border border-brand-100 bg-brand-50 px-2 py-0.5 font-medium text-brand-700 hover:bg-brand-100 focus:outline-none focus-visible:ring-2 focus-visible:ring-brand-100';
        button.textContent = option.value;
        button.setAttribute('aria-label', `ใช้ค่า ${option.value}`);
        button.addEventListener('mousedown', event => event.preventDefault());
        button.addEventListener('click', () => choose(option));
        row.appendChild(button);
      });
      hint.appendChild(row);
    };
    const clearNew = () => {
      if (newOption) newOption.remove();
      newOption = null;
      setHint('');
    };
    // ค่าใหม่ที่พิมพ์เองถูกส่งผ่าน option เดียวใน select จริง เพื่อให้ฟอร์มยังส่งค่าได้ตามปกติ
    const useNew = text => {
      if (!newOption) {
        newOption = document.createElement('option');
        newOption.dataset.new = 'true';
        select.appendChild(newOption);
      }
      newOption.value = text;
      newOption.textContent = text;
      select.value = text;
      const similar = options.filter(option => isSimilar(text, option.value)).slice(0, 3);
      setHint(`ค่าใหม่ “${text}” ยังไม่เคยใช้ ตรวจคำให้ถูกก่อนบันทึก`, similar);
    };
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
      clearNew();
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
        empty.textContent = allowNew && query.trim()
          ? `ยังไม่มีในรายการ · จะบันทึก “${query.trim()}” เป็นค่าใหม่`
          : `ไม่พบ${name}ที่ค้นหา`;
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
      const text = normalize(input.value);
      // ตรงกับค่าเดิมแม้ต่างแค่ตัวพิมพ์เล็กใหญ่หรือช่องว่าง ให้ใช้ค่าเดิมเพื่อไม่ให้เกิดกลุ่มซ้ำ
      const exact = options.find(option => sameKey(option.value) === sameKey(text)
        || option.textContent.trim() === input.value.trim());
      if (exact || !text || !allowNew) {
        clearNew();
        select.value = exact ? exact.value : '';
      } else {
        useNew(text);
      }
      select.dispatchEvent(new Event('change', { bubbles: true }));
      input.setCustomValidity(exact || !text || allowNew ? '' : `กรุณาเลือก${name}จากรายการ`);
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
    input.insertAdjacentElement('afterend', hint);
    document.body.appendChild(list);
    const label = document.querySelector(`label[for="${select.id}"]`);
    if (label) label.htmlFor = input.id;
    sync();
    select.hidden = true;
  }
})();
