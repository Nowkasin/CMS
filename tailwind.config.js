// สร้าง static/meters/css/tailwind.css แทน Tailwind Play CDN (เซิร์ฟเวอร์ไม่ต้องพึ่งอินเทอร์เน็ต)
// สร้างใหม่ทุกครั้งที่เพิ่ม class ใน template/JS/Python:  .\tools\build_css.ps1
// ค่าสีและฟอนต์เดิมเคยอยู่ใน tailwind.config ของ base.html -- แก้ Theme ที่นี่ที่เดียว
/** @type {import('tailwindcss').Config} */
module.exports = {
  content: [
    './templates/**/*.html',
    './static/meters/js/**/*.js',
    // view/service บางตัวส่งชื่อ class ให้ template (เช่น สีป้ายสถานะ)
    './meters/**/*.py',
  ],
  // partials/meter_panel.html และ reading_inputs.html ประกอบชื่อสีจาก tone="sky|amber"
  safelist: [
    { pattern: /^text-(sky|amber)-800$/ },
    { pattern: /^border-(sky|amber)-500$/, variants: ['focus'] },
    { pattern: /^ring-(sky|amber)-200$/, variants: ['focus'] },
  ],
  theme: {
    extend: {
      colors: {
        brand: {
          50: '#ECFBF5', 100: '#D1F5E6', 500: '#006767',
          // 600 = hover ของปุ่มหลัก: เขียวหัวเป็ดเข้มกว่า 500 (ขาวบนพื้น 9.41:1) -- เดิม #0C8F5E อ่อนกว่า 500 ได้แค่ 4.11:1
          600: '#004F4F', 700: '#0A7A4F',
        },
        // ม่วงไทเรียน (สีย้อมจากหอยทะเล หายากที่สุดในโลกโบราณ) -- ใช้กับป้ายผู้ดูแลระบบเท่านั้น
        tyrian: { 500: '#8F1457', 600: '#66023C' },
      },
      // ผิวเคลือบเงาของป้ายผู้ดูแลระบบ: แสงสะท้อนครึ่งบนทับม่วงไทเรียน + ขอบในสว่างบน/เข้มล่าง
      backgroundImage: {
        'tyrian-gloss': 'linear-gradient(to bottom, rgb(255 255 255 / .21), rgb(255 255 255 / .06) 48%, transparent 52%), linear-gradient(to right, #66023C, #8F1457, #66023C)',
      },
      boxShadow: {
        'tyrian-gloss': 'inset 0 1px 0 rgb(255 255 255 / .22), inset 0 -2px 3px rgb(0 0 0 / .35), 0 1px 4px rgb(102 2 60 / .5)',
      },
      fontFamily: {
        sans: ['Prompt', 'sans-serif'],
      },
      // แสงวาบกวาดผ่านป้ายผู้ดูแลระบบ (partials/top_nav.html) -- กวาด 40% ของรอบ แล้วพัก
      keyframes: {
        shine: {
          '0%': { transform: 'translateX(0) skewX(-12deg)' },
          '40%, 100%': { transform: 'translateX(400%) skewX(-12deg)' },
        },
      },
      animation: {
        shine: 'shine 3.5s ease-in-out infinite',
      },
    },
  },
};
