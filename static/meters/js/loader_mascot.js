// มาสคอต "มิเตอร์จิ๋ว" ของหน้าจอรอโหลด (ui.js หัวข้อ loading indicators) -- กล่องมิเตอร์ 3D หันขวา วิ่งอยู่กลางวงแหวนหมุน
// แบบอ้างอิง: design canvas "มิเตอร์จิ๋ว 3D วิ่งพร้อมแถบโหลด" (ผู้ใช้เลือก 2026-12-17)
// window.cmsLoaderMascot(date, cls) คืน SVG เป็นข้อความ พร้อมหมวกตามเทศกาลของวันนั้น
// window.cmsGuideMascot(pose, cls, date) ท่าหันหน้าตรงของไกด์ทัวร์ (tour.js) ใส่หมวกชุดเดียวกัน
// ท่าวิ่ง (ขา แขน เข็ม สายฟ้า เส้นลม) ขยับด้วย class .cms-run-* ใน tools/tailwind.input.css
(function () {
  // ---------------------------------------------------------------- เทศกาล
  // ช่วงวันตายตัว: [เดือน, วัน] ถึง [เดือน, วัน] (เดือน 1–12) -- ปีใหม่คร่อมปี ตรวจสองช่วง
  var FIXED = [
    { hat: 'christmas', from: [12, 20], to: [12, 26] },
    { hat: 'newyear', from: [12, 27], to: [12, 31] },
    { hat: 'newyear', from: [1, 1], to: [1, 5] },
    { hat: 'songkran', from: [4, 10], to: [4, 17] },
  ];
  // เทศกาลตามจันทรคติ วันเปลี่ยนทุกปี -- เพิ่มปีใหม่ที่นี่ (ปีที่ไม่มีในตาราง = ไม่ใส่หมวกเทศกาลนั้น)
  // ตรุษจีน: วันตรุษ (ใส่ 2 วันก่อน ถึง 3 วันหลัง) / ลอยกระทง: ขึ้น 15 ค่ำ เดือน 12 (ใส่ 3 วันก่อน ถึง 1 วันหลัง)
  // ตรวจวันลอยกระทงกับปฏิทินราชการก่อนถึงปีนั้นทุกครั้ง
  var LUNAR = {
    chinese: { before: 2, after: 3, days: { 2027: [2, 6], 2028: [1, 26], 2029: [2, 13], 2030: [2, 3] } },
    loykrathong: { before: 3, after: 1, days: { 2026: [11, 24], 2027: [11, 13], 2028: [11, 2], 2029: [11, 21], 2030: [11, 10] } },
  };
  var DAY = 86400000;

  function hatFor(date) {
    var m = date.getMonth() + 1, d = date.getDate(), md = m * 100 + d;
    for (var i = 0; i < FIXED.length; i++) {
      var f = FIXED[i];
      if (md >= f.from[0] * 100 + f.from[1] && md <= f.to[0] * 100 + f.to[1]) return f.hat;
    }
    var today = new Date(date.getFullYear(), m - 1, d).getTime();
    for (var hat in LUNAR) {
      var rule = LUNAR[hat], day = rule.days[date.getFullYear()];
      if (!day) continue;
      var at = new Date(date.getFullYear(), day[0] - 1, day[1]).getTime();
      if (today >= at - rule.before * DAY && today <= at + rule.after * DAY) return hat;
    }
    return 'none';
  }

  // ---------------------------------------------------------------- หมวก (พิกัดใน viewBox 0 -22 150 182 วางบนหลังคากล่อง)
  var ANTENNA = '<path d="M82 26 L86 10" stroke="#004F4F" stroke-width="3" stroke-linecap="round"/>' +
    '<path class="cms-run-bolt" d="M89 0 L80 11 h6 l-4 9 L93 8 h-6 z" fill="#F59E0B"/>';
  var HATS = {
    none: ANTENNA,
    newyear: '<path d="M63 31 L101 27 L85 -16 Z" fill="#7C3AED"/><path d="M71 14 L94 12" stroke="#FDE68A" stroke-width="3.5" stroke-linecap="round"/>' +
      '<path d="M77 0 L89 -1" stroke="#F472B6" stroke-width="3.5" stroke-linecap="round"/><circle cx="85" cy="-16" r="5.5" fill="#F59E0B"/>',
    songkran: '<ellipse cx="82" cy="28" rx="40" ry="7.5" fill="#E2B865"/><path d="M63 28 Q63 6 82 6 Q101 6 101 28 Z" fill="#F2D49B"/>' +
      '<path d="M63.5 20 H100.5 V25 H63.5 Z" fill="#0EA5E9"/><circle cx="97" cy="14" r="4.5" fill="#F472B6"/>' +
      '<circle cx="102" cy="18" r="4" fill="#F9A8D4"/><circle cx="99" cy="17" r="2.2" fill="#FDE68A"/>',
    loykrathong: '<path d="M60 29 Q82 40 104 29 L100 21 Q82 27 64 21 Z" fill="#16A34A"/><path d="M66 22 L70 8 L76 21 L82 4 L88 21 L94 8 L98 22 Z" fill="#F9A8D4"/>' +
      '<path d="M70 20 L73 12 L76 20 M88 20 L91 12 L94 20" stroke="#EC4899" stroke-width="1.5" fill="none"/>' +
      '<rect x="80" y="-6" width="4" height="12" rx="2" fill="#FEF3C7"/><path class="cms-run-bolt" d="M82 -16 Q87 -10 82 -6 Q77 -10 82 -16 Z" fill="#F59E0B"/>',
    christmas: '<path d="M62 30 Q68 2 92 -6 Q110 -10 120 8 L113 12 Q105 2 97 8 Q93 18 102 28 Z" fill="#DC2626"/>' +
      '<path d="M70 22 Q74 8 88 2" stroke="#FFFFFF" stroke-opacity="0.35" stroke-width="3" fill="none" stroke-linecap="round"/>' +
      '<rect x="57" y="23" width="50" height="10" rx="5" fill="#FFFFFF"/><circle cx="118" cy="13" r="6.5" fill="#FFFFFF"/>',
    chinese: '<path d="M61 30 Q61 5 82 5 Q103 5 103 30 Z" fill="#DC2626"/><path d="M82 6 V28 M70 10 L73 28 M94 10 L91 28" stroke="#FBBF24" stroke-width="1.6"/>' +
      '<rect x="58" y="25" width="48" height="7" rx="3.5" fill="#B91C1C"/><circle cx="82" cy="3" r="5" fill="#F59E0B"/>',
  };

  // ---------------------------------------------------------------- ตัวมาสคอต (สีคงที่ทั้งโหมดกลางวัน/กลางคืน)
  function svg(hat, cls) {
    return '<svg viewBox="0 -22 150 182" class="' + (cls || 'h-32 w-[6.6rem]') + '" aria-hidden="true" focusable="false">' +
      '<defs>' +
        '<linearGradient id="cmsRunSide" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#11908C"/><stop offset="1" stop-color="#005656"/></linearGradient>' +
        '<linearGradient id="cmsRunFront" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#1FA6A0"/><stop offset="1" stop-color="#0B7C78"/></linearGradient>' +
        '<linearGradient id="cmsRunTop" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#5CCFC6"/><stop offset="1" stop-color="#2BB3AB"/></linearGradient>' +
        '<linearGradient id="cmsRunScreen" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#FFFFFF"/><stop offset="1" stop-color="#C9F0E2"/></linearGradient>' +
        '<radialGradient id="cmsRunDial" cx=".4" cy=".35" r=".7"><stop offset="0" stop-color="#FFFFFF"/><stop offset="1" stop-color="#D7EEE8"/></radialGradient>' +
        '<linearGradient id="cmsRunLeg" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#0A6A6A"/><stop offset="1" stop-color="#003B3B"/></linearGradient>' +
      '</defs>' +
      '<g class="cms-run-speed" stroke="#7FC9C2" stroke-width="4" stroke-linecap="round"><path d="M6 66h20"/><path d="M0 84h26"/><path d="M10 102h16"/></g>' +
      '<g class="cms-run-leg-b"><rect x="58" y="112" width="12" height="30" rx="6" fill="#003B3B"/><ellipse cx="68" cy="143" rx="11" ry="6" fill="#002A2A"/></g>' +
      '<g class="cms-run-arm-b"><rect x="72" y="72" width="10" height="28" rx="5" fill="#B45309"/></g>' +
      '<path d="M44 40 Q44 30 56 28 L104 24 Q116 23 120 30 L108 38 L56 42 Z" fill="url(#cmsRunTop)"/>' +
      '<rect x="40" y="38" width="70" height="80" rx="18" fill="url(#cmsRunSide)"/>' +
      '<path d="M104 38 L118 30 Q126 26 126 36 L126 98 Q126 108 118 112 L104 118 Z" fill="url(#cmsRunFront)"/>' +
      '<path d="M108 48 L121 42 Q123 41 123 44 L123 74 Q123 78 120 79 L108 85 Z" fill="url(#cmsRunScreen)"/>' +
      '<ellipse cx="116" cy="57" rx="2.2" ry="3.6" fill="#003B3B"/><circle cx="117" cy="55.6" r="0.9" fill="#FFFFFF"/>' +
      '<path d="M112 70 Q116 72 120 68" stroke="#003B3B" stroke-width="2" fill="none" stroke-linecap="round"/>' +
      '<ellipse cx="110.5" cy="66" rx="2.4" ry="1.6" fill="#FCA5A5"/>' +
      '<path d="M48 46 Q50 40 58 40 L92 40" stroke="#FFFFFF" stroke-opacity="0.45" stroke-width="3" fill="none" stroke-linecap="round"/>' +
      '<circle cx="76" cy="70" r="19" fill="#004F4F"/><circle cx="76" cy="70" r="16" fill="url(#cmsRunDial)"/>' +
      '<path d="M64 74 A13 13 0 0 1 88 74" stroke="#7DD3FC" stroke-width="2.5" fill="none" stroke-linecap="round"/>' +
      '<g class="cms-run-needle"><rect x="75" y="58" width="2.2" height="13" rx="1.1" fill="#DC2626"/></g>' +
      '<circle cx="76" cy="71" r="2.6" fill="#004F4F"/>' +
      '<path d="M76 98 c-3 3.6-4.4 5.8-4.4 7.6 a4.4 4.4 0 0 0 8.8 0 c0-1.8-1.4-4-4.4-7.6z" fill="#38BDF8"/>' +
      (HATS[hat] || ANTENNA) +
      '<g class="cms-run-leg-a"><rect x="76" y="112" width="12" height="30" rx="6" fill="url(#cmsRunLeg)"/><ellipse cx="86" cy="143" rx="11" ry="6" fill="#003B3B"/></g>' +
      '<g class="cms-run-arm-a"><rect x="58" y="74" width="10" height="28" rx="5" fill="#F59E0B"/><circle cx="63" cy="102" r="6" fill="#FBBF24"/></g>' +
      '</svg>';
  }

  // ---------------------------------------------------------------- ท่าหันหน้าตรง (ไกด์ใน tour.js)
  // pose: 'wave' โบกมือ (การ์ดชวนพาชม) / 'head' หัวอย่างเดียว (กล่องอธิบายทุกขั้น) / 'cheer' ชูแขนดีใจ (ขั้นสุดท้าย)
  // หมวกใช้ชุดเดียวกับท่าวิ่ง เลื่อนพิกัดด้วย translate(-22 2) ให้ลงกลางหัว
  var ARM = '<rect x="%x" y="%y" width="10" height="%h" rx="5" fill="#F59E0B"/><circle cx="%cx" cy="%cy" r="6.5" fill="#FBBF24"/>';
  function arm(x, up, cls) {
    return '<g' + (cls ? ' class="' + cls + '"' : '') + '>' + ARM.replace('%x', x).replace('%y', up ? 28 : 54).replace('%h', up ? 32 : 30)
      .replace('%cx', x + 5).replace('%cy', up ? 26 : 86) + '</g>';
  }
  function front(pose, hat, cls) {
    var head = pose === 'head', cheer = pose === 'cheer';
    var out = '<svg viewBox="' + (head ? '24 -18 72 84' : '0 -24 120 172') + '" class="' + cls + '" aria-hidden="true" focusable="false">' +
      '<defs>' +
        '<linearGradient id="cmsFrontBody" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#1FA6A0"/><stop offset="1" stop-color="#005E5E"/></linearGradient>' +
        '<linearGradient id="cmsFrontScreen" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#FFFFFF"/><stop offset="1" stop-color="#C9F0E2"/></linearGradient>' +
        '<radialGradient id="cmsFrontDial" cx=".4" cy=".35" r=".7"><stop offset="0" stop-color="#FFFFFF"/><stop offset="1" stop-color="#D7EEE8"/></radialGradient>' +
      '</defs>';
    if (!head) {
      out += '<ellipse cx="60" cy="146" rx="30" ry="5" fill="#0F3D3D" opacity=".16"/>' +
        '<rect x="40" y="106" width="12" height="32" rx="6" fill="#004747"/><ellipse cx="45" cy="140" rx="10" ry="6" fill="#003B3B"/>' +
        '<rect x="68" y="106" width="12" height="32" rx="6" fill="#004747"/><ellipse cx="75" cy="140" rx="10" ry="6" fill="#003B3B"/>' +
        arm(14, cheer, cheer ? 'cms-guide-cheer-l' : '');
    }
    out += '<rect x="26" y="30" width="68" height="80" rx="18" fill="url(#cmsFrontBody)"/>' +
      '<path d="M34 40 Q36 34 44 34 L76 34" stroke="#FFFFFF" stroke-opacity=".4" stroke-width="3" fill="none" stroke-linecap="round"/>' +
      '<rect x="35" y="39" width="50" height="32" rx="9" fill="url(#cmsFrontScreen)"/>' +
      (cheer
        ? '<path d="M46 52 Q50 46 54 52 M66 52 Q70 46 74 52" stroke="#003B3B" stroke-width="2.6" fill="none" stroke-linecap="round"/>' +
          '<path d="M49 59 Q60 73 71 59 Z" fill="#003B3B"/>'
        : '<ellipse cx="50" cy="51" rx="3" ry="4.4" fill="#003B3B"/><ellipse cx="70" cy="51" rx="3" ry="4.4" fill="#003B3B"/>' +
          '<circle cx="51" cy="49.5" r="1.1" fill="#FFFFFF"/><circle cx="71" cy="49.5" r="1.1" fill="#FFFFFF"/>' +
          '<path d="M50 60 Q60 70 70 60" stroke="#003B3B" stroke-width="2.6" fill="none" stroke-linecap="round"/>') +
      '<ellipse cx="42" cy="62" rx="3.4" ry="2" fill="#FCA5A5"/><ellipse cx="78" cy="62" rx="3.4" ry="2" fill="#FCA5A5"/>';
    if (!head) {
      out += '<circle cx="60" cy="89" r="13" fill="#004F4F"/><circle cx="60" cy="89" r="10.5" fill="url(#cmsFrontDial)"/>' +
        '<path d="M52 92 A8.5 8.5 0 0 1 68 92" stroke="#7DD3FC" stroke-width="2" fill="none" stroke-linecap="round"/>' +
        '<rect x="59" y="81" width="2" height="9" rx="1" fill="#DC2626" transform="rotate(25 60 90)"/><circle cx="60" cy="90" r="2" fill="#004F4F"/>' +
        '<path d="M83 84 c-2.4 2.9-3.5 4.6-3.5 6 a3.5 3.5 0 0 0 7 0 c0-1.4-1.1-3.1-3.5-6z" fill="#38BDF8"/>';
    }
    out += '<g transform="translate(-22 2)">' + (HATS[hat] || ANTENNA) + '</g>';
    if (!head) out += arm(96, pose !== 'stand', cheer ? 'cms-guide-cheer-r' : 'cms-guide-wave');
    return out + '</svg>';
  }

  window.cmsLoaderMascot = function (date, cls) { return svg(hatFor(date || new Date()), cls); };
  // window.cmsGuideMascot('wave' | 'head' | 'cheer', 'class ขนาด', date?) -- ใช้ใน tour.js
  window.cmsGuideMascot = function (pose, cls, date) { return front(pose, hatFor(date || new Date()), cls || ''); };
  window.cmsLoaderHatFor = hatFor;   // ให้ทดสอบ/ตรวจในคอนโซลได้: cmsLoaderHatFor(new Date(2027, 3, 13)) -> 'songkran'
})();
