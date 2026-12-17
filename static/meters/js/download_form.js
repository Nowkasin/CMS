// หน้า download_form.html
//  1) รอบบิล: บนมือถือพับแถบ 12 เดือน/ปีไว้ กดชื่อรอบบิลเพื่อเปิด (ไม่มี JS = เปิดค้างไว้)
//  2) ค้นหา #rowSearch + ตัวกรอง [data-row-filter] ซ่อนแถวในเครื่อง ไม่โหลดหน้าใหม่
//     ตัวเลขบนปุ่มกรองนับตามคำค้นปัจจุบัน และจำค่าไว้ใน URL (?q=&f=) ลิงก์เปลี่ยนเดือน
//     [data-keep-query] และฟอร์มเลือกปีจึงพาค่าไปด้วย -- ส่วนแถวที่ติ๊กไม่พาไป (คนละรอบบิล)
//  3) คลิกที่ไหนในแถวก็ติ๊กได้ + "เลือกทั้งหมด" เลือกเฉพาะแถวที่กำลังแสดง
//     แถวที่ติ๊กไว้แล้วถูกซ่อนด้วยตัวกรองยังถูกส่งไปด้วย -- แถบล่างนับรวมให้เห็นเสมอ
//  4) แถบล่างนับรายการ/ยอดที่เลือก และปิดปุ่ม #downloadBtn เมื่อยังไม่ได้เลือก
//     (server ตรวจซ้ำเองใน views/download.py -- ปิดปุ่มเพื่อไม่ให้ต้องรอ server ตอบว่าผิด)
(function () {
  const params = new URLSearchParams(window.location.search);
  const FILTERS = ['all', 'complete', 'incomplete', 'grace', 'selected'];

  // ---------- 1) รอบบิลบนมือถือ ----------
  const picker = document.getElementById('periodPicker');
  const toggle = document.getElementById('periodToggle');
  if (picker && toggle) {
    const setOpen = (open) => {
      picker.classList.toggle('max-sm:hidden', !open);
      toggle.setAttribute('aria-expanded', open ? 'true' : 'false');
    };
    setOpen(false);
    toggle.addEventListener('click', () => setOpen(toggle.getAttribute('aria-expanded') !== 'true'));
  }

  // ---------- 2) คำค้น/ตัวกรอง ที่ต้องพาไปเมื่อเปลี่ยนเดือน ----------
  const keepQ = document.getElementById('keepQ');
  const keepF = document.getElementById('keepF');
  function persist(q, f) {
    document.querySelectorAll('a[data-keep-query]').forEach((a) => {
      const url = new URL(a.getAttribute('href'), window.location.href);
      url.searchParams.delete('q');
      url.searchParams.delete('f');
      if (q) url.searchParams.set('q', q);
      if (f && f !== 'all' && f !== 'selected') url.searchParams.set('f', f);
      a.setAttribute('href', url.search);
    });
    if (keepQ) { keepQ.value = q; keepQ.disabled = !q; }
    if (keepF) { keepF.value = f; keepF.disabled = !f || f === 'all' || f === 'selected'; }
    const here = new URL(window.location.href);
    here.searchParams.delete('q');
    here.searchParams.delete('f');
    if (q) here.searchParams.set('q', q);
    if (f && f !== 'all' && f !== 'selected') here.searchParams.set('f', f);
    try { window.history.replaceState(null, '', here.pathname + here.search); } catch (e) { /* ไม่สำคัญ */ }
  }

  const body = document.getElementById('rowsBody');
  if (!body) {
    persist(params.get('q') || '', params.get('f') || '');
    return;
  }

  const selectAll = document.getElementById('selectAllRows');
  const selectAllScope = document.getElementById('selectAllScope');
  const visibleCountEl = document.getElementById('visibleCount');
  const emptyEl = document.getElementById('rowsEmpty');
  const summaryEl = document.getElementById('selectionSummary');
  const shortEl = document.getElementById('selectionShort');
  const downloadBtn = document.getElementById('downloadBtn');
  const btnLabel = document.getElementById('downloadBtnLabel');
  const searchInput = document.getElementById('rowSearch');
  const clearBtn = document.getElementById('rowSearchClear');
  const filterButtons = Array.from(document.querySelectorAll('[data-row-filter]'));
  const rows = Array.from(body.querySelectorAll('tr.row-clickable'));
  // แถวที่เลือก: แถบสีแบรนด์ด้านซ้าย + พื้นจาง (ไม่ทาเขียวทั้งการ์ด เลือกหลายแถวติดกันจะแยกไม่ออก)
  const SELECTED = ['bg-brand-50/60', 'shadow-[inset_3px_0_0_theme(colors.brand.500)]'];

  const money = (n) => n.toLocaleString('th-TH', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const amt = (v) => {
    const n = parseFloat(v);
    return Number.isFinite(n) ? n : null;
  };
  const check = (row) => row.querySelector('.row-check');
  const isVisible = (row) => row.style.display !== 'none';

  let filter = FILTERS.includes(params.get('f')) ? params.get('f') : 'all';
  if (filter === 'grace' && !filterButtons.some((b) => b.dataset.rowFilter === 'grace')) filter = 'all';
  if (searchInput && params.get('q')) searchInput.value = params.get('q');

  const query = () => (searchInput ? searchInput.value : '').trim().toLowerCase();

  function passes(row, key) {
    if (key === 'complete') return row.dataset.status === 'complete';
    if (key === 'incomplete') return row.dataset.status === 'incomplete';
    if (key === 'grace') return row.dataset.grace === '1';
    if (key === 'selected') return check(row).checked;
    return true;
  }
  const matchesQuery = (row, q) => !q || (row.dataset.search || '').includes(q);

  function updateCounts() {
    const q = query();
    filterButtons.forEach((btn) => {
      const key = btn.dataset.rowFilter;
      const el = btn.querySelector('[data-count]');
      if (el) el.textContent = rows.filter((r) => matchesQuery(r, q) && passes(r, key)).length;
    });
  }

  function updateSummary() {
    let count = 0;
    let water = 0;
    let electric = 0;
    let incomplete = 0;
    let total = 0;
    rows.forEach((row) => {
      if (!check(row).checked) return;
      count += 1;
      if (row.dataset.status === 'incomplete') incomplete += 1;
      const w = amt(row.dataset.waterAmt);
      const e = amt(row.dataset.electricAmt);
      if (w !== null) { water += 1; total += w; }
      if (e !== null) { electric += 1; total += e; }
    });
    const totalText = money(Math.round(total * 100) / 100) + ' บาท';

    downloadBtn.disabled = count === 0;
    // มือถือปุ่มเขียนแค่ "ดาวน์โหลด" (จำนวนอยู่ในข้อความซ้ายมือแล้ว) จอใหญ่บอกจำนวนบนปุ่ม
    if (btnLabel) btnLabel.textContent = count ? 'ดาวน์โหลด ' + count + ' รายการ' : 'ดาวน์โหลด Excel ที่เลือก';
    [summaryEl, shortEl].forEach((el) => {
      if (!el) return;
      el.classList.toggle('text-amber-800', incomplete > 0);
    });
    if (!count) {
      if (shortEl) shortEl.textContent = 'ยังไม่ได้เลือก';
      if (summaryEl) summaryEl.textContent = 'ยังไม่ได้เลือก ติ๊กรายการที่ต้องการก่อนดาวน์โหลด';
      return;
    }
    if (shortEl) shortEl.textContent = count + ' รายการ · ' + totalText;
    if (summaryEl) {
      const parts = ['เลือก ' + count + ' จาก ' + rows.length, 'ยอดน้ำ ' + water + ' · ยอดไฟ ' + electric, 'รวม ' + totalText];
      if (incomplete) parts.push(incomplete + ' รายการข้อมูลยังไม่ครบ');
      summaryEl.textContent = parts.join(' · ');
    }
  }

  function syncSelectAll() {
    if (!selectAll) return;
    const visible = rows.filter(isVisible);
    const checked = visible.filter((r) => check(r).checked).length;
    selectAll.disabled = visible.length === 0;
    selectAll.checked = visible.length > 0 && checked === visible.length;
    selectAll.indeterminate = checked > 0 && checked < visible.length;
  }

  function syncRow(row) {
    const on = check(row).checked;
    SELECTED.forEach((c) => row.classList.toggle(c, on));
  }

  function applyFilter() {
    const q = query();
    let shown = 0;
    rows.forEach((row) => {
      const ok = matchesQuery(row, q) && passes(row, filter);
      row.style.display = ok ? '' : 'none';
      if (ok) shown += 1;
    });
    const narrowed = shown !== rows.length;
    if (emptyEl) emptyEl.classList.toggle('hidden', shown > 0);
    if (selectAllScope) selectAllScope.textContent = narrowed ? ' ที่แสดง (' + shown + ')' : '';
    if (visibleCountEl) visibleCountEl.textContent = narrowed ? 'แสดง ' + shown + ' จาก ' + rows.length : rows.length + ' รายการ';
    if (clearBtn) {
      clearBtn.classList.toggle('hidden', !q);
      clearBtn.classList.toggle('flex', !!q);
    }
    filterButtons.forEach((b) => b.setAttribute('aria-pressed', b.dataset.rowFilter === filter ? 'true' : 'false'));
    updateCounts();
    syncSelectAll();
    persist(searchInput ? searchInput.value.trim() : '', filter);
  }

  rows.forEach((row) => {
    const cb = check(row);
    syncRow(row);
    // คลิกที่ไหนในแถวก็ toggle ได้ (ยกเว้นคลิกที่ checkbox เอง กันติ๊กซ้อนสองรอบ)
    row.addEventListener('click', (e) => {
      if (e.target === cb) return;
      cb.checked = !cb.checked;
      cb.dispatchEvent(new Event('change'));
    });
    // ไม่กรองใหม่ทันทีตอนติ๊ก -- อยู่ในตัวกรอง "เลือกแล้ว" แล้วเอาติ๊กออก แถวจะไม่หายไปใต้นิ้ว
    cb.addEventListener('change', () => {
      syncRow(row);
      syncSelectAll();
      updateCounts();
      updateSummary();
    });
  });

  if (selectAll) {
    selectAll.addEventListener('change', () => {
      rows.filter(isVisible).forEach((row) => {
        check(row).checked = selectAll.checked;
        syncRow(row);
      });
      syncSelectAll();
      updateCounts();
      updateSummary();
    });
  }

  if (searchInput) {
    searchInput.addEventListener('input', applyFilter);
    searchInput.addEventListener('keydown', (e) => {
      if (e.key === 'Enter') e.preventDefault();
      if (e.key === 'Escape' && searchInput.value) {
        searchInput.value = '';
        applyFilter();
      }
    });
  }
  if (clearBtn && searchInput) {
    clearBtn.addEventListener('click', () => {
      searchInput.value = '';
      applyFilter();
      searchInput.focus();
    });
  }
  filterButtons.forEach((btn) => {
    btn.addEventListener('click', () => {
      filter = btn.dataset.rowFilter;
      applyFilter();
    });
  });

  applyFilter();
  updateSummary();
})();
