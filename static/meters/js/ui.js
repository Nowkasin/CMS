// static/meters/js/ui.js -- ลูกเล่น/ตัวช่วยหน้าจอที่ใช้ร่วมกันทุกหน้า (โหลดจาก base.html)
//
// ทุกอย่างเป็น progressive enhancement: ข้อมูลจริงอยู่ใน HTML ตั้งแต่แรก ถ้า JS ไม่ทำงาน
// หน้ายังใช้งานได้ครบ แค่ไม่มีลูกเล่น -- เปิดใช้ด้วย data-attribute บน element:
//
//   data-count-up            ตัวเลขนับขึ้นจาก 0 ตอนเปิดหน้า (การ์ดสถิติ)
//   data-copy="ข้อความ"       ปุ่มคัดลอกลงคลิปบอร์ด + แจ้งเตือนมุมจอ
//   data-relative-time       <time datetime="ISO"> แสดงเป็น "5 นาทีที่แล้ว" (เวลาเต็มอยู่ใน title)
//                            ถ้ามี [data-relative-full] เป็นพี่น้องถัดไปจะถูกแสดงออกมา
//   data-thai-date-for="id"  ป้ายวันที่ พ.ศ. ใต้ <input type="date"> หรือ datetime-local (เบราว์เซอร์แสดงตามภาษาเครื่อง)
//   data-duration-from/-to="id"  ป้ายระยะเวลาระหว่างช่อง datetime-local สองช่อง ("ปิดระบบประมาณ 4 ชั่วโมง")
//   data-date-range="N|month" ปุ่มช่วงลัด -- ตั้ง date_from/date_to ในฟอร์มเดียวกันแล้วส่ง
//
// และทำให้ทุกหน้าอัตโนมัติ:
//   - กด "/" เพื่อไปที่ช่องค้นหาแรกของหน้า (ยกเว้นขณะพิมพ์อยู่ในช่องอื่น)
//   - แถบโหลดด้านบนจอ + ป้าย "กำลังโหลดข้อมูล…" เมื่อโหลดนาน (ดูหัวข้อ loading indicators)
//   - ปุ่มที่ส่งฟอร์มขึ้นวงหมุนและกันกดส่งซ้ำ ทั้ง GET และ POST
//
// เคารพ prefers-reduced-motion -- ผู้ใช้ที่ปิดภาพเคลื่อนไหวจะเห็นค่าสุดท้ายทันที
(function () {
  'use strict';

  var THAI_MONTHS = ['มกราคม', 'กุมภาพันธ์', 'มีนาคม', 'เมษายน', 'พฤษภาคม', 'มิถุนายน',
    'กรกฎาคม', 'สิงหาคม', 'กันยายน', 'ตุลาคม', 'พฤศจิกายน', 'ธันวาคม'];
  var reduceMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  // ---------------------------------------------------------------- toast
  var toastBox = null;
  function toast(message, tone) {
    if (!toastBox) {
      toastBox = document.createElement('div');
      toastBox.className = 'pointer-events-none fixed bottom-4 right-4 z-[60] flex flex-col items-end gap-2';
      toastBox.setAttribute('role', 'status');
      toastBox.setAttribute('aria-live', 'polite');
      document.body.appendChild(toastBox);
    }
    var item = document.createElement('div');
    item.className = 'pointer-events-auto rounded-lg px-4 py-2.5 text-sm font-medium text-white shadow-lg ' +
      'transition duration-300 translate-y-2 opacity-0 ' +
      (tone === 'error' ? 'bg-red-600' : 'bg-gray-900');
    item.textContent = message;
    toastBox.appendChild(item);
    requestAnimationFrame(function () { item.classList.remove('translate-y-2', 'opacity-0'); });
    setTimeout(function () {
      item.classList.add('opacity-0');
      setTimeout(function () { item.remove(); }, 300);
    }, 2200);
  }
  window.cmsToast = toast;

  // ---------------------------------------------------------------- count-up
  function countUp(el) {
    var target = parseInt((el.textContent || '').replace(/[^\d-]/g, ''), 10);
    if (isNaN(target) || target <= 0 || reduceMotion) return;
    var start = null;
    var duration = Math.min(900, 300 + target * 15);
    el.textContent = '0';
    function step(ts) {
      if (start === null) start = ts;
      var t = Math.min(1, (ts - start) / duration);
      var eased = 1 - Math.pow(1 - t, 3);
      el.textContent = Math.round(target * eased).toLocaleString('th-TH');
      if (t < 1) requestAnimationFrame(step);
    }
    requestAnimationFrame(step);
  }

  // ---------------------------------------------------------------- copy
  function copyText(text) {
    // Clipboard API ใช้ได้เฉพาะ https/localhost และเบราว์เซอร์อาจปฏิเสธสิทธิ์ -- ล้มเมื่อไหร่
    // สำรองด้วย textarea + execCommand (ใช้ได้กับ http ภายในองค์กร)
    if (navigator.clipboard && window.isSecureContext) {
      return navigator.clipboard.writeText(text).catch(function () { return legacyCopy(text); });
    }
    return legacyCopy(text);
  }

  function legacyCopy(text) {
    return new Promise(function (resolve, reject) {
      var ta = document.createElement('textarea');
      ta.value = text;
      ta.setAttribute('readonly', '');
      ta.style.position = 'fixed';
      ta.style.opacity = '0';
      document.body.appendChild(ta);
      ta.select();
      try { document.execCommand('copy') ? resolve() : reject(); } catch (e) { reject(e); }
      ta.remove();
    });
  }

  document.addEventListener('click', function (e) {
    var btn = e.target.closest('[data-copy]');
    if (!btn) return;
    e.preventDefault();
    var text = btn.getAttribute('data-copy');
    copyText(text).then(
      function () { toast(text.length > 60 ? 'คัดลอกแล้ว' : 'คัดลอก "' + text + '" แล้ว'); },
      function () { toast('คัดลอกไม่สำเร็จ', 'error'); }
    );
  });

  // ---------------------------------------------------------------- แทน onclick/onchange ในแท็ก (CSP ไม่อนุญาตสคริปต์ในแท็ก)
  document.addEventListener('change', function (e) {
    if (e.target.matches('[data-autosubmit]')) e.target.form.submit();
  });
  document.addEventListener('focusin', function (e) {
    if (e.target.matches('[data-select-on-focus]')) e.target.select();
  });
  document.addEventListener('click', function (e) {
    var btn = e.target.closest('[data-confirm-click], [data-history-back], [data-start-tour]');
    if (!btn) return;
    if (btn.hasAttribute('data-confirm-click') && !window.confirm(btn.getAttribute('data-confirm-click'))) e.preventDefault();
    if (btn.hasAttribute('data-history-back')) history.back();
    if (btn.hasAttribute('data-start-tour') && window.cmsStartTour) window.cmsStartTour();
  });

  // ---------------------------------------------------------------- relative time
  function relativeLabel(date) {
    var diff = Math.round((Date.now() - date.getTime()) / 1000);
    if (diff < 0) return null;
    if (diff < 45) return 'เมื่อสักครู่';
    var min = Math.round(diff / 60);
    if (min < 60) return min + ' นาทีที่แล้ว';
    var hr = Math.round(min / 60);
    if (hr < 24) return hr + ' ชั่วโมงที่แล้ว';
    var day = Math.round(hr / 24);
    if (day === 1) return 'เมื่อวาน';
    if (day < 7) return day + ' วันที่แล้ว';
    return null;   // เก่ากว่า 1 สัปดาห์ -- แสดงวันที่เต็มตามเดิมอ่านง่ายกว่า
  }

  function refreshRelativeTimes() {
    document.querySelectorAll('time[data-relative-time]').forEach(function (el) {
      var date = new Date(el.getAttribute('datetime'));
      if (isNaN(date.getTime())) return;
      var label = relativeLabel(date);
      if (!label) return;
      el.textContent = label;
      var full = el.parentElement && el.parentElement.querySelector('[data-relative-full]');
      if (full) full.classList.remove('hidden');
    });
  }

  // ---------------------------------------------------------------- Thai date labels
  function thaiDateLabel(value) {
    var m = /^(\d{4})-(\d{2})-(\d{2})(?:T(\d{2}:\d{2}))?/.exec(value || '');
    if (!m) return '';
    return parseInt(m[3], 10) + ' ' + THAI_MONTHS[parseInt(m[2], 10) - 1] + ' ' + (parseInt(m[1], 10) + 543) +
      (m[4] ? ' เวลา ' + m[4] + ' น.' : '');
  }

  function bindThaiDateLabels() {
    document.querySelectorAll('[data-thai-date-for]').forEach(function (label) {
      var input = document.getElementById(label.getAttribute('data-thai-date-for'));
      if (!input) return;
      var sync = function () { label.textContent = thaiDateLabel(input.value); };
      input.addEventListener('change', sync);
      input.addEventListener('input', sync);
      sync();
    });
  }

  function bindDurationLabels() {
    document.querySelectorAll('[data-duration-from]').forEach(function (label) {
      var from = document.getElementById(label.getAttribute('data-duration-from'));
      var to = document.getElementById(label.getAttribute('data-duration-to'));
      if (!from || !to) return;
      var sync = function () {
        var minutes = Math.round((new Date(to.value) - new Date(from.value)) / 60000);
        label.classList.toggle('text-red-700', minutes <= 0);
        if (isNaN(minutes)) { label.textContent = ''; return; }
        if (minutes <= 0) { label.textContent = 'เวลาเปิดระบบต้องหลังเวลาเริ่ม'; return; }
        var h = Math.floor(minutes / 60), m = minutes % 60;
        label.textContent = 'ปิดระบบประมาณ ' + (h ? h + ' ชั่วโมง' : '') + (h && m ? ' ' : '') + (m ? m + ' นาที' : '');
      };
      [from, to].forEach(function (el) { el.addEventListener('input', sync); el.addEventListener('change', sync); });
      sync();
    });
  }

  function isoDate(d) {
    var mm = String(d.getMonth() + 1).padStart(2, '0');
    var dd = String(d.getDate()).padStart(2, '0');
    return d.getFullYear() + '-' + mm + '-' + dd;
  }

  document.addEventListener('click', function (e) {
    var btn = e.target.closest('[data-date-range]');
    if (!btn) return;
    var form = btn.closest('form');
    if (!form) return;
    var from = form.querySelector('[name="date_from"]');
    var to = form.querySelector('[name="date_to"]');
    if (!from || !to) return;
    var today = new Date();
    var start = new Date(today);
    var range = btn.getAttribute('data-date-range');
    if (range === 'month') {
      start = new Date(today.getFullYear(), today.getMonth(), 1);
    } else {
      start.setDate(today.getDate() - (parseInt(range, 10) || 0));
    }
    from.value = isoDate(start);
    to.value = isoDate(today);
    from.dispatchEvent(new Event('change'));
    to.dispatchEvent(new Event('change'));
    if (form.requestSubmit) { form.requestSubmit(); } else { form.submit(); }
  });

  // ---------------------------------------------------------------- "/" = focus search
  document.addEventListener('keydown', function (e) {
    if (e.key !== '/' || e.ctrlKey || e.metaKey || e.altKey) return;
    var active = document.activeElement;
    if (active && (/^(INPUT|TEXTAREA|SELECT)$/.test(active.tagName) || active.isContentEditable)) return;
    var search = document.querySelector('main input[type="search"]');
    if (!search) return;
    e.preventDefault();
    search.focus();
    search.select();
  });

  // ---------------------------------------------------------------- loading indicators
  // ข้อมูลมาจาก SQL Server/K2 บางหน้าช้าหลายวินาที -- บอกผู้ใช้ว่าระบบกำลังทำงานอยู่ และกันกดซ้ำ
  //   1) แถบบนสุดของจอ เริ่มทันทีที่เปลี่ยนหน้า/ส่งฟอร์ม
  //   2) ถ้าเกิน LOADING_DELAY ms ขึ้นหน้าจอรอโหลด "มิเตอร์จิ๋ว" กลางจอ (โหลดเร็วจะไม่เห็น ไม่กะพริบ)
  //   3) ปุ่ม submit ที่กดขึ้นวงหมุน + ข้อความ และ disabled กันส่งซ้ำ (data-busy-text เปลี่ยนข้อความได้)
  // ฟอร์ม/ลิงก์ที่ได้ไฟล์กลับมา (หน้าไม่เปลี่ยน) ใส่ data-download -- ปุ่มขึ้น "กำลังเตรียมไฟล์…" แล้วคืนเองหลัง DOWNLOAD_RESET ms
  // การเปลี่ยนหน้าด้วย form.submit() หรือ data-autosubmit ไม่ยิง event submit จึงจับด้วย beforeunload อีกชั้น
  // confirm_submit.js เรียก window.cmsBusy(form, ปุ่ม) ก่อน form.submit() หลังผู้ใช้กดยืนยัน
  var LOADING_DELAY = 350;   // ผู้ใช้ขอให้ขึ้นเร็วขึ้น (เดิม 700) 2026-12-17
  var DOWNLOAD_RESET = 6000;
  var SPINNER = '<svg class="h-4 w-4 shrink-0 animate-spin motion-reduce:animate-none" viewBox="0 0 24 24" fill="none" aria-hidden="true">' +
    '<circle cx="12" cy="12" r="9" stroke="currentColor" stroke-width="3" class="opacity-25"></circle>' +
    '<path d="M21 12a9 9 0 0 0-9-9" stroke="currentColor" stroke-width="3" stroke-linecap="round"></path></svg>';
  var bar = null, loading = false, downloading = false;

  function startProgress() {
    if (loading || downloading) return;
    loading = true;
    if (!bar) {
      bar = document.createElement('div');
      bar.setAttribute('aria-hidden', 'true');
      bar.className = 'print:hidden fixed left-0 top-0 z-[70] h-1 bg-brand-500 ' +
        (reduceMotion ? '' : 'transition-all duration-[1500ms] ease-out');
      document.body.appendChild(bar);
    }
    bar.style.opacity = '1';
    bar.style.width = reduceMotion ? '100%' : '0';
    if (!reduceMotion) requestAnimationFrame(function () { requestAnimationFrame(function () { bar.style.width = '85%'; }); });
    loaderTimer = setTimeout(showLoader, LOADING_DELAY);
  }

  // หน้าจอรอโหลด "มิเตอร์จิ๋ว" -- มาสคอตของ CMS (กล่องมิเตอร์ 3D หันขวา ใส่หมวกตามเทศกาล) วิ่งอยู่กลางวงแหวน 10 ช่องที่หมุนรอบตัว
  // (ผู้ใช้เลือกแบบ B วงแหวน 2026-12-17 แทนแถบเติมทีละช่อง -- ไม่รู้ว่าเซิร์ฟเวอร์จะตอบเมื่อไร วงหมุนจึงไม่ค้างที่ 90% แบบแถบ)
  // ตัวมาสคอตและตารางเทศกาลอยู่ใน loader_mascot.js (โหลดก่อนไฟล์นี้) -- ไม่มีไฟล์นั้นก็ยังมีการ์ดและวงแหวน แค่ไม่มีตัววิ่ง
  // พื้นหลังขาวโปร่งคลุมทั้งจอ กันคลิกซ้ำระหว่างรอ -- animation อยู่ใน tools/tailwind.input.css (.cms-loader-*, .cms-run-*)
  var loader = null, loaderTimer = null;

  // วงแหวน 10 ช่อง สีแบรนด์จางลงทีละช่องเป็นหาง ใช้ความทึบแทนการไล่สี จึงอ่านได้ทั้งโหมดกลางวัน/กลางคืน
  function ringSvg() {
    var arcs = '';
    for (var i = 0; i < 10; i++) {
      var a0 = (-90 + i * 36 + 5) * Math.PI / 180, a1 = (-90 + i * 36 + 31) * Math.PI / 180;
      arcs += '<path d="M' + (110 + 94 * Math.cos(a0)).toFixed(1) + ' ' + (110 + 94 * Math.sin(a0)).toFixed(1) +
        'A94 94 0 0 1 ' + (110 + 94 * Math.cos(a1)).toFixed(1) + ' ' + (110 + 94 * Math.sin(a1)).toFixed(1) +
        '" stroke="#0B7C78" stroke-opacity="' + Math.max(0.14, 1 - i * 0.12).toFixed(2) + '" stroke-width="12" stroke-linecap="round" fill="none"/>';
    }
    return '<svg viewBox="0 0 220 220" class="cms-loader-ring absolute inset-0 h-full w-full" aria-hidden="true" focusable="false">' + arcs + '</svg>';
  }

  function buildLoader() {
    loader = document.createElement('div');
    loader.className = 'print:hidden fixed inset-0 z-[70] hidden items-center justify-center bg-white/60 px-4';
    loader.innerHTML =
      '<div role="status" class="w-[min(22rem,100%)] rounded-2xl border border-gray-200 bg-white px-6 pb-7 pt-5 text-center shadow-xl">' +
        '<p class="text-base font-semibold text-gray-900">กำลังโหลดข้อมูล<span class="cms-loader-dots" aria-hidden="true"><span>.</span><span>.</span><span>.</span></span></p>' +
        '<p class="mt-1 text-xs text-gray-500">ระบบกำลังดึงข้อมูล อาจใช้เวลาสักครู่</p>' +
        '<div class="relative mx-auto mt-5 h-48 w-48">' + ringSvg() +
          (window.cmsLoaderMascot ?
          '<div class="cms-loader-shadow absolute left-[calc(50%-1.75rem)] top-[75%] h-2 w-14 rounded-full bg-gray-900"></div>' +
          '<div class="absolute left-1/2 top-1/2 -translate-x-[55%] -translate-y-[47%]">' +
            '<div class="cms-loader-bob">' + window.cmsLoaderMascot(new Date(), 'h-[6.5rem] w-[5.4rem]') + '</div>' +
          '</div>' : '') +
        '</div>' +
      '</div>';
    document.body.appendChild(loader);
  }

  function showLoader() {
    if (!loader) buildLoader();
    loader.classList.remove('hidden');
    loader.classList.add('flex');
  }

  function stopProgress() {
    loading = false;
    clearTimeout(loaderTimer);
    if (bar) bar.style.opacity = '0';
    if (loader) { loader.classList.add('hidden'); loader.classList.remove('flex'); }
  }

  function setBusy(btn, text) {
    if (!btn || btn.disabled || btn.tagName !== 'BUTTON') return;
    // ปุ่มที่ disabled จะไม่ส่ง name/value ไปกับฟอร์ม (เช่น name="action" value="close") -- เก็บไว้ใน hidden แทน
    if (btn.name && btn.form && !btn.form.querySelector('input[type="hidden"][data-busy-keep], input[type="hidden"][data-confirm-trigger]')) {
      var keep = document.createElement('input');
      keep.type = 'hidden';
      keep.name = btn.name;
      keep.value = btn.value || '';
      keep.setAttribute('data-busy-keep', '');
      btn.form.appendChild(keep);
    }
    btn.style.minWidth = btn.offsetWidth + 'px';   // ข้อความใหม่สั้น/ยาวกว่าเดิม ปุ่มไม่หด ไม่ดันของข้างๆ
    btn.dataset.originalHtml = btn.innerHTML;
    btn.innerHTML = '<span class="inline-flex items-center justify-center gap-2">' + SPINNER + '<span>' + text + '</span></span>';
    btn.setAttribute('aria-busy', 'true');
    btn.disabled = true;
  }

  function clearBusy(btn) {
    btn.disabled = false;
    btn.removeAttribute('aria-busy');
    btn.style.minWidth = '';
    if (btn.dataset.originalHtml) btn.innerHTML = btn.dataset.originalHtml;
  }

  function busyText(form, btn) {
    if (btn && btn.dataset.busyText) return btn.dataset.busyText;
    if (form.hasAttribute('data-download')) return 'กำลังเตรียมไฟล์…';
    return (form.getAttribute('method') || 'get').toLowerCase() === 'get' ? 'กำลังค้นหา…' : 'กำลังบันทึก…';
  }

  // ฟอร์มที่กำลังส่ง -- btn = ปุ่มที่ผู้ใช้กด (ถ้าไม่รู้ใช้ปุ่ม submit แรกของฟอร์ม)
  function busyForm(form, btn) {
    btn = btn || form.querySelector('button[type="submit"], button:not([type])');
    if (form.hasAttribute('data-download')) {
      downloading = true;
      setBusy(btn, busyText(form, btn));
      setTimeout(function () { downloading = false; if (btn && btn.getAttribute('aria-busy')) clearBusy(btn); }, DOWNLOAD_RESET);
      return;
    }
    startProgress();
    setBusy(btn, busyText(form, btn));
  }
  window.cmsBusy = busyForm;

  document.addEventListener('click', function (e) {
    var a = e.target.closest('a[href]');
    if (!a || e.defaultPrevented || e.button !== 0 || e.ctrlKey || e.metaKey || e.shiftKey) return;
    if (a.target === '_blank') return;
    var href = a.getAttribute('href');
    if (!href || href.charAt(0) === '#' || /^(mailto|tel|javascript):/i.test(href)) return;
    if (a.hasAttribute('download') || a.hasAttribute('data-download') || /\/export\/|\/excel\//.test(a.pathname)) {
      downloading = true;   // ไฟล์ดาวน์โหลด -- หน้าไม่เปลี่ยน ไม่ต้องขึ้นแถบ (beforeunload ด้านล่างก็ข้าม)
      setTimeout(function () { downloading = false; }, DOWNLOAD_RESET);
      return;
    }
    startProgress();
  });

  document.addEventListener('submit', function (e) {
    if (e.defaultPrevented) return;   // ถูกดักไว้ (เช่นรอกล่องยืนยันของ confirm_submit.js)
    var form = e.target;
    if (form.target === '_blank') return;
    busyForm(form, e.submitter);
  });

  window.addEventListener('beforeunload', function () { startProgress(); });

  // กลับมาหน้าเดิมด้วยปุ่ม back -- เบราว์เซอร์คืนหน้าจาก cache พร้อมแถบ/ปุ่มที่ค้างสถานะกำลังโหลด
  window.addEventListener('pageshow', function (e) {
    if (!e.persisted) return;
    stopProgress();
    downloading = false;
    document.querySelectorAll('button[aria-busy="true"]').forEach(clearBusy);
    document.querySelectorAll('input[data-busy-keep]').forEach(function (i) { i.remove(); });
  });

  // ---------------------------------------------------------------- init
  function init() {
    document.querySelectorAll('[data-count-up]').forEach(countUp);
    refreshRelativeTimes();
    setInterval(refreshRelativeTimes, 60000);
    bindThaiDateLabels();
    bindDurationLabels();
    var search = document.querySelector('main input[type="search"]');
    if (search && !search.title) search.title = 'กด / เพื่อค้นหา';
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();

// เมนูบัญชีบนแถบบน (top_nav.html [data-admin-menu] เป็น details/summary: เมนูผู้ดูแล โหมดสี ออกจากระบบ)
// ปิดเมื่อคลิกที่อื่นหรือกด Esc -- details ปกติจะค้างเปิดจนกว่าจะกดป้ายซ้ำ
(function () {
  var menu = document.querySelector('[data-admin-menu]');
  if (!menu) return;
  document.addEventListener('click', function (e) {
    if (menu.open && !menu.contains(e.target)) menu.open = false;
  });
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape' && menu.open) {
      menu.open = false;
      var summary = menu.querySelector('summary');
      if (summary) summary.focus();
    }
  });
})();

// ---------------------------------------------------------------- ประกาศปิดปรับปรุง (partials/maintenance_announce.html)
// กดปิดแล้วจำใน sessionStorage ตามเวลาเริ่ม -- แท็บ/เบราว์เซอร์ใหม่ หรือประกาศรอบใหม่ จะขึ้นอีก
// แถบสีส้ม (ใกล้เวลา) ไม่มี data-announce-dismissible จึงปิดไม่ได้
(function () {
  document.querySelectorAll('[data-announce-dismissible]').forEach(function (box) {
    var key = 'cms_announce_closed:' + box.getAttribute('data-announce');
    try {
      if (sessionStorage.getItem(key)) { box.remove(); return; }
    } catch (e) { /* storage ถูกปิด: แสดงแถบตามปกติ */ }
    var button = box.querySelector('[data-announce-close]');
    if (!button) return;
    button.classList.remove('hidden');
    button.addEventListener('click', function () {
      try { sessionStorage.setItem(key, '1'); } catch (e) { /* ปิดได้เฉพาะหน้านี้ */ }
      box.remove();
    });
  });
})();
