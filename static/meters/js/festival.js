// ธีมเทศกาลทุกหน้า -- ใช้ตารางเทศกาลเดียวกับหมวกมาสคอต (cmsLoaderHatFor ใน loader_mascot.js)
// ใส่ data-festival + data-festival-level ที่ <html> (สีอยู่ท้าย tools/tailwind.input.css) ของตกแต่งมุมขวาบน ของลอยหลังเนื้อหา และตัวบินผ่าน
// ระดับตามปริมาณข้อมูลบนหน้าจอ ข้อมูลยิ่งแน่นยิ่งเรียบ ไม่ให้ของตกแต่งแย่งสายตาจากงาน:
//   full    = พื้นสี + ของตกแต่งใหญ่มุมขวาบนของเนื้อหา + ของลอย 20 ชิ้น (หน้าสรุป/หน้าข้อมูลน้อย)
//   light   = พื้นสีจางลง + ของลอย 16 ชิ้น
//   minimal = ของลอย 12 ชิ้น (ตารางยาว ฟอร์มกรอกเยอะ ใบแจ้งหนี้)
// หน้าไหนอยากกำหนดเองใส่ {% block festival_level %}full|light|minimal{% endblock %}
(function () {
  'use strict';
  var root = document.querySelector('main') || document.body;
  if (typeof window.cmsLoaderHatFor !== 'function') return;
  // ทดสอบเทศกาลอื่นได้ด้วย ?festival=songkran (แสดงผลอย่างเดียว ไม่เก็บค่า)
  var forced = new URLSearchParams(location.search).get('festival');
  var key = forced || window.cmsLoaderHatFor(new Date());

  // ---- ชิ้นส่วนภาพ (SVG เป็นข้อความ) -- class fx-sway/fx-bob/fx-pulse/fx-ride ขยับเบา ๆ ด้วย CSS ท้าย tools/tailwind.input.css
  // style="--d:..." คือหน่วงเวลาให้แต่ละชิ้นไม่ขยับพร้อมกัน
  function g(cls, d, inner) { return '<g class="' + cls + '" style="--d:' + d + '">' + inner + '</g>'; }
  function burst(cx, cy, r, c) {
    var out = '<g stroke="' + c + '" stroke-width="2.4" stroke-linecap="round">';
    for (var i = 0; i < 12; i++) {
      var a = i * Math.PI / 6;
      out += '<line x1="' + (cx + Math.cos(a) * r * 0.35) + '" y1="' + (cy + Math.sin(a) * r * 0.35) +
             '" x2="' + (cx + Math.cos(a) * r) + '" y2="' + (cy + Math.sin(a) * r) + '"/>';
    }
    return out + '<circle cx="' + cx + '" cy="' + cy + '" r="' + (r * 0.14) + '" fill="' + c + '" stroke="none"/></g>';
  }
  function lantern(x, y, s) {
    return '<g transform="translate(' + x + ' ' + y + ') scale(' + s + ')"><line x1="0" y1="-60" x2="0" y2="-26" stroke="#B45309" stroke-width="2"/>' +
      '<rect x="-10" y="-30" width="20" height="8" rx="2" fill="#F59E0B"/><ellipse rx="28" ry="24" fill="url(#fxLantern)"/>' +
      '<path d="M-14 -21Q-22 0-14 21M0-24V24M14-21Q22 0 14 21" stroke="#FBBF24" stroke-width="1.6" fill="none"/>' +
      '<rect x="-10" y="22" width="20" height="7" rx="2" fill="#F59E0B"/><path d="M-4 29V42M0 29V46M4 29V42" stroke="#F59E0B" stroke-width="1.6"/></g>';
  }
  function drop(x, y, s, c) {
    return '<path transform="translate(' + x + ' ' + y + ') scale(' + s + ')" d="M0-14C-7-4-10 2-10 6a10 10 0 0 0 20 0C10 2 7-4 0-14z" fill="' + c + '"/>' +
      '<ellipse cx="' + (x - 3 * s) + '" cy="' + (y + 2 * s) + '" rx="' + (2 * s) + '" ry="' + (3 * s) + '" fill="#FFFFFF" fill-opacity=".6"/>';
  }
  function flower(x, y, c) {
    return '<g fill="' + c + '"><circle cx="' + x + '" cy="' + (y - 7) + '" r="6"/><circle cx="' + (x + 7) + '" cy="' + y + '" r="6"/>' +
      '<circle cx="' + x + '" cy="' + (y + 7) + '" r="6"/><circle cx="' + (x - 7) + '" cy="' + y + '" r="6"/></g><circle cx="' + x + '" cy="' + y + '" r="4" fill="#FDE68A"/>';
  }
  function krathong(x, y, s) {
    return '<g transform="translate(' + x + ' ' + y + ') scale(' + s + ')"><path d="M-40 18Q0 34 40 18L34 6Q0 16-34 6Z" fill="#16A34A"/>' +
      '<path d="M-28 8L-22-14-14 6-6-22 2 6 10-14 18 6 26-10 30 8Z" fill="#F9A8D4"/>' +
      '<rect x="-2" y="-34" width="4" height="14" rx="2" fill="#FEF3C7"/><path d="M0-46Q6-40 0-34Q-6-40 0-46Z" fill="#F59E0B"/></g>';
  }
  function sparkle(x, y, r, c) {
    return '<path d="M' + x + ' ' + (y - r) + 'Q' + x + ' ' + y + ' ' + (x + r) + ' ' + y + 'Q' + x + ' ' + y + ' ' + x + ' ' + (y + r) + 'Q' + x + ' ' + y + ' ' + (x - r) + ' ' + y + 'Q' + x + ' ' + y + ' ' + x + ' ' + (y - r) + 'z" fill="' + c + '"/>';
  }
  // พวงมาลัย/ธงราวโค้งตามขอบบน: ลูกปัดหรือธงสามเหลี่ยมเรียงตามเส้นโค้ง
  function swag(n, shape) {
    var out = '<path d="M0 8Q105 34 210 14T420 10" stroke="' + (shape === 'flag' ? '#7C3AED' : '#D1D5DB') + '" stroke-width="1.6" fill="none"/>';
    for (var i = 1; i < n; i++) {
      // จุดบน Bezier เดียวกับ path (ช่วงหลังใช้จุดควบคุมสะท้อน 315,-6 ตามคำสั่ง T)
      var u = i / n * 2, p = u < 1 ? [0, 8, 105, 34, 210, 14] : [210, 14, 315, -6, 420, 10], t = u < 1 ? u : u - 1;
      var x = (1 - t) * (1 - t) * p[0] + 2 * (1 - t) * t * p[2] + t * t * p[4], y = (1 - t) * (1 - t) * p[1] + 2 * (1 - t) * t * p[3] + t * t * p[5];
      out += shape === 'flag'
        ? '<path d="M' + (x - 8) + ' ' + y + 'h16l-8 14z" fill="' + ['#8B5CF6', '#F59E0B', '#EC4899', '#22D3EE'][i % 4] + '"/>'
        : '<circle cx="' + x.toFixed(1) + '" cy="' + y.toFixed(1) + '" r="' + (i % 4 ? 4 : 5.5) + '" fill="' + (i % 4 ? '#FFFFFF' : '#F472B6') + '" stroke="#E5E7EB" stroke-width=".6"/>';
    }
    return out;
  }
  function skyLantern(x, y, s) {
    return '<g transform="translate(' + x + ' ' + y + ') scale(' + s + ')"><path d="M-12-18h24l-4 30h-16z" fill="url(#fxGold)"/><path d="M-8 12h16" stroke="#B45309" stroke-width="2"/>' +
      '<ellipse cx="0" cy="8" rx="4" ry="3" fill="#FFFFFF" fill-opacity=".8"/></g>';
  }
  // ลูกบอลประดับต้นคริสต์มาส: ห้อยจากพวงใบสน มีจุกทอง ไล่แสงด้วย radialGradient เงาวาว และลายคาด
  function bauble(x, top, len, r, id, pattern) {
    var y = top + len + r;
    var band = pattern === 'zig'
      ? '<path d="M' + (x - r + 2) + ' ' + y + 'l' + (r / 3) + ' -4 ' + (r / 3) + ' 4 ' + (r / 3) + ' -4 ' + (r / 3) + ' 4 ' + (r / 3) + ' -4 ' + (r / 3) + ' 4" stroke="#FDE68A" stroke-width="1.8" fill="none" stroke-linejoin="round"/>'
      : '<g fill="#FEF3C7"><circle cx="' + (x - r / 2) + '" cy="' + y + '" r="1.8"/><circle cx="' + x + '" cy="' + (y + 1) + '" r="1.8"/><circle cx="' + (x + r / 2) + '" cy="' + y + '" r="1.8"/></g>';
    return '<line x1="' + x + '" y1="' + top + '" x2="' + x + '" y2="' + (top + len) + '" stroke="#B45309" stroke-width="1.2"/>' +
      '<path d="M' + (x - 3) + ' ' + (top + len - 3) + 'a3 3 0 1 1 6 0" stroke="#D97706" stroke-width="1.4" fill="none"/>' +
      '<rect x="' + (x - 5) + '" y="' + (top + len - 1) + '" width="10" height="6" rx="1.5" fill="url(#fxCap)"/>' +
      '<circle cx="' + x + '" cy="' + y + '" r="' + r + '" fill="url(#' + id + ')"/>' + band +
      '<ellipse cx="' + (x - r * 0.38) + '" cy="' + (y - r * 0.42) + '" rx="' + (r * 0.28) + '" ry="' + (r * 0.16) + '" fill="#FFFFFF" fill-opacity=".75" transform="rotate(-35 ' + (x - r * 0.38) + ' ' + (y - r * 0.42) + ')"/>';
  }
  function gloss(id, light, base, dark) {
    return '<radialGradient id="' + id + '" cx="35%" cy="30%" r="75%"><stop offset="0" stop-color="' + light + '"/><stop offset=".55" stop-color="' + base + '"/><stop offset="1" stop-color="' + dark + '"/></radialGradient>';
  }
  var DEFS = '<defs>' + gloss('fxRed', '#FCA5A5', '#DC2626', '#7F1D1D') + gloss('fxGreen', '#86EFAC', '#16A34A', '#14532D') +
    gloss('fxGold', '#FEF3C7', '#F59E0B', '#92400E') + gloss('fxLantern', '#FCA5A5', '#DC2626', '#991B1B') + gloss('fxSilver', '#FFFFFF', '#CBD5E1', '#64748B') +
    '<linearGradient id="fxCap" x1="0" x2="1"><stop offset="0" stop-color="#B45309"/><stop offset=".5" stop-color="#FDE68A"/><stop offset="1" stop-color="#B45309"/></linearGradient></defs>';

  function christmasArt() {
    // พวงใบสนโค้งตามขอบบน: เส้นกิ่ง + ใบเข็มสั้น ๆ สลับซ้ายขวา
    var garland = '<path d="M0 10Q105 40 210 18T420 14" stroke="#166534" stroke-width="5" fill="none" stroke-linecap="round"/>', i, t, gx, gy, p;
    for (i = 0; i <= 42; i++) {
      // จุดบนเส้นโค้ง Bezier เดียวกับ path ข้างบน (ช่วงหลังใช้จุดควบคุมสะท้อน 315,-4 ตามคำสั่ง T)
      t = i === 42 ? 1 : (i % 21) / 21; p = i < 21 ? [0, 10, 105, 40, 210, 18] : [210, 18, 315, -4, 420, 14];
      gx = (1 - t) * (1 - t) * p[0] + 2 * (1 - t) * t * p[2] + t * t * p[4];
      gy = (1 - t) * (1 - t) * p[1] + 2 * (1 - t) * t * p[3] + t * t * p[5];
      garland += '<path d="M' + gx.toFixed(1) + ' ' + gy.toFixed(1) + 'l' + (i % 2 ? 7 : -7) + ' ' + (i % 3 ? 7 : -6) + '" stroke="' + (i % 2 ? '#15803D' : '#22C55E') + '" stroke-width="2" stroke-linecap="round"/>';
    }
    var holly = '<g transform="translate(212 20)"><path d="M0 0c-6-8-16-8-20-4 6 1 8 6 14 6zM0 0c6-8 16-8 20-4-6 1-8 6-14 6z" fill="#15803D"/>' +
      '<circle cx="-3" cy="3" r="3.2" fill="#DC2626"/><circle cx="3" cy="3" r="3.2" fill="#B91C1C"/><circle cx="0" cy="-1.5" r="3.2" fill="#EF4444"/></g>';
    var star = '<line x1="392" y1="11" x2="392" y2="40" stroke="#B45309" stroke-width="1.2"/><path transform="translate(392 52) scale(.9)" d="M0-14l4 9 10 1-7.5 7 2 10L0 8l-8.5 5 2-10L-14-4l10-1z" fill="url(#fxGold)" stroke="#B45309" stroke-width=".8"/>';
    return g('fx-sway', 0, bauble(70, 24, 22, 15, 'fxRed', 'zig')) + g('fx-sway', 0.8, bauble(140, 27, 44, 12, 'fxGold', 'dots')) +
      g('fx-sway', 0.4, bauble(290, 7, 38, 16, 'fxGreen', 'zig')) + g('fx-sway', 1.2, bauble(350, 6, 62, 12, 'fxRed', 'dots')) +
      g('fx-sway', 0.6, star) + garland + holly;
  }

  // ตัวเล็ก (viewBox 0 0 120 48) -- ใช้เป็นตัวบินผ่านตอนเปิดหน้า
  function santaMini() {
    var reindeer = '<g transform="translate(96 4)">' +
      '<path d="M2 6l-3-6M2 6l2-6M6 4l3-4M6 4l-1-4" stroke="#92400E" stroke-width="1.4" stroke-linecap="round"/>' +
      '<ellipse cx="0" cy="22" rx="10" ry="6" fill="#B45309"/><circle cx="9" cy="11" r="4.5" fill="#B45309"/><circle cx="13" cy="12" r="1.8" fill="#EF4444"/>' +
      '<circle cx="9.5" cy="9.5" r=".9" fill="#1F2937"/><path d="M7 16l-1 5M-6 27v8M-2 27v8M4 27v8M8 26v8" stroke="#92400E" stroke-width="1.6" stroke-linecap="round"/></g>';
    var sleigh = '<path d="M8 41H78q8 0 10-6" stroke="#B45309" stroke-width="2.2" fill="none" stroke-linecap="round"/>' +
      '<path d="M22 41v-5M64 41v-5" stroke="#B45309" stroke-width="2"/>' +
      '<path d="M12 22h54q6 0 8-9h4q-1 21-15 23H20q-8 0-8-14z" fill="url(#fxRed)"/><path d="M14 26h58" stroke="#FDE68A" stroke-width="1.6"/>';
    var santa = '<circle cx="36" cy="17" r="8" fill="#DC2626"/><circle cx="36" cy="6.5" r="4.6" fill="#FCD9B6"/>' +
      '<circle cx="34.4" cy="6.2" r=".8" fill="#1F2937"/><circle cx="37.6" cy="6.2" r=".8" fill="#1F2937"/><path d="M31.5 8.5q4.5 8 9 0" fill="#FFFFFF"/><path d="M31 4q5-8 10 0z" fill="#DC2626"/><circle cx="42" cy="1.5" r="1.8" fill="#FFFFFF"/><path d="M30.5 4h11" stroke="#FFFFFF" stroke-width="2" stroke-linecap="round"/>';
    var sack = '<circle cx="54" cy="15" r="7" fill="#16A34A"/><path d="M51 9l3 2 3-2" stroke="#FDE68A" stroke-width="1.6" fill="none"/>';
    var reins = '<path d="M42 16Q70 6 96 22" stroke="#7C2D12" stroke-width="1" fill="none"/>';
    return g('fx-ride', 0, sack + santa + sleigh + reins + g('fx-bob', 0.3, reindeer));
  }

  var FEST = {
    newyear: {
               // ธงสามเหลี่ยมโค้งตามขอบบน + พลุ 3 ลูก + ประกายดาว
               art: function () { return swag(22, 'flag') + g('fx-pulse', 0, burst(90, 74, 38, '#8B5CF6')) + g('fx-pulse', 0.7, burst(230, 70, 28, '#F59E0B')) +
                 g('fx-pulse', 1.4, burst(350, 82, 40, '#EC4899')) + g('fx-pulse', 0.3, sparkle(160, 108, 7, '#F59E0B')) + g('fx-pulse', 1.1, sparkle(290, 116, 6, '#8B5CF6')) +
                 g('fx-pulse', 1.8, sparkle(40, 120, 5, '#EC4899')); },
               mini: function () { return g('fx-pulse', 0, burst(24, 22, 18, '#8B5CF6')) + g('fx-pulse', 0.6, burst(62, 16, 12, '#F59E0B')) + g('fx-pulse', 1.2, burst(96, 26, 18, '#EC4899')); } },
    chinese: { art: function () { return '<path d="M0 6Q210 34 420 6" stroke="#B45309" stroke-width="2" fill="none"/>' +
                 g('fx-sway', 0, lantern(90, 76, 1)) + g('fx-sway', 0.8, lantern(220, 84, 0.8)) + g('fx-sway', 0.4, lantern(340, 74, 1.1)); },
               // อั่งเปาซองแดงกับเหรียญทองโยกเบา ๆ
               mini: function () { return g('fx-sway', 0, lantern(22, 30, 0.42)) +
                 g('fx-bob', 0.3, '<rect x="46" y="8" width="24" height="34" rx="3" fill="url(#fxLantern)"/><path d="M46 8l12 10 12-10" fill="#B91C1C"/><circle cx="58" cy="28" r="5" fill="url(#fxGold)"/>') +
                 g('fx-bob', 0.9, '<circle cx="90" cy="28" r="10" fill="url(#fxGold)"/><rect x="87" y="25" width="6" height="6" fill="#B45309"/>') +
                 g('fx-sway', 0.6, lantern(108, 30, 0.36)); } },
    songkran: { // พวงมาลัยมะลิโค้งตามขอบบน + ขันเงิน + หยดน้ำกระเซ็น + ดอกไม้
                art: function () { return swag(26, 'bead') +
                  '<g transform="translate(300 92)"><path d="M-40 0h80l-9 22q-3 6-9 6h-44q-6 0-9-6z" fill="url(#fxSilver)"/><path d="M-40 0h80" stroke="#94A3B8" stroke-width="3" stroke-linecap="round"/><ellipse cx="0" cy="1" rx="34" ry="4" fill="#38BDF8"/></g>' +
                  g('fx-bob', 0, drop(282, 66, 0.9, '#0EA5E9')) + g('fx-bob', 0.5, drop(302, 56, 1.1, '#38BDF8')) + g('fx-bob', 1, drop(322, 66, 0.9, '#7DD3FC')) +
                  g('fx-bob', 0.8, drop(90, 70, 1.3, '#38BDF8')) + g('fx-bob', 1.3, drop(150, 96, 1, '#7DD3FC')) +
                  g('fx-sway', 0.2, flower(200, 76, '#F9A8D4')) + g('fx-sway', 1, flower(380, 110, '#FFFFFF')) + g('fx-sway', 0.6, flower(232, 108, '#F472B6')); },
                // ขันเงินกับหยดน้ำกระเซ็น
                mini: function () { return '<path d="M30 26h52l-6 14q-2 4-6 4H42q-4 0-6-4z" fill="url(#fxSilver)"/><path d="M30 26h52" stroke="#94A3B8" stroke-width="2" stroke-linecap="round"/>' +
                  '<ellipse cx="56" cy="27" rx="22" ry="3" fill="#38BDF8"/>' + flower(16, 32, '#F9A8D4') + flower(104, 30, '#FFFFFF') +
                  g('fx-bob', 0, drop(46, 14, 0.5, '#0EA5E9')) + g('fx-bob', 0.5, drop(58, 8, 0.6, '#38BDF8')) + g('fx-bob', 1, drop(70, 14, 0.5, '#7DD3FC')); } },
    loykrathong: { // จันทร์เต็มดวง + ดาวระยิบ + โคมลอย + กระทงลอยบนคลื่น
                   art: function () { return '<circle cx="360" cy="40" r="28" fill="#FDE68A"/><circle cx="350" cy="34" r="5" fill="#FCD34D"/><circle cx="368" cy="50" r="3" fill="#FCD34D"/>' +
                     '<path d="M20 118Q60 108 100 118T180 118T260 118T340 118T420 118" stroke="#93C5FD" stroke-width="2.5" fill="none"/>' +
                     g('fx-pulse', 0, sparkle(60, 30, 6, '#FCD34D')) + g('fx-pulse', 0.8, sparkle(250, 22, 5, '#FDE68A')) + g('fx-pulse', 1.5, sparkle(300, 60, 4, '#FCD34D')) +
                     g('fx-bob', 0.4, skyLantern(110, 40, 1)) + g('fx-bob', 1.2, skyLantern(200, 54, 0.7)) +
                     g('fx-bob', 0, krathong(150, 96, 1)) + g('fx-bob', 0.9, krathong(270, 104, 0.6)); },
                   mini: function () { return '<circle cx="104" cy="12" r="9" fill="#FDE68A"/><path d="M0 42Q15 36 30 42T60 42T90 42T120 42" stroke="#93C5FD" stroke-width="2" fill="none"/>' +
                     g('fx-bob', 0, krathong(40, 32, 0.45)) + g('fx-bob', 0.8, krathong(76, 35, 0.32)); } },
    christmas: { art: christmasArt, mini: santaMini },
  };
  // ของที่ลอยผ่านหลังเนื้อหา: [viewBox 0 0 24 24 ของแต่ละแบบ...], rise = ลอยขึ้นแทนตกลง
  var FALL = {
    christmas: { items: [
      '<g stroke="#60A5FA" stroke-width="2" stroke-linecap="round"><path d="M12 2v20M3.3 7l17.4 10M3.3 17L20.7 7"/><path d="M9 4l3 2 3-2M9 20l3-2 3 2"/></g>',
      '<circle cx="12" cy="12" r="5" fill="#93C5FD"/>'] },
    newyear: { items: ['<rect x="7" y="3" width="10" height="18" rx="2" fill="#8B5CF6"/>', '<rect x="7" y="3" width="10" height="18" rx="2" fill="#F59E0B"/>',
      '<rect x="7" y="3" width="10" height="18" rx="2" fill="#EC4899"/>', '<circle cx="12" cy="12" r="5" fill="#22D3EE"/>'] },
    chinese: { items: ['<g fill="#F9A8D4"><circle cx="12" cy="6" r="4.5"/><circle cx="17.7" cy="10.2" r="4.5"/><circle cx="15.5" cy="17" r="4.5"/><circle cx="8.5" cy="17" r="4.5"/><circle cx="6.3" cy="10.2" r="4.5"/></g><circle cx="12" cy="12" r="2.6" fill="#FDE68A"/>',
      '<circle cx="12" cy="12" r="9" fill="url(#fxGold)"/><rect x="9.5" y="9.5" width="5" height="5" fill="#B45309"/>'] },
    songkran: { items: ['<path d="M12 2C8 8 6 11 6 14a6 6 0 0 0 12 0c0-3-2-6-6-12z" fill="#38BDF8"/>',
      '<g fill="#FFFFFF" stroke="#CBD5E1" stroke-width=".8"><ellipse cx="12" cy="6" rx="3.5" ry="5"/><ellipse cx="12" cy="18" rx="3.5" ry="5"/><ellipse cx="6" cy="12" rx="5" ry="3.5"/><ellipse cx="18" cy="12" rx="5" ry="3.5"/></g><circle cx="12" cy="12" r="2.4" fill="#FDE68A"/>'] },
    loykrathong: { rise: true, items: ['<path d="M6 3h12l-2 15H8z" fill="url(#fxGold)"/><ellipse cx="12" cy="15" rx="2.5" ry="2" fill="#FFFFFF" fill-opacity=".85"/>'] },
  };
  // พื้นฉากหน้าล็อกอิน (viewBox 0 0 600 140 ชิดล่างของแผงรูป)
  function waves(c1, c2) {
    return '<path d="M0 96Q50 84 100 96T200 96T300 96T400 96T500 96T600 96V140H0z" fill="' + c1 + '"/>' +
      '<path d="M0 112Q50 102 100 112T200 112T300 112T400 112T500 112T600 112V140H0z" fill="' + c2 + '"/>';
  }
  // ด้านบนของหน้าล็อกอินที่ไม่ซ้ำกับหน้าภายใน (ไม่มี = ใช้ของตกแต่งใหญ่ชุดเดียวกับแดชบอร์ด)
  var LOGIN_TOP = {
    christmas: function () {
      // สายไฟหลอดสีพาดขอบบน 6 ช่วงโค้ง หลอดกะพริบสลับกัน
      var wire = '', bulbs = '', colors = ['#EF4444', '#FBBF24', '#22C55E', '#3B82F6', '#EC4899'], k = 0;
      for (var x0 = 0; x0 < 420; x0 += 70) {
        wire += (x0 ? 'Q' : 'M0 8Q') + (x0 + 35) + ' 40 ' + (x0 + 70) + ' 8' + (x0 + 70 < 420 ? 'M' + (x0 + 70) + ' 8' : '');
        [0.2, 0.5, 0.8].forEach(function (t) {
          var bx = x0 + 70 * t, by = 8 + 32 * 2 * t * (1 - t), c = colors[k % colors.length], rot = (t - 0.5) * -40;
          bulbs += '<g transform="translate(' + bx.toFixed(1) + ' ' + by.toFixed(1) + ') rotate(' + rot.toFixed(0) + ')">' +
            '<rect x="-2.6" y="0" width="5.2" height="5" rx="1" fill="#475569"/>' +
            '<g class="fx-blink" style="animation-delay:' + ((k * 0.37) % 1.8).toFixed(2) + 's"><ellipse cx="0" cy="12" rx="5.2" ry="8" fill="' + c + '"/>' +
            '<ellipse cx="-1.6" cy="9" rx="1.5" ry="3" fill="#FFFFFF" opacity=".55"/></g></g>';
          k++;
        });
      }
      return '<path d="' + wire + '" fill="none" stroke="#334155" stroke-width="1.6"/>' + bulbs;
    },
    newyear: function () {
      // ดาวทอง/ลูกบอลกระจกห้อยสายยาวไม่เท่ากัน + เลขปีใหม่สีทองตรงกลาง
      var d = new Date(), yr = d.getFullYear() + (d.getMonth() === 11 ? 1 : 0), out = '', lens = [18, 34, 24, 40, 20, 30, 16, 36, 26, 22];
      for (var i = 0; i < 10; i++) {
        var x = 18 + i * 42 + (i >= 5 ? 44 : 0) - (i >= 5 ? 0 : 6), L = lens[i];
        if (x > 175 && x < 245) continue;
        var item = i % 2 ? '<circle cx="' + x + '" cy="' + (L + 6) + '" r="6" fill="url(#fxSilver)" stroke="#94A3B8" stroke-width=".6"/><path d="M' + (x - 6) + ' ' + (L + 6) + 'h12M' + x + ' ' + L + 'v12" stroke="#CBD5E1" stroke-width=".7"/>'
                         : '<path transform="translate(' + x + ' ' + (L + 6) + ') scale(.55)" d="M0-14l4 9 10 1-7.5 7 2 10L0 8l-8.5 5 2-10L-14-4l10-1z" fill="url(#fxGold)"/>';
        out += g('fx-sway', (i * 0.4) % 2, '<path d="M' + x + ' 0V' + L + '" stroke="#A78BFA" stroke-width="1"/>' + item);
      }
      return out + '<text x="210" y="40" text-anchor="middle" font-family="Prompt, sans-serif" font-size="30" font-weight="700" fill="url(#fxGold)" stroke="#B45309" stroke-width=".6">' + yr + '</text>' +
        g('fx-pulse', 0.2, sparkle(166, 18, 5, '#F59E0B')) + g('fx-pulse', 1.1, sparkle(256, 14, 4, '#8B5CF6'));
    },
    chinese: function () {
      // เชือกแดงห้อยป้ายสี่เหลี่ยมข้าวหลามตัด "福" สลับเหรียญทองมีพู่
      var rope = 'M0 6', out = '';
      for (var x0 = 0; x0 < 420; x0 += 84) rope += 'Q' + (x0 + 42) + ' 30 ' + (x0 + 84) + ' 6';
      for (var i = 0; i < 10; i++) {
        var x = 21 + i * 42, seg = (x % 84) / 84, y = 6 + 24 * 2 * seg * (1 - seg) * 2 * 0.5;
        var item = i % 2 === 0
          ? '<g transform="translate(' + x + ' ' + (y + 16) + ')"><rect x="-9" y="-9" width="18" height="18" transform="rotate(45)" fill="#DC2626" stroke="url(#fxGold)" stroke-width="1.6"/>' +
            '<text y="5" text-anchor="middle" font-size="13" font-weight="700" fill="#FCD34D">福</text><path d="M0 13v8" stroke="#DC2626" stroke-width="2"/><path d="M-2 21h4l1 7h-6z" fill="#B91C1C"/></g>'
          : '<g transform="translate(' + x + ' ' + (y + 10) + ')"><circle r="6" fill="url(#fxGold)" stroke="#B45309" stroke-width=".6"/><rect x="-2" y="-2" width="4" height="4" fill="#B45309"/>' +
            '<path d="M0 6v5" stroke="#DC2626" stroke-width="1.6"/><path d="M-2 11h4l1 6h-6z" fill="#DC2626"/></g>';
        out += g('fx-sway', (i * 0.35) % 2, '<path d="M' + x + ' ' + y.toFixed(1) + 'V' + (y + 8).toFixed(1) + '" stroke="#B91C1C" stroke-width="1"/>' + item);
      }
      return '<path d="' + rope + '" fill="none" stroke="#B91C1C" stroke-width="2"/>' + out;
    },
    songkran: function () {
      // ตุงกระดาษหลากสีห้อยจากราว (ประดับวัดช่วงสงกรานต์) ปลายตัดเป็นหางนกแซงแซว
      var out = '', cols = ['#F472B6', '#38BDF8', '#FBBF24', '#34D399', '#A78BFA', '#FB923C'];
      for (var i = 0; i < 14; i++) {
        var x = 8 + i * 30, L = 36 + (i % 3) * 8, c = cols[i % cols.length];
        out += g('fx-sway', (i * 0.3) % 2.4, '<path d="M' + (x - 7) + ' 4h14v' + L + 'l-7-6-7 6z" fill="' + c + '"/>' +
          '<path d="M' + (x - 7) + ' 14h14M' + (x - 7) + ' 24h14" stroke="#FFFFFF" stroke-width="1.4" opacity=".8"/>' +
          '<circle cx="' + x + '" cy="19" r="2" fill="#FFFFFF" opacity=".9"/>');
      }
      return '<path d="M0 4H420" stroke="#0369A1" stroke-width="2"/>' + out;
    },
    loykrathong: function () {
      // โคมยี่เป็งห้อยจากเชือก เรืองแสงสลับกัน
      var rope = 'M0 6', out = '';
      for (var x0 = 0; x0 < 420; x0 += 105) rope += 'Q' + (x0 + 52.5) + ' 28 ' + (x0 + 105) + ' 6';
      for (var i = 0; i < 8; i++) {
        var x = 26 + i * 52.5, seg = (x % 105) / 105, y = 6 + 22 * 2 * seg * (1 - seg);
        out += g('fx-sway', (i * 0.45) % 2, '<path d="M' + x + ' ' + y.toFixed(1) + 'v6" stroke="#92400E" stroke-width="1"/>' +
          '<g transform="translate(' + x + ' ' + (y + 6).toFixed(1) + ')"><rect x="-5" y="0" width="10" height="3" fill="#92400E"/>' +
          '<path d="M-5 3Q-14 14-5 26H5Q14 14 5 3z" fill="url(#fxGold)"/><path d="M0 3V26M-6 8Q0 10 6 8M-7 20Q0 22 7 20" stroke="#C2410C" stroke-width=".7" fill="none"/>' +
          '<g class="fx-blink" style="animation-delay:' + (i * 0.5 % 1.8).toFixed(1) + 's"><ellipse cx="0" cy="15" rx="4" ry="6" fill="#FEF3C7" opacity=".7"/></g>' +
          '<rect x="-4" y="26" width="8" height="2.5" fill="#92400E"/><path d="M-2 28.5h4l1 7h-6z" fill="#DC2626"/></g>');
      }
      return '<path d="' + rope + '" fill="none" stroke="#92400E" stroke-width="1.4"/>' + out;
    },
  };
  var GROUND = {
    christmas: function () {
      var snowman = '<g transform="translate(500 0)"><circle cx="0" cy="96" r="22" fill="#FFFFFF" stroke="#E2E8F0"/><circle cx="0" cy="62" r="15" fill="#FFFFFF" stroke="#E2E8F0"/>' +
        '<circle cx="-5" cy="58" r="1.8" fill="#1F2937"/><circle cx="5" cy="58" r="1.8" fill="#1F2937"/><path d="M0 63l12 3-12 2z" fill="#F97316"/>' +
        '<path d="M-14 73q14 7 28 0v6q-14 7-28 0z" fill="#DC2626"/><path d="M8 76l4 14 6-2-4-12z" fill="#B91C1C"/>' +
        '<rect x="-11" y="44" width="22" height="4" rx="1" fill="#1F2937"/><rect x="-7" y="30" width="14" height="15" rx="2" fill="#1F2937"/><rect x="-7" y="40" width="14" height="3" fill="#DC2626"/>' +
        '<circle cx="0" cy="90" r="1.8" fill="#1F2937"/><circle cx="0" cy="100" r="1.8" fill="#1F2937"/></g>';
      // กล่องของขวัญผูกโบ [x, กว้าง, สูง, สีกล่อง, สีริบบิ้น] วางบนกองหิมะ
      var gifts = '', giftsR = '';
      [[48, 34, 28, '#DC2626', '#FBBF24'], [84, 26, 22, '#16A34A', '#FFFFFF'], [60, 22, 18, '#2563EB', '#FBBF24'], [380, 30, 24, '#F59E0B', '#DC2626'], [414, 22, 18, '#DB2777', '#FFFFFF']].forEach(function (b, i) {
        var x = b[0], w = b[1], h = b[2], y = (i === 2 ? 110 - 28 : 110) - h, cx = x + w / 2;
        var part = '<g><rect x="' + x + '" y="' + y + '" width="' + w + '" height="' + h + '" rx="2" fill="' + b[3] + '"/>' +
          '<rect x="' + (x - 2) + '" y="' + y + '" width="' + (w + 4) + '" height="5" rx="1.5" fill="' + b[3] + '" stroke="rgba(0,0,0,.12)"/>' +
          '<rect x="' + (cx - 2.5) + '" y="' + y + '" width="5" height="' + h + '" fill="' + b[4] + '"/>' +
          '<path d="M' + cx + ' ' + y + 'c-9-8-13 1-6 2zM' + cx + ' ' + y + 'c9-8 13 1 6 2z" fill="none" stroke="' + b[4] + '" stroke-width="2.6"/></g>';
        if (i < 3) gifts += part; else giftsR += part;
      });
      // ขยาย 1.6 เท่าโดยฐานกล่องยังอยู่ที่ y 110
      return '<g transform="translate(-20 -66) scale(1.6)">' + gifts + '</g><g transform="translate(-250 -66) scale(1.6)">' + giftsR + '</g>' + snowman +
        '<path d="M0 108Q80 92 160 106T320 102T480 108T600 100V140H0z" fill="#E0F2FE"/><path d="M0 116Q90 102 180 114T360 110T520 116T600 110V140H0z" fill="#FFFFFF"/>';
    },
    newyear: function () {
      // เส้นขอบฟ้าเมืองยามฉลอง หน้าต่างเปิดไฟ
      var out = '', x = 0, i = 0, hs = [44, 70, 52, 88, 60, 40, 76, 56, 94, 48, 66, 42];
      while (x < 600) {
        var w = 38 + (i * 13) % 22, h = hs[i % hs.length];
        out += '<rect x="' + x + '" y="' + (140 - h) + '" width="' + (w - 3) + '" height="' + h + '" fill="' + (i % 2 ? '#C4B5FD' : '#A78BFA') + '"/>';
        for (var wy = 140 - h + 8; wy < 132; wy += 12) out += '<rect x="' + (x + 6) + '" y="' + wy + '" width="5" height="5" fill="#FEF3C7"/><rect x="' + (x + w - 15) + '" y="' + wy + '" width="5" height="5" fill="' + (wy % 24 ? '#FEF3C7' : '#DDD6FE') + '"/>';
        x += w; i++;
      }
      return out;
    },
    chinese: function () {
      var blossoms = '';
      [[40, 104], [70, 90], [96, 112], [520, 96], [552, 82], [576, 108]].forEach(function (p, i) { blossoms += g('fx-sway', i * 0.3, flower(p[0], p[1], '#F9A8D4')); });
      return '<path d="M0 130Q40 110 70 94T120 70M40 116q20 0 50-4M600 128Q560 108 548 82T520 60M570 110q-20-2-46-14" stroke="#7C2D12" stroke-width="4" fill="none" stroke-linecap="round"/>' + blossoms +
        '<g transform="translate(300 112)"><path d="M-30 14h60l-10-18h-40z" fill="url(#fxGold)"/><ellipse cx="0" cy="-4" rx="14" ry="8" fill="url(#fxGold)"/></g>';
    },
    songkran: function () {
      return waves('#7DD3FC', '#38BDF8') + g('fx-bob', 0, flower(120, 94, '#F9A8D4')) + g('fx-bob', 0.7, flower(300, 98, '#FFFFFF')) + g('fx-bob', 1.3, flower(470, 92, '#F472B6'));
    },
    loykrathong: function () {
      return waves('#93C5FD', '#60A5FA') + '<g fill="#16A34A"><ellipse cx="80" cy="104" rx="22" ry="6"/><ellipse cx="520" cy="108" rx="26" ry="7"/></g>' +
        g('fx-bob', 0.4, krathong(420, 94, 0.55));
    },
  };
  var f = FEST[key];
  if (!f) return;
  var still = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  // ของที่ลอยผ่าน n ชิ้นเป็น HTML (ใช้ทั้งชั้นหลังเนื้อหาของหน้าภายในและฉากหน้าล็อกอิน)
  function fallHTML(fall, n) {
    var out = '';
    for (var i = 0; i < n; i++) {
      var dur = 12 + Math.random() * 10, size = 12 + Math.random() * 12;
      out += '<span class="' + (fall.rise ? 'fx-rise' : 'fx-fall') + '" style="left:' + (Math.random() * 100).toFixed(1) + '%;width:' + size.toFixed(0) +
        'px;height:' + size.toFixed(0) + 'px;--dur:' + dur.toFixed(1) + 's;--delay:-' + (Math.random() * dur).toFixed(1) +
        's;--drift:' + ((Math.random() - 0.5) * 120).toFixed(0) + 'px;--rot:' + (Math.random() * 360).toFixed(0) + 'deg">' +
        '<svg viewBox="0 0 24 24" width="100%" height="100%" focusable="false">' + (i === 0 ? DEFS : '') + fall.items[i % fall.items.length] + '</svg></span>';
    }
    return out;
  }

  // ---- หน้าล็อกอิน: คนละแบบกับหน้าภายใน -- เป็น "ฉาก" ทับฝั่งรูปทั้งแผง (ฝั่งฟอร์มไม่มีอะไรทับ)
  // บน = ของตกแต่งใหญ่ของเทศกาลกว้างเต็มแผง / ล่าง = พื้นฉาก (กองหิมะ ต้นสน ตุ๊กตาหิมะ ฯลฯ) / ของลอยผ่าน "หน้า" รูป
  var scene = document.querySelector('[data-festival-scene]');
  if (scene) {
    // สายไฟเต็มความกว้างแผง (slice ตัดส่วนล่างที่ว่าง) ของตกแต่งอื่นวางกลางแบบเดิม
    scene.innerHTML = '<svg class="festival-scene-top" viewBox="0 0 420 140" preserveAspectRatio="' + (LOGIN_TOP[key] ? 'xMidYMin slice' : 'xMidYMin meet') + '" focusable="false">' + DEFS + (LOGIN_TOP[key] || f.art)() + '</svg>' +
      '<svg class="festival-scene-ground" viewBox="0 0 600 140" preserveAspectRatio="xMidYMax slice" focusable="false">' + DEFS + GROUND[key]() + '</svg>' +
      (still || !FALL[key] ? '' : fallHTML(FALL[key], 18));
    scene.parentElement.classList.add('festival-on');
    return;
  }

  function visible(sel) {
    return Array.prototype.filter.call(root.querySelectorAll(sel), function (el) { return el.offsetParent !== null; }).length;
  }
  // คะแนนความแน่น: แถวตาราง/การ์ดรายการนับ 1 ช่องกรอกนับ 2 (ฟอร์มต้องใช้สมาธิกว่าการอ่าน)
  function densityLevel() {
    var score = visible('tbody tr, article') + 2 * visible('input:not([type=hidden]):not([type=checkbox]):not([type=radio]), select, textarea');
    return score <= 12 ? 'full' : score <= 40 ? 'light' : 'minimal';
  }
  // ฟอร์มบันทึก (POST) ตั้งแต่ 4 ช่อง = หน้ากรอกงาน ไม่เกิน light -- นับ select ที่ custom_select.js ซ่อนไว้ด้วย
  function postFields() {
    return Array.prototype.filter.call(root.querySelectorAll(
      'form[method=post] input:not([type=hidden]):not([type=checkbox]):not([type=radio]), form[method=post] select, form[method=post] textarea'
    ), function (el) { return el.offsetParent !== null || el.hasAttribute('data-custom-select'); }).length;
  }
  var level = document.body.getAttribute('data-festival-level');
  if (['full', 'light', 'minimal'].indexOf(level) < 0) {
    level = densityLevel();
    if (level === 'full' && postFields() >= 4) level = 'light';
  }
  document.documentElement.setAttribute('data-festival', key);
  document.documentElement.setAttribute('data-festival-level', level);

  // ของตกแต่งมุมขวาบนห้ามทับปุ่ม/ช่องกรอก (เช่น "+ เพิ่มมิเตอร์ใหม่" ข้างหัวข้อ) -- ทับเมื่อไรลดเป็น light
  var decor = document.querySelector('[data-festival-decor]');
  if (decor && level === 'full' && decor.offsetParent !== null) {
    var box = decor.getBoundingClientRect();
    var hit = Array.prototype.some.call(root.querySelectorAll('a[href], button, input, select, textarea'), function (el) {
      var r = el.getBoundingClientRect();
      return el.offsetParent !== null && r.left < box.right && r.right > box.left && r.top < box.bottom && r.bottom > box.top;
    });
    if (hit) { level = 'light'; document.documentElement.setAttribute('data-festival-level', level); }
  }
  if (decor && level === 'full') decor.innerHTML = '<svg viewBox="0 0 420 140" width="100%" height="100%" focusable="false">' + DEFS + f.art() + '</svg>';

  // ---- ของลอยผ่าน "หลัง" เนื้อหา (ชั้น z-index -1 ใต้การ์ด) เห็นเฉพาะช่องว่าง/ขอบหน้า ไม่บังข้อมูล
  // หน้าข้อมูลเยอะยิ่งน้อยชิ้น -- ตั้งลดการเคลื่อนไหวไว้ = ไม่แสดงเลย
  var layer = document.querySelector('[data-festival-fall]');
  if (FALL[key] && layer && !still) layer.innerHTML = fallHTML(FALL[key], { full: 20, light: 16, minimal: 12 }[level] || 12);

  // ---- บินผ่านหนึ่งครั้งตอนเปิดหน้า (ตัวเล็กของเทศกาลนั้น เช่น ซานต้าบนรถเลื่อน) ~4 วินาทีแล้วลบทิ้ง
  // shortcut: จำต่อหน้าใน sessionStorage -- เปิดหน้าเดิมซ้ำในแท็บเดียวกันไม่บินอีก ปิดแท็บแล้วเริ่มใหม่
  var flyKey = 'cms.flyby.' + key + location.pathname, flown = false;
  try { flown = sessionStorage.getItem(flyKey) === '1'; sessionStorage.setItem(flyKey, '1'); } catch (e) {}
  if (!still && !flown && f.mini) {
    var fly = document.createElement('div');
    fly.className = 'festival-flyby';
    fly.setAttribute('aria-hidden', 'true');
    fly.innerHTML = '<svg viewBox="0 0 120 48" width="100%" height="100%" focusable="false">' + DEFS + f.mini() + '</svg>';
    fly.addEventListener('animationend', function (e) { if (e.target === fly) fly.remove(); });
    document.body.appendChild(fly);
  }
})();
