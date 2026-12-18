"""
สร้างกฎสีโหมดกลางคืน (html.dark) จาก class สีที่ใช้จริงใน Template / JS / Python
เขียนลงช่วง DARK-MODE:BEGIN..END ใน tools/tailwind.input.css -- tools/build_css.ps1 เรียกก่อน build ทุกครั้ง
จึงไม่ต้องจำเพิ่มกฎเองเมื่อมี class สีใหม่ (เดิมเขียนมือเฉพาะ class ที่ใช้บ่อย หน้าที่ใช้สีอื่นจึงตัวอักษรกลืนพื้น)

หลักการแปลง (พื้นมืด #0b1220 / การ์ด #111827):
- พื้นอ่อน (50-200, white)  -> สีโปร่งของเฉด 500 หรือเทาเข้ม
- ข้อความเข้ม (600-950)       -> เฉด 200-300 ของสีเดียวกัน
- เส้นขอบ/ring/divide อ่อน     -> สีโปร่งของเฉด 500
- gradient อ่อน (from/to)     -> สีโปร่งเหมือนพื้น
สีเข้ม (ปุ่ม bg-*-500 ขึ้นไป) และข้อความอ่อน (50-500 ยกเว้น brand-500 ที่เข้มเกิน) คงเดิม เพราะอ่านได้บนพื้นมืดอยู่แล้ว
"""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent
INPUT = ROOT / 'tools' / 'tailwind.input.css'
BEGIN, END = '/* DARK-MODE:BEGIN (สร้างโดย tools/dark_mode_css.py ห้ามแก้มือ) */', '/* DARK-MODE:END */'

# เฉด 500 (RGB) ของแต่ละสี -- brand ใช้เขียวมรกตให้สว่างพอบนพื้นมืด (#006767 มืดเกินไป)
HUE = {
    'red': (239, 68, 68), 'rose': (244, 63, 94), 'orange': (249, 115, 22), 'amber': (245, 158, 11),
    'yellow': (234, 179, 8), 'green': (34, 197, 94), 'emerald': (16, 185, 129), 'teal': (20, 184, 166),
    'cyan': (6, 182, 212), 'sky': (14, 165, 233), 'blue': (59, 130, 246), 'indigo': (99, 102, 241),
    'violet': (139, 92, 246), 'purple': (168, 85, 247), 'pink': (236, 72, 153), 'brand': (16, 185, 129),
}
# ข้อความ: เฉด 300 (สำหรับ 600-700) และ 200 (สำหรับ 800-950)
TEXT_300 = {
    'red': '#fca5a5', 'rose': '#fda4af', 'orange': '#fdba74', 'amber': '#fcd34d', 'yellow': '#fde047',
    'green': '#86efac', 'emerald': '#6ee7b7', 'teal': '#5eead4', 'cyan': '#67e8f9', 'sky': '#7dd3fc',
    'blue': '#93c5fd', 'indigo': '#a5b4fc', 'violet': '#c4b5fd', 'purple': '#d8b4fe', 'pink': '#f9a8d4',
    'brand': '#6ee7b7',
}
TEXT_200 = {
    'red': '#fecaca', 'rose': '#fecdd3', 'orange': '#fed7aa', 'amber': '#fde68a', 'yellow': '#fef08a',
    'green': '#bbf7d0', 'emerald': '#a7f3d0', 'teal': '#99f6e4', 'cyan': '#a5f3fc', 'sky': '#bae6fd',
    'blue': '#bfdbfe', 'indigo': '#c7d2fe', 'violet': '#ddd6fe', 'purple': '#e9d5ff', 'pink': '#fbcfe8',
    'brand': '#a7f3d0',
}
NEUTRAL = ('gray', 'slate', 'zinc', 'neutral', 'stone')
NEUTRAL_BG = {'white': (17, 24, 39), '50': (23, 32, 51), '100': (31, 41, 55), '200': (55, 65, 81)}
NEUTRAL_TEXT = {'950': '#f9fafb', '900': '#f3f4f6', '800': '#e5e7eb', '700': '#d1d5db', '600': '#c0c6cf',
                '500': '#9ca3af', '400': '#8b93a1', '300': '#6b7280'}
NEUTRAL_LINE = {'white': (31, 41, 55), '50': (26, 35, 51), '100': (31, 41, 55), '200': (45, 55, 72), '300': (75, 85, 99)}
# กรอบที่ตั้งใจเป็นสีกลางวันเสมอ (มีสีของตัวเองใน <style>): ภาพสาธิตและแถบขั้นตอนใต้ภาพในคู่มือ และกระดาษใบแจ้งหนี้
# กฎแปลงสีต้องข้ามของข้างใน ไม่งั้นพื้นกลายเป็นมืดแต่ข้อความในกรอบยังเข้ม -> ตัวอักษรหาย
LIGHT_ISLANDS = ('.demo', '.demo-caps', '.invoice-sheet')
SKIP = ':not(' + ', '.join(f'{c} *' for c in LIGHT_ISLANDS) + ')'
TINT_ALPHA = {'50': .12, '100': .2, '200': .3}
LINE_ALPHA = {'50': .18, '100': .25, '200': .35, '300': .45}

# prefix ของ Tailwind -> ส่วนท้าย selector (group-hover แยกทำ) prefix อื่น (sm:, print:, ...) ข้าม
STATE = {
    '': '', 'hover': ':hover', 'focus': ':focus', 'focus-visible': ':focus-visible', 'focus-within': ':focus-within',
    'active': ':active', 'disabled': ':disabled', 'read-only': ':read-only', 'placeholder': '::placeholder',
    'aria-pressed': '[aria-pressed="true"]', 'group-hover': '',
    # ปุ่มสลับแบบ radio (หน่วยงาน / CT ในฟอร์มมิเตอร์) -- เดิมไม่แปลง ช่องที่เลือกพื้นขาวตัวอักษรขาว มองไม่เห็น
    'has-[:checked]': ':has(:checked)',
    # ตัวหนาในขั้นตอนคู่มือ (help.html: [&_b]:text-gray-900) -- เดิมไม่แปลง คำที่เน้นเป็นสีดำบนพื้นมืด มองไม่เห็น
    '[&_b]': ' b',
}
CLASS = re.compile(
    r'(?<![\w\-\[/])((?:has-\[:checked\]:|\[&_b\]:|[a-z\-]+:)?(bg|text|border|ring|divide|from|to)-'
    r'(white|(' + '|'.join(list(HUE) + list(NEUTRAL)) + r')-(\d{2,3}))(?:/(\d{1,3}))?)(?![\w\-\]])'
)


def rgba(rgb, alpha):
    return f'rgb({rgb[0]} {rgb[1]} {rgb[2]} / {round(alpha, 3)})'


def value(kind, hue, shade, alpha):
    """คืน (property, ค่า) ของ class ในโหมดกลางคืน หรือ None ถ้าคงสีเดิม"""
    neutral = hue in NEUTRAL or hue is None
    key = 'white' if hue is None else shade
    if kind in ('bg', 'from', 'to'):
        if neutral and key in NEUTRAL_BG:
            color = rgba(NEUTRAL_BG[key], alpha)
        elif not neutral and shade in TINT_ALPHA:
            color = rgba(HUE[hue], TINT_ALPHA[shade] * alpha)
        else:
            return None
        if kind == 'bg':
            return 'background-color', color
        return f'--tw-gradient-{kind}', f'{color} var(--tw-gradient-{kind}-position)'
    if kind == 'text':
        if hue is None:
            return None
        if neutral:
            color = NEUTRAL_TEXT.get(shade)
        elif shade in ('600', '700') or (hue == 'brand' and shade == '500'):
            color = TEXT_300[hue]
        elif shade in ('800', '900', '950'):
            color = TEXT_200[hue]
        else:
            return None
        return ('color', color) if color else None
    # border / ring / divide
    if neutral and key in NEUTRAL_LINE:
        color = rgba(NEUTRAL_LINE[key], alpha)
    elif not neutral and shade in LINE_ALPHA:
        color = rgba(HUE[hue], LINE_ALPHA[shade] * alpha)
    else:
        return None
    return ('--tw-ring-color' if kind == 'ring' else 'border-color'), color


def escape(cls):
    return re.sub(r'([:/\[\]#.&])', r'\\\1', cls)


def rules_for(classes):
    # พื้นสีเข้ม/ทึบ (เฉด 300 ขึ้นไป) ไม่ถูกแปลง ข้อความบนพื้นนั้น (และในนั้น) จึงต้องคงสีเดิม
    # เช่นป้ายทอง "ผู้ดูแลระบบ" (from-amber-300 + text-amber-900) ถ้าแปลงข้อความเป็นสีอ่อนจะกลืนพื้น
    strong = sorted('.' + escape(full) for full, kind, color, hue, shade, alpha in classes
                    if ':' not in full and kind in ('bg', 'from', 'to') and hue
                    and shade not in ('white', '50', '100', '200') and (not alpha or int(alpha) >= 50))
    keep_text = f':not({", ".join(strong + [c + " *" for c in strong])})' if strong else ''
    out = []
    for full, kind, _, hue, shade, alpha in sorted(classes):
        prefix = full.rsplit(':', 1)[0] if ':' in full else ''
        if prefix not in STATE:
            continue
        hv = value(kind, hue, shade, (int(alpha) / 100) if alpha else 1)
        if prefix == 'has-[:checked]' and kind == 'bg' and hue is None:
            # ช่องที่เลือกต้องสว่างกว่าราง (bg-gray-100 -> เทาเข้ม) ไม่ใช่มืดกว่าแบบการ์ด
            hv = ('background-color', rgba(NEUTRAL_BG['200'], 1))
        if not hv:
            continue
        sel = '.' + escape(full) + SKIP + (keep_text if kind == 'text' else '') + STATE[prefix]
        if prefix == 'group-hover':
            sel = '.group:hover ' + sel
        if kind == 'divide':
            sel += ' > :not([hidden]) ~ :not([hidden])'
        out.append(f'  html.dark {sel} {{ {hv[0]}: {hv[1]}; }}')
    return out


def scan():
    found = set()
    paths = list((ROOT / 'templates').rglob('*.html')) + list((ROOT / 'static' / 'meters' / 'js').rglob('*.js'))
    paths += [p for p in (ROOT / 'meters').rglob('*.py') if 'tests' not in p.parts]
    for path in paths:
        # ภาพสาธิตในคู่มือตั้งใจให้เหมือนหน้าจอจริง (สีกลางวัน)
        if path.name == 'help_demo.html':
            continue
        for m in CLASS.finditer(path.read_text(encoding='utf-8')):
            full, kind, color, hue, shade, alpha = m.groups()
            found.add((full, kind, color, hue if color != 'white' else None, shade or 'white', alpha))
    return found


def main():
    css = INPUT.read_text(encoding='utf-8')
    islands = ', '.join(f'html.dark {c}' for c in LIGHT_ISLANDS)
    base = f'  {islands} {{ color-scheme: light; color: #111827; }}'
    block = '\n'.join([BEGIN, '@media screen {', base, *rules_for(scan()), '}', END])
    pattern = re.compile(re.escape(BEGIN) + r'.*?' + re.escape(END), re.S)
    css = pattern.sub(lambda _: block, css) if pattern.search(css) else css.rstrip() + '\n\n' + block + '\n'
    INPUT.write_text(css, encoding='utf-8', newline='\n')
    print(f'dark mode: {block.count(chr(10)) - 3} rules')


if __name__ == '__main__':
    main()
