"""
ทะเบียนมิเตอร์ / พื้นที่ย่อย / เลขอ่านรายรอบ -- query ของหน้าแดชบอร์ด หน้าจัดการมิเตอร์
และหน้าแก้ไขมิเตอร์ (การนำเข้าจาก Excel แยกไปอยู่ที่ meter_import.py)
"""
from .billing import (apply_reading_billing, owner_filter_sql, owner_in_sql, owner_unit_of,
                      parse_loss_settings, save_meter_billing_settings)
from .db import get_db_connection
from .meter_import import check_reading_overlap, sp_meter_reading_save, sp_meter_save
from .sql_utils import _to_sql_like_pattern


def fetch_subareas(search=None, type_filter=None, owner_units=None):
    """
    owner_units: หน่วยงานของมิเตอร์ที่ผู้ใช้เห็น (permissions.owner_scope) None = ทั้งหมด
      แสดงเฉพาะพื้นที่ที่มิเตอร์ทุกตัวเป็นของหน่วยงานที่เห็น -- พื้นที่ที่มีมิเตอร์สองหน่วยงานปนกันเห็นเฉพาะผู้ดูแล
      เพราะหน้าแก้ไขพื้นที่สร้างมิเตอร์ใหม่ได้ ถ้าซ่อนแค่บางตัวผู้ใช้อาจสร้างมิเตอร์ซ้ำกับตัวที่มองไม่เห็น

    1 แถว = 1 พื้นที่ย่อยที่มีมิเตอร์ลงทะเบียนอยู่ -- เป็นชุดข้อมูลที่ตารางหน้า dashboard ใช้แสดง

    type_filter: '9' = เฉพาะพื้นที่ที่มีมิเตอร์น้ำ, '8' = เฉพาะที่มีมิเตอร์ไฟฟ้า, อื่นๆ = ไม่กรอง
      กรองด้วย "จำนวนมิเตอร์ของประเภทนั้น > 0" ไม่ใช่ "มีเลขมิเตอร์" เพราะมิเตอร์ที่ยัง
      รอ Gen เลขจะมี Meter_no เป็น NULL แต่ก็ถือว่าพื้นที่นั้นมีมิเตอร์ประเภทนั้นแล้ว

    search: ค้นได้จากเลขที่สัญญา / รหัสลูกหนี้ / ชื่อลูกหนี้ / เลขมิเตอร์ / รหัส+ชื่อพื้นที่ย่อย
      ให้ตรงกับที่ช่องค้นหาบนหน้าจอโฆษณาไว้ (เดิมกรองแต่ Contract_code อย่างเดียว
      ค้นชื่อลูกหนี้หรือเลขมิเตอร์แล้วได้ 0 แถวทุกครั้ง)
      ใช้ MAX(CASE WHEN ... THEN 1 ELSE 0 END) = 1 เพราะต้องการความหมายว่า
      "มีมิเตอร์ตัวใดตัวหนึ่งในกลุ่มนี้ที่ตรงคำค้น" -- MAX(m.Meter_no) LIKE ? จะเทียบแค่
      เลขมิเตอร์ตัวที่มากที่สุดในกลุ่ม ตัวอื่นในพื้นที่เดียวกันจะค้นไม่เจอ
    """
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        sql = """
            SELECT
                m.Location_id,
                m.Area_id,
                m.SubArea_id,
                s.SubArea_name,
                MAX(CASE WHEN m.Meter_type_cd = 9 THEN m.Meter_no END) AS water_meter_no,
                MAX(CASE WHEN m.Meter_type_cd = 8 THEN m.Meter_no END) AS electric_meter_no,
                COUNT(CASE WHEN m.Meter_type_cd = 9 THEN 1 END) AS water_meter_count,
                COUNT(CASE WHEN m.Meter_type_cd = 8 THEN 1 END) AS electric_meter_count,
                MAX(c.Contract_id) AS contract_id,
                MAX(c.Contract_code) AS contract_code,
                MAX(cu.Customer_id) AS customer_id,
                MAX(cu.CompanyName) AS customer_name
            FROM Contract_meter_ms m
            LEFT JOIN Contract_location_subarea_ms s ON s.SubArea_id = m.SubArea_id
            -- สัญญาล่าสุดต่อมิเตอร์ (เปลี่ยนผู้เช่ากลางรอบ มิเตอร์ผูกสองสัญญา) ไม่งั้นนับมิเตอร์ซ้ำและ MAX ปนชื่อสองราย
            LEFT JOIN (SELECT Meter_id, MAX(Contract_id) AS Contract_id FROM Contract_meter_tr
                       WHERE UseOrNot = 1 GROUP BY Meter_id) t ON t.Meter_id = m.Meter_id
            LEFT JOIN Contract_hrd_tr c ON c.Contract_id = t.Contract_id
            -- Contract_customer_tr.Contract_id เป็น nvarchar(50) แต่ Contract_hrd_tr.Contract_id
            -- เป็น int -- ถ้า join ตรงๆ SQL Server จะ implicit convert ฝั่ง nvarchar เป็น int
            -- แล้วพังทั้ง query ทันทีที่มีแถวไหนเก็บค่าที่แปลงไม่ได้ (ว่าง/มีตัวอักษร/มี CR LF ติดมา)
            -- TRY_CONVERT ทำให้แถวนั้นกลายเป็น NULL (คือหาลูกหนี้ไม่เจอ) แทนที่จะทำให้หน้าจอล่ม
            LEFT JOIN Contract_customer_tr cu
                   ON TRY_CONVERT(int, REPLACE(REPLACE(cu.Contract_id, CHAR(13), ''), CHAR(10), ''))
                      = c.Contract_id
            -- ต้องกรอง UseOrNot = 1 ให้ตรงกับที่อื่นบนหน้าเดียวกัน: การ์ดสถิติ
            -- (fetch_dashboard_stats) และหน้าแก้ไขมิเตอร์ (fetch_subarea_meters) กรอง
            -- UseOrNot = 1 ทั้งคู่ เดิมฟังก์ชันนี้ไม่กรองเลย จึงนับมิเตอร์ที่ปิดใช้งานรวมด้วย
            -- (52 ตัว vs 50 ตัว) และ MAX(Meter_no) อาจหยิบเลขของมิเตอร์ที่เลิกใช้แล้วมาโชว์
            -- ทำให้ตารางแสดงเลขมิเตอร์ที่หน้าแก้ไขบอกว่า "ยังไม่มีมิเตอร์"
            WHERE m.UseOrNot = 1
            GROUP BY m.Location_id, m.Area_id, m.SubArea_id, s.SubArea_name
        """
        params = []
        having = []
        if owner_units is not None:
            owner_expr, params = owner_in_sql('m.Owner_unit', owner_units)
            having.append(f"SUM(CASE WHEN {owner_expr} THEN 0 ELSE 1 END) = 0")
        if search:
            # ห้ามใส่ ESCAPE '[' -- _to_sql_like_pattern หนีอักขระพิเศษด้วย character class
            # แบบ [%] [_] [[] อยู่แล้ว ถ้าตั้ง '[' เป็น escape char ด้วย '[%' จะกลายเป็น % ตัวจริง
            # แล้วตามด้วย ']' ที่ต้องมีในข้อมูลจริง ค้นหา '50%' จึงไปหา '50%]' แทน
            having.append("""MAX(CASE WHEN
                    c.Contract_code LIKE ? OR
                    cu.Customer_id  LIKE ? OR
                    cu.CompanyName  LIKE ? OR
                    m.Meter_no      LIKE ? OR
                    m.SubArea_id    LIKE ? OR
                    s.SubArea_name  LIKE ?
                THEN 1 ELSE 0 END) = 1""")
            params += [_to_sql_like_pattern(search)] * 6
        if type_filter == '9':
            having.append("COUNT(CASE WHEN m.Meter_type_cd = 9 THEN 1 END) > 0")
        elif type_filter == '8':
            having.append("COUNT(CASE WHEN m.Meter_type_cd = 8 THEN 1 END) > 0")
        if having:
            sql += " HAVING " + " AND ".join(having)
        sql += " ORDER BY m.Location_id, m.Area_id, m.SubArea_id"

        cursor.execute(sql, params)
        columns = [c[0] for c in cursor.description]
        rows = [dict(zip(columns, row)) for row in cursor.fetchall()]
        # ข้อมูลจริงมีชื่อที่ลงท้ายด้วยช่องว่าง/ขึ้นบรรทัดใหม่ติดมา (SubArea_name ของ A11
        # ลงท้ายด้วย '\n\n') ทำให้แถวในตารางสูงไม่เท่ากัน -- ตัดให้เรียบเหมือนที่ fetch_meters ทำ
        for r in rows:
            if r.get('SubArea_name'):
                r['SubArea_name'] = ' '.join(str(r['SubArea_name']).split())
        return rows
    finally:
        conn.close()


def fetch_latest_amounts(subarea_ids):
    """
    ยอดค่าน้ำ/ค่าไฟของรอบบิลล่าสุดที่มีเลขอ่าน ต่อพื้นที่ย่อย (คอลัมน์ "ยอดรอบล่าสุด" บนแดชบอร์ด)
    คืน {SubArea_id: {'year', 'month', 'water', 'electric', 'unbilled', 'water_reading', 'electric_reading'}}
      water/electric = ผลรวม Amount ของมิเตอร์ประเภทนั้น (None = ไม่มีมิเตอร์ประเภทนั้นหรือยังคิดยอดไม่ได้)
      unbilled = จำนวนแถวรอบนั้นที่ยังไม่ตั้งหนี้ SAP
      *_reading = (เลขก่อน, เลขหลัง) หรือ None เมื่อรอบนั้นไม่มีเลขอ่าน หรือมีหลายมิเตอร์ (รวมเลขข้ามเครื่องไม่ได้)
    """
    ids = sorted({str(s) for s in subarea_ids if s})
    if not ids:
        return {}
    placeholders = ','.join('?' for _ in ids)
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            f"""
            WITH x AS (
                SELECT m.SubArea_id, r.Meter_id, r.Billing_year_be * 100 + r.Billing_month AS p,
                       m.Meter_type_cd, r.Amount, r.Contract_fi_doc, r.Reading_before, r.Reading_after
                FROM dbo.Contract_meter_reading_tr r
                INNER JOIN dbo.Contract_meter_ms m ON m.Meter_id = r.Meter_id
                WHERE m.UseOrNot = 1 AND m.SubArea_id IN ({placeholders})
            ), latest AS (
                SELECT SubArea_id, MAX(p) AS p FROM x GROUP BY SubArea_id
            )
            SELECT x.SubArea_id, x.p,
                   SUM(CASE WHEN x.Meter_type_cd = 9 THEN x.Amount END) AS water,
                   SUM(CASE WHEN x.Meter_type_cd = 8 THEN x.Amount END) AS electric,
                   SUM(CASE WHEN x.Contract_fi_doc IS NULL THEN 1 ELSE 0 END) AS unbilled,
                   COUNT(DISTINCT CASE WHEN x.Meter_type_cd = 9 THEN x.Meter_id END) AS water_n,
                   MIN(CASE WHEN x.Meter_type_cd = 9 THEN x.Reading_before END) AS water_before,
                   MAX(CASE WHEN x.Meter_type_cd = 9 THEN x.Reading_after END) AS water_after,
                   COUNT(DISTINCT CASE WHEN x.Meter_type_cd = 8 THEN x.Meter_id END) AS electric_n,
                   MIN(CASE WHEN x.Meter_type_cd = 8 THEN x.Reading_before END) AS electric_before,
                   MAX(CASE WHEN x.Meter_type_cd = 8 THEN x.Reading_after END) AS electric_after
            FROM x INNER JOIN latest l ON l.SubArea_id = x.SubArea_id AND l.p = x.p
            GROUP BY x.SubArea_id, x.p
            """,
            *ids,
        )
        return {
            str(sub).strip(): {'year': p // 100, 'month': p % 100, 'water': water, 'electric': electric,
                               'unbilled': unbilled,
                               'water_reading': (w_before, w_after) if w_n == 1 else None,
                               'electric_reading': (e_before, e_after) if e_n == 1 else None}
            for (sub, p, water, electric, unbilled,
                 w_n, w_before, w_after, e_n, e_before, e_after) in cursor.fetchall()
        }
    finally:
        conn.close()


def fetch_subarea_options(include_subarea_id=None):
    """
    พื้นที่ย่อย "ทั้งหมด" ใน master สำหรับ dropdown เลือกพื้นที่ในฟอร์มเพิ่ม/แก้ไขมิเตอร์

    ต้องเป็นฟังก์ชันแยกจาก fetch_subareas() -- fetch_subareas() ขึ้นต้นด้วย
    FROM Contract_meter_ms จึงคืนเฉพาะพื้นที่ "ที่มีมิเตอร์อยู่แล้ว" (13 จาก 469 แห่ง)
    ใช้เป็น dropdown ของหน้าเพิ่มมิเตอร์ไม่ได้ เพราะทำให้เพิ่มมิเตอร์ให้พื้นที่ใหม่ไม่ได้เลย
    (ต้องมีมิเตอร์อยู่แล้วจึงจะเลือกพื้นที่นั้นได้ = ไก่กับไข่)

    คืนค่าเป็นรายการกลุ่มพร้อมใช้ทำ <optgroup>:
        [{'label': '<สถานที่> › <พื้นที่>', 'items': [{...}, ...]}, ...]
    เพราะ 469 ตัวเลือกใน select เดียวแบนๆ หาไม่เจอ -- จัดกลุ่มตามสถานที่/พื้นที่ให้ไล่ดูได้

    include_subarea_id: พื้นที่ที่ถูกเลือกอยู่ตอนนี้ -- ต้องอยู่ในรายการเสมอแม้จะถูกปิดใช้งาน
    ใน master (UseOrNot = '0') ไม่งั้นเปิดหน้าแก้ไขมิเตอร์ของพื้นที่นั้นแล้ว dropdown จะ
    ไม่มีค่าเดิมให้เลือก กดบันทึกจะกลายเป็น "กรุณาเลือกพื้นที่ย่อย" ทั้งที่ผู้ใช้ไม่ได้แก้อะไร
    """
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        # UseOrNot ของตารางนี้เป็น nvarchar(1) ('1'/'0'/NULL) ไม่ใช่ bit -- เทียบเป็นสตริง
        # แถวที่เป็น NULL (มี 3 แถว) ไม่ฟันธงว่าปิดใช้งาน จึงยังแสดงไว้ ดีกว่าซ่อนไปเงียบๆ
        cursor.execute(
            """
            SELECT s.Location_id, s.Area_id, s.SubArea_id, s.SubArea_name, s.UseOrNot,
                   l.Location_name, a.Area_name, mc.meter_count
            FROM dbo.Contract_location_subarea_ms s
            LEFT JOIN dbo.Contract_location_ms l
                   ON l.Location_id = s.Location_id
            LEFT JOIN dbo.Contract_location_area_ms a
                   ON a.Location_id = s.Location_id AND a.Area_id = s.Area_id
            OUTER APPLY (
                SELECT COUNT(*) AS meter_count
                FROM dbo.Contract_meter_ms m
                WHERE m.SubArea_id = s.SubArea_id AND m.UseOrNot = 1
            ) mc
            WHERE s.UseOrNot IS NULL OR s.UseOrNot <> '0' OR s.SubArea_id = ?
            ORDER BY l.Location_name, a.Area_name, s.SubArea_id
            """,
            include_subarea_id,
        )
        columns = [c[0] for c in cursor.description]
        rows = [dict(zip(columns, r)) for r in cursor.fetchall()]

        groups = []
        for r in rows:
            # ข้อมูลจริงมีช่องว่าง/ขึ้นบรรทัดใหม่ติดท้ายชื่อ (เช่น Area_name ของ A ลงท้ายด้วย
            # ช่องว่าง, SubArea_name ของ A11 ลงท้ายด้วย '\n\n') -- ตัดให้เรียบก่อนเอาไปทำ label
            for key in ('Location_name', 'Area_name', 'SubArea_name'):
                if r.get(key):
                    r[key] = ' '.join(str(r[key]).split())
            r['is_inactive'] = (r.get('UseOrNot') == '0')
            # 12 พื้นที่ย่อยหาแถวใน Contract_location_area_ms ไม่เจอ -> ไม่มีชื่อพื้นที่
            # ใช้รหัสพื้นที่แทนไปก่อน ดีกว่าขึ้น label ว่าง แล้วไม่รู้ว่ากลุ่มนี้คือที่ไหน
            area_label = r.get('Area_name') or r.get('Area_id') or '-'
            label = f"{r.get('Location_name') or r.get('Location_id') or '-'} › {area_label}"
            if not groups or groups[-1]['label'] != label:
                groups.append({'label': label, 'items': []})
            groups[-1]['items'].append(r)
        return groups
    finally:
        conn.close()


def fetch_contract_meter_detail(contract_id=None, contract_code=None):
    """
    มิเตอร์ทั้งหมดที่ผูกกับสัญญาหนึ่ง -- ใช้ในหน้ายกเลิกสัญญา

    sp_Contract_Meter_SelectByContract คืนแต่ Location_id / Area_id ซึ่งเป็นรหัสล้วน
    (เช่น 'L01', 'A3') อ่านบนหน้าจอไม่รู้ว่าที่ไหน จึงเติมชื่อสถานที่/พื้นที่ให้ด้วย
    ยังเรียก SP เดิมเป็นตัวหา "มิเตอร์ของสัญญานี้" อยู่ (ไม่เขียน join ใหม่ซ้ำ)
    แล้วค่อย lookup ชื่อแยกอีก query เดียวจากรหัสที่ได้มา

    เหตุผลที่ lookup แยกไม่ join รวด: ผล SP เป็น result set ที่ join ต่อตรงๆ ใน SQL ไม่ได้
    (ต้องผ่าน temp table) ซึ่งซับซ้อนกว่าโดยไม่ได้อะไรเพิ่ม -- จำนวนพื้นที่ต่อสัญญามีไม่มาก
    """
    if contract_id is None and contract_code is None:
        raise ValueError('ต้องระบุ contract_id หรือ contract_code อย่างใดอย่างหนึ่ง')

    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            "EXEC dbo.sp_Contract_Meter_SelectByContract @Contract_id = ?, @Contract_code = ?",
            contract_id, contract_code,
        )
        columns = [c[0] for c in cursor.description]
        rows = [dict(zip(columns, row)) for row in cursor.fetchall()]
        if not rows:
            return rows

        # ชื่อสถานที่ (1 query ครอบคลุมทุกแถว) -- คีย์เป็น Location_id
        location_ids = {r.get('Location_id') for r in rows if r.get('Location_id')}
        location_names = {}
        if location_ids:
            ph = ','.join('?' for _ in location_ids)
            cursor.execute(
                f"SELECT Location_id, Location_name FROM dbo.Contract_location_ms "
                f"WHERE Location_id IN ({ph})",
                *location_ids,
            )
            location_names = {r[0]: r[1] for r in cursor.fetchall()}

        # ชื่อพื้นที่ -- คีย์เป็น (Location_id, Area_id) เพราะ Area_id ซ้ำได้ข้ามสถานที่
        area_pairs = {(r.get('Location_id'), r.get('Area_id'))
                      for r in rows if r.get('Location_id') and r.get('Area_id')}
        area_names = {}
        if area_pairs:
            conds = ' OR '.join('(Location_id = ? AND Area_id = ?)' for _ in area_pairs)
            params = [v for pair in area_pairs for v in pair]
            cursor.execute(
                f"SELECT Location_id, Area_id, Area_name FROM dbo.Contract_location_area_ms "
                f"WHERE {conds}",
                *params,
            )
            area_names = {(r[0], r[1]): r[2] for r in cursor.fetchall()}

        for r in rows:
            r['Location_name'] = location_names.get(r.get('Location_id'))
            r['Area_name'] = area_names.get((r.get('Location_id'), r.get('Area_id')))
            # ข้อมูลจริงมีชื่อที่ลงท้ายด้วยช่องว่าง/ขึ้นบรรทัดใหม่ติดมา (เช่น SubArea_name ของ A11
            # ลงท้ายด้วย '\n\n') ทำให้แสดงบนตารางเพี้ยน -- ตัดให้เรียบเหมือนที่ fetch_meters ทำ
            for key in ('Location_name', 'Area_name', 'SubArea_name'):
                if r.get(key):
                    r[key] = ' '.join(str(r[key]).split())
        return rows
    finally:
        conn.close()


def fetch_subarea_meters(subarea_id, owner_units=None):
    """
    ดึงข้อมูลพื้นที่ + มิเตอร์น้ำ/ไฟที่มีอยู่ (ถ้ามี)
    owner_units: หน่วยงานที่ผู้ใช้เห็น (None = ทั้งหมด) -- ถ้ามีมิเตอร์ของหน่วยงานอื่นในพื้นที่นี้คืน None
      (หน้าแก้ไขพื้นที่สร้างมิเตอร์ใหม่ได้ ซ่อนแค่บางตัวจะทำให้สร้างซ้ำ -- กติกาเดียวกับ fetch_subareas)
    """
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT s.Location_id, s.Area_id, s.SubArea_id, s.SubArea_name,
                   a.Area_name, l.Location_name
            FROM dbo.Contract_location_subarea_ms s
            -- Area_id ซ้ำได้ข้ามสถานที่ ต้อง join ด้วย Location_id คู่กันเสมอ (เหมือน fetch_meters)
            LEFT JOIN dbo.Contract_location_area_ms a
                   ON a.Location_id = s.Location_id AND a.Area_id = s.Area_id
            LEFT JOIN dbo.Contract_location_ms l ON l.Location_id = s.Location_id
            WHERE s.SubArea_id = ?
            """,
            subarea_id,
        )
        subarea_row = cursor.fetchone()
        if not subarea_row:
            return None
        columns = [c[0] for c in cursor.description]
        result = dict(zip(columns, subarea_row))

        cursor.execute(
            # ต้องมี ORDER BY เสมอ: ข้อมูลจริงมีพื้นที่ที่ลงทะเบียนมิเตอร์ประเภทเดียวกันซ้ำหลายตัว
            # (เช่น SubArea 'A10' มีมิเตอร์น้ำทั้ง 1014 และ 1038) ถ้าไม่สั่งเรียงลำดับ SQL Server
            # ไม่การันตีว่าจะคืนแถวไหนก่อน -> next() ด้านล่างอาจหยิบมิเตอร์คนละตัวในแต่ละครั้งที่
            # โหลดหน้า ทำให้เลขอ่านที่บันทึกไว้ใต้มิเตอร์ตัวหนึ่งดูเหมือนหายไปเอง
            # เรียงตาม Meter_id -> ได้ตัวที่ลงทะเบียนไว้ก่อน (เก่าสุด) อย่างคงที่ทุกครั้ง
            """
            SELECT Meter_id, Meter_type_cd, Meter_no, Meter_no_status, Phase_type,
                   Ct_flag, Ct_primary, Ct_secondary, Ct_multiplier, Unit_price, Owner_unit, Loss_pct
            FROM dbo.Contract_meter_ms
            WHERE SubArea_id = ? AND UseOrNot = 1
            ORDER BY Meter_type_cd, Meter_id
            """,
            subarea_id,
        )
        columns2 = [c[0] for c in cursor.description]
        meters = [dict(zip(columns2, r)) for r in cursor.fetchall()]
        if owner_units is not None and any(owner_unit_of(m.get('Owner_unit')) not in owner_units for m in meters):
            return None
        result['water'] = next((m for m in meters if m['Meter_type_cd'] == 9), None)
        result['electric'] = next((m for m in meters if m['Meter_type_cd'] == 8), None)

        # ยืนยันจาก schema จริงแล้ว: ตาราง Contract_hrd_tr ไม่มีคอลัมน์ "เลขที่สัญญา" แยกต่างหาก
        # (มีแค่ Contract_id ซึ่งเป็น PK, int กับ Contract_code) -- "เลขที่สัญญา" ที่ผู้ใช้กรอกใน
        # Excel ตอน import (ดู parse_excel_staged/CONTRACT_NO) หมายถึง Contract_id ตัวนี้เอง
        cursor.execute(
            """
            SELECT TOP 1 c.Contract_code, c.Contract_id, cu.Customer_id, cu.CompanyName
            FROM dbo.Contract_meter_tr t
            JOIN dbo.Contract_hrd_tr c ON c.Contract_id = t.Contract_id
            -- Contract_customer_tr.Contract_id เป็น nvarchar -- join กับ int ตรงๆ จะ implicit
            -- convert แล้วพังทั้ง query เมื่อเจอแถวที่แปลงไม่ได้ ใช้ TRY_CONVERT แบบเดียวกับ fetch_subareas
            OUTER APPLY (
                SELECT TOP 1 x.Customer_id, x.CompanyName
                FROM dbo.Contract_customer_tr x
                WHERE TRY_CONVERT(int, REPLACE(REPLACE(x.Contract_id, CHAR(13), ''), CHAR(10), ''))
                      = c.Contract_id
            ) cu
            WHERE t.SubArea_id = ? AND t.UseOrNot = 1
            -- พื้นที่ที่ผูกหลายสัญญา: เลือกสัญญาล่าสุดอย่างคงที่ (ตรงกับ fetch_readings_for_meters)
            -- ไม่งั้น SQL Server คืนแถวไหนก่อนก็ได้ และค่านี้ถูกบันทึกลงแถวเลขอ่านด้วย
            ORDER BY c.Contract_id DESC
            """,
            subarea_id,
        )
        contract_row = cursor.fetchone()
        if contract_row:
            result['contract_code'] = contract_row[0]
            result['contract_no'] = contract_row[1]
            result['customer_id'] = contract_row[2]
            result['customer_name'] = contract_row[3]
        else:
            result['contract_code'] = None
            result['contract_no'] = None
            result['customer_id'] = None
            result['customer_name'] = None

        return result
    finally:
        conn.close()


def save_subarea_meters(location_id, area_id, subarea_id, user_id,
                         water_enabled, water_meter_id, water_meter_no,
                         electric_enabled, electric_meter_id, electric_meter_no, electric_phase,
                         owner_unit=None, readings=(), billing_year_be=None, billing_month=None,
                         contract_id=None, contract_code=None):
    """
    owner_unit -- หน่วยงานของมิเตอร์ที่ "สร้างใหม่" (หน่วยงานของผู้บันทึก) พร้อมค่าสูญเสียเริ่มต้น
                  เดิมไม่ตั้ง ระบบนับเป็นกายภาพ ผู้ใช้ยั่งยืนสร้างเสร็จแล้วมองไม่เห็นมิเตอร์ตัวเอง
                  None = ไม่ตั้ง (ผู้ดูแลระบบ) มิเตอร์เดิมไม่ถูกแตะ
    readings   -- [(prefix 'water'|'electric', เลขก่อน, เลขหลัง)] บันทึกพร้อมคิดยอดใน transaction เดียวกับ
                  ทะเบียนมิเตอร์ (เดิม commit มิเตอร์ก่อนแล้วค่อยบันทึกเลขอ่านทีละตัว พังกลางทางได้ข้อมูลครึ่งเดียว)

    บันทึกมิเตอร์น้ำ/ไฟของ SubArea นี้จากหน้าแก้ไขใน dashboard -- update ทันที (ไม่มีหน้ายืนยันเพิ่ม)
    ถ้ามี *_meter_id อยู่แล้ว (เคยมีมิเตอร์ประเภทนี้อยู่ก่อน) จะเป็นการ UPDATE ตัวเดิม
    ถ้ายังไม่มี (*_meter_id เป็น None) จะเป็นการ INSERT มิเตอร์ใหม่ให้พื้นที่นี้

    คืนค่า (logs, result_meter_ids) โดย result_meter_ids = {'water': <meter_id หรือ None>, 'electric': <meter_id หรือ None>}
    -- ต้องคืน meter_id กลับไปด้วย เพราะถ้าเพิ่งมีการ INSERT มิเตอร์ใหม่ (ไม่เคยมี water_meter_id/electric_meter_id
    มาก่อน) ผู้เรียกจะไม่รู้เลขนั้นเลยถ้าไม่ส่งกลับมา แล้วจะเอาไปบันทึกเลขอ่านมิเตอร์ต่อให้ถูกตัวไม่ได้
    """
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        logs = []
        result_meter_ids = {'water': None, 'electric': None}

        if water_enabled:
            meter_no_status = 'รอ Gen เลข' if not water_meter_no else 'ปกติ'
            result_meter_ids['water'] = sp_meter_save(
                cursor, location_id, area_id, subarea_id, 9, water_meter_no or None,
                meter_no_status, user_id, logs, phase_type=None, meter_id=water_meter_id,
            )

        if electric_enabled:
            meter_no_status = 'รอ Gen เลข' if not electric_meter_no else 'ปกติ'
            result_meter_ids['electric'] = sp_meter_save(
                cursor, location_id, area_id, subarea_id, 8, electric_meter_no or None,
                meter_no_status, user_id, logs, phase_type=electric_phase, meter_id=electric_meter_id,
            )

        if owner_unit:
            for prefix, type_cd, existing in (('water', 9, water_meter_id), ('electric', 8, electric_meter_id)):
                new_id = result_meter_ids[prefix]
                if new_id and not existing:
                    owner, loss_pct = parse_loss_settings(type_cd, owner_unit, '', [])
                    cursor.execute("UPDATE dbo.Contract_meter_ms SET Owner_unit = ?, Loss_pct = ? WHERE Meter_id = ?",
                                   owner, loss_pct, int(new_id))

        for prefix, before, after in readings:
            meter_id = result_meter_ids[prefix]
            if not meter_id:
                continue
            reading_id = sp_meter_reading_save(cursor, meter_id, billing_year_be, billing_month, before, after,
                                               user_id, contract_id=contract_id, contract_code=contract_code)
            if not reading_id:
                raise RuntimeError(f'sp_Contract_Meter_Reading_Save ไม่คืน Reading_id (meter {meter_id})')
            apply_reading_billing(cursor, reading_id)
        if readings:
            check_reading_overlap(cursor, billing_year_be, billing_month)

        conn.commit()
        return logs, result_meter_ids
    finally:
        conn.close()


def fetch_reading_periods(meter_ids):
    """รอบบิลที่มีเลขอ่านจริงของมิเตอร์กลุ่มนี้ เรียงเก่าไปใหม่ -- [(ปี พ.ศ., เดือน), ...]"""
    meter_ids = [int(m) for m in meter_ids if m]
    if not meter_ids:
        return []
    placeholders = ','.join('?' for _ in meter_ids)
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            f"""
            SELECT DISTINCT Billing_year_be, Billing_month
            FROM dbo.Contract_meter_reading_tr
            WHERE Meter_id IN ({placeholders})
              AND (Reading_before IS NOT NULL OR Reading_after IS NOT NULL)
            ORDER BY Billing_year_be, Billing_month
            """,
            *meter_ids,
        )
        return [(int(year), int(month)) for year, month in cursor.fetchall()]
    finally:
        conn.close()


def fetch_period_contracts(subarea_id, billing_year_be, billing_month):
    """
    สัญญาที่กรอกเลขอ่านของพื้นที่นี้ในรอบนี้ได้: ที่ผูกมิเตอร์อยู่ + ที่มีเลขของรอบนี้แล้ว (แม้เลิกผูกไปแล้ว)
    สัญญาที่มีเลขรอบนี้อยู่ก่อน แล้วสัญญาล่าสุด -- ตัวแรกคือค่าเริ่มต้นของหน้าแก้ไข
    คืน [{'contract_no', 'contract_code', 'customer_id', 'customer_name', 'has_reading'}]
    """
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT c.Contract_id, c.Contract_code, cu.Customer_id, cu.CompanyName, x.has_reading
            FROM (
                SELECT u.Contract_id, MAX(u.has_reading) AS has_reading
                FROM (
                    SELECT t.Contract_id, 0 AS has_reading
                    FROM dbo.Contract_meter_tr t WHERE t.SubArea_id = ? AND t.UseOrNot = 1
                    UNION ALL
                    SELECT r.Contract_id, 1
                    FROM dbo.Contract_meter_reading_tr r
                    JOIN dbo.Contract_meter_ms m ON m.Meter_id = r.Meter_id
                    WHERE m.SubArea_id = ? AND m.UseOrNot = 1 AND r.Billing_year_be = ? AND r.Billing_month = ?
                ) u
                GROUP BY u.Contract_id
            ) x
            JOIN dbo.Contract_hrd_tr c ON c.Contract_id = x.Contract_id
            OUTER APPLY (
                SELECT TOP 1 k.Customer_id, k.CompanyName
                FROM dbo.Contract_customer_tr k
                WHERE TRY_CONVERT(int, REPLACE(REPLACE(k.Contract_id, CHAR(13), ''), CHAR(10), ''))
                      = c.Contract_id
            ) cu
            ORDER BY x.has_reading DESC, c.Contract_id DESC
            """,
            subarea_id, subarea_id, billing_year_be, billing_month,
        )
        return [{'contract_no': int(r[0]), 'contract_code': r[1], 'customer_id': r[2], 'customer_name': r[3],
                 'has_reading': bool(r[4])} for r in cursor.fetchall()]
    finally:
        conn.close()


def fetch_readings_for_meters(meter_ids, billing_year_be, billing_month, contract_id=None):
    """
    ดึงเลขอ่านก่อน-หลังของมิเตอร์หลายตัว (ระบุเป็น list) ในรอบบิลหนึ่งๆ
    จากตาราง dbo.Contract_meter_reading_tr พร้อม Contract_id/Contract_code ของสัญญาที่ผูกมิเตอร์นั้น

    คืนค่าเป็น dict {meter_id (int): {'Reading_before', 'Reading_after', 'Contract_id', 'Contract_code',
    'Units_used', 'Amount', 'Contract_fi_doc', 'Reading_id'}}

    ทำไมย้ายมาใช้ตารางนี้แทน Contract_Installment_tr_dt (เวอร์ชันเดิม):
      - ตารางนี้ผูกมิเตอร์ด้วย Meter_id (int) ตรงกับ Contract_meter_ms.Meter_id ได้เลย
        ต่างจาก Contract_Installment_tr_dt.Contract_meter_id ที่เป็น nvarchar เก็บข้อความอิสระ
        (เจอค่าจริงอย่าง 'aa2222', 'T061-6012811-YG') ซึ่งแมตช์กับทะเบียนมิเตอร์ไม่ได้เลย
      - เก็บรอบบิลเป็น Billing_year_be (พ.ศ. ตรงๆ) + Billing_month (1-12) ไม่ต้องแปลง ค.ศ.
        และไม่ต้องอ้าง YEAR()/MONTH() ของ Contract_effective_date
      - มี unique constraint (Meter_id, Billing_year_be, Billing_month, Contract_id) -> ระบุ contract_id
        ได้มิเตอร์ละแถวเดียว ไม่ระบุ = ของสัญญาล่าสุดในรอบนั้น (deploy/2026-12-reading-per-contract)

    Contract_id/Contract_code เก็บอยู่ในตารางนี้โดยตรงแล้ว (ดู sql/Contract_meter_reading_tr_AddContract.sql)
    เป็น snapshot ว่าตอนบันทึกเลขอ่านรอบนั้น มิเตอร์ผูกอยู่กับสัญญาไหน แต่ยังมี OUTER APPLY
    เป็น fallback ผ่าน COALESCE เผื่อแถวเก่าที่บันทึกไว้ก่อนเพิ่มคอลัมน์ (ค่าเป็น NULL)
    ยังแสดงสัญญาได้ตามปกติ -- ใช้ TOP 1 กันมิเตอร์ที่ผูกหลายสัญญาทำให้ได้เลขอ่านซ้ำแถว
    """
    meter_ids = [int(m) for m in meter_ids if m]
    if not meter_ids:
        return {}

    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        placeholders = ','.join('?' for _ in meter_ids)
        contract_sql = 'AND (r.Contract_id = ? OR r.Contract_id IS NULL)' if contract_id else ''
        contract_params = [int(contract_id)] if contract_id else []
        cursor.execute(
            f"""
            SELECT r.Reading_id, r.Meter_id, r.Reading_before, r.Reading_after, r.Units_used, r.Amount, r.Contract_fi_doc,
                   COALESCE(r.Contract_id, ct.Contract_id)     AS Contract_id,
                   COALESCE(r.Contract_code, ct.Contract_code) AS Contract_code
            FROM dbo.Contract_meter_reading_tr r
            OUTER APPLY (
                SELECT TOP 1 h.Contract_id, h.Contract_code
                FROM dbo.Contract_meter_tr t
                JOIN dbo.Contract_hrd_tr h ON h.Contract_id = t.Contract_id
                WHERE t.Meter_id = r.Meter_id AND t.UseOrNot = 1
                ORDER BY h.Contract_id DESC
            ) ct
            WHERE r.Billing_year_be = ?
              AND r.Billing_month = ?
              AND r.Meter_id IN ({placeholders})
              {contract_sql}
            ORDER BY r.Contract_id
            """,
            billing_year_be, billing_month, *meter_ids, *contract_params,
        )
        columns = [c[0] for c in cursor.description]
        rows = [dict(zip(columns, r)) for r in cursor.fetchall()]

        result = {}
        for r in rows:
            result[int(r['Meter_id'])] = {
                'Reading_before': r['Reading_before'],
                'Reading_after': r['Reading_after'],
                'Contract_id': r['Contract_id'],
                'Contract_code': r['Contract_code'],
                # ยอดที่ระบบคิดไว้ตอนบันทึก (billing.apply_reading_billing) -- แสดงบนหน้าแก้ไขให้ตรวจก่อนตั้งหนี้
                'Units_used': r['Units_used'],
                'Amount': r['Amount'],
                'Contract_fi_doc': r['Contract_fi_doc'],
                'Reading_id': r['Reading_id'],
            }
        return result
    finally:
        conn.close()


def fetch_meters(type_filter=None, search=None, status_filter='active', owner_units=None):
    """
    owner_units: หน่วยงานของมิเตอร์ที่ผู้ใช้เห็น (permissions.owner_scope) None = ทั้งหมด
    status_filter: 'active' (default, UseOrNot=1), 'inactive' (UseOrNot=0), 'all' (ไม่กรอง)
    """
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        sql = """
            SELECT
                m.Meter_id, m.SubArea_id, m.Meter_type_cd,
                m.Meter_no, m.Meter_no_status, m.Phase_type, m.UseOrNot,
                m.Ct_flag, m.Ct_primary, m.Ct_secondary, m.Ct_multiplier, m.Owner_unit, m.Loss_pct,
                m.Location_id, m.Area_id,
                l.Location_name, a.Area_name, s.SubArea_name,
                bc.bound_contracts
            FROM dbo.Contract_meter_ms m
            LEFT JOIN dbo.Contract_location_ms l
                   ON l.Location_id = m.Location_id
            LEFT JOIN dbo.Contract_location_area_ms a
                   ON a.Location_id = m.Location_id
                  AND a.Area_id = m.Area_id
            LEFT JOIN dbo.Contract_location_subarea_ms s
                   ON s.Location_id = m.Location_id
                  AND s.Area_id = m.Area_id
                  AND s.SubArea_id = m.SubArea_id
            OUTER APPLY (
                SELECT STRING_AGG(c.Contract_code, ', ') AS bound_contracts
                FROM dbo.Contract_meter_tr t
                JOIN dbo.Contract_hrd_tr c ON c.Contract_id = t.Contract_id
                WHERE t.Meter_id = m.Meter_id
            ) bc
            WHERE 1=1
        """
        owner_sql, params = owner_filter_sql('m.Owner_unit', owner_units)
        sql += owner_sql
        if status_filter == 'active':
            sql += " AND m.UseOrNot = 1"
        elif status_filter == 'inactive':
            sql += " AND m.UseOrNot = 0"
        if type_filter in ('8', '9'):
            sql += " AND m.Meter_type_cd = ?"
            params.append(int(type_filter))
        if search:
            # ค้นได้จากชื่อสถานที่/พื้นที่/พื้นที่ย่อยด้วย เพราะหน้าจัดการมิเตอร์แสดงคอลัมน์
            # เหล่านี้แล้ว ถ้าค้นไม่ได้จะงงว่าเห็นอยู่บนจอแต่หาไม่เจอ
            sql += """ AND (
                m.SubArea_id LIKE ? OR
                m.Meter_no LIKE ? OR
                m.Location_id LIKE ? OR
                m.Area_id LIKE ? OR
                l.Location_name LIKE ? OR
                a.Area_name LIKE ? OR
                s.SubArea_name LIKE ? OR
                EXISTS (
                    SELECT 1 FROM dbo.Contract_meter_tr t2
                    JOIN dbo.Contract_hrd_tr c2 ON c2.Contract_id = t2.Contract_id
                    WHERE t2.Meter_id = m.Meter_id AND c2.Contract_code LIKE ?
                )
            )"""
            # ใช้ _to_sql_like_pattern เหมือน fetch_subareas -- escape % _ [ ที่ผู้ใช้พิมพ์มาจริง
            # ไม่งั้นค้นหา '%' จะกลายเป็น wildcard คืนทุกแถว แทนที่จะหาอักขระ % ตามที่พิมพ์
            like = _to_sql_like_pattern(search)
            params += [like] * 8
        # ไม่ใช้ GROUP BY แล้ว -- ย้าย STRING_AGG ไปอยู่ใน OUTER APPLY ข้างบนแทน
        # เหตุผล: SubArea_name เป็น nvarchar(MAX) ซึ่ง SQL Server ไม่ยอมให้ GROUP BY
        # และการใช้ OUTER APPLY ทำให้เพิ่มคอลัมน์ใหม่ได้โดยไม่ต้องไปต่อท้าย GROUP BY ทุกครั้ง
        sql += " ORDER BY m.Meter_id DESC"

        cursor.execute(sql, params)
        columns = [c[0] for c in cursor.description]
        rows = [dict(zip(columns, row)) for row in cursor.fetchall()]
        for r in rows:
            r['bound_contracts'] = (r['bound_contracts'] or '').split(', ') if r['bound_contracts'] else []
            # ข้อมูลจริงมีชื่อที่ลงท้ายด้วยช่องว่าง/ขึ้นบรรทัดใหม่ติดมา (เช่น SubArea_name
            # ของ A11 ลงท้ายด้วย '\n\n') ทำให้แสดงบนตารางเพี้ยน -- ตัดให้เรียบก่อนส่งออก
            for key in ('Location_name', 'Area_name', 'SubArea_name'):
                if r.get(key):
                    r[key] = ' '.join(str(r[key]).split())
        return rows
    finally:
        conn.close()


def fetch_dashboard_stats(owner_units=None):
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        # ต้องกรอง UseOrNot = 1 ให้ตรงกับตารางมิเตอร์ที่แสดงบนหน้า dashboard
        # (fetch_meters ใช้ status_filter='active' เป็นค่าเริ่มต้น) ไม่งั้นตัวเลขบนการ์ด
        # จะนับมิเตอร์ที่ปิดใช้งานรวมไปด้วย แล้วไม่ตรงกับจำนวนแถวที่ผู้ใช้เห็นในตาราง
        # เลิกนับ subarea_count (COUNT(*) ทั้งตาราง Contract_location_subarea_ms = 469 แถว)
        # ออกไปแล้ว -- ไม่มีที่ไหนบนหน้าจอใช้ค่านั้น และมันสื่อผิดด้วย เพราะพื้นที่ย่อยที่มี
        # มิเตอร์จริงมีแค่ 13 แห่ง ตัวเลข 469 คือพื้นที่ทั้งหมดใน master ซึ่งไม่เกี่ยวกับหน้านี้
        # นับเฉพาะมิเตอร์ของหน่วยงานที่ผู้ใช้เห็น (owner_units) -- สัญญานับจากมิเตอร์ที่ผูกอยู่
        owner_sql, owner_params = owner_filter_sql('m.Owner_unit', owner_units)
        cursor.execute(f"""
            SELECT
                (SELECT COUNT(DISTINCT t.Contract_id) FROM Contract_meter_tr t
                  JOIN Contract_meter_ms m ON m.Meter_id = t.Meter_id
                  WHERE t.UseOrNot = 1{owner_sql}) AS contract_count,
                (SELECT COUNT(*) FROM Contract_meter_ms m WHERE m.Meter_type_cd = 9 AND m.UseOrNot = 1{owner_sql}) AS water_count,
                (SELECT COUNT(*) FROM Contract_meter_ms m WHERE m.Meter_type_cd = 8 AND m.UseOrNot = 1{owner_sql}) AS electric_count,
                (SELECT COUNT(*) FROM Contract_meter_ms m
                  WHERE m.Meter_no_status = N'รอ Gen เลข' AND m.UseOrNot = 1{owner_sql}) AS pending_gen
        """, owner_params * 4)
        columns = [c[0] for c in cursor.description]
        row = cursor.fetchone()
        return dict(zip(columns, row)) if row else {}
    finally:
        conn.close()


def save_meter_reading(meter_id, billing_year_be, billing_month, reading_before, reading_after, user_id,
                       contract_id=None, contract_code=None):
    """
    ฟังก์ชันนี้เปิด connection ของตัวเองและ commit ทันที (ใช้จากหน้าแก้ไขมิเตอร์) -- ส่วนที่ต้อง
    อยู่ใน transaction เดียวกับงานอื่น (เช่น commit_staged_rows) ให้เรียก sp_meter_reading_save()
    ด้วย cursor ของ transaction นั้นแทน

    ประวัติของฟังก์ชันนี้ (กันเข้าใจผิดซ้ำ):
      - เดิมเรียก SP ตัวนี้อยู่แล้ว แต่การเรียกหลุดหายไปตอน commit ที่แยก meters/services.py
        ออกเป็นแพ็กเกจ services/ แล้วถูกเขียนใหม่เป็น raw SQL ที่ยิงใส่ตารางผิดตัว
        (Contract_Installment_tr_dt ซึ่งจับคู่ Contract_meter_id ไม่ได้) ทำให้บันทึกไม่สำเร็จเลย
      - คอลัมน์ Contract_id/Contract_code เพิ่มเข้าตารางทีหลัง SP จึงต้องถูกแก้ให้รองรับด้วย
        (ดู sql/sp_Contract_Meter_Reading_Save_AddContract.sql)
    """
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        reading_id = sp_meter_reading_save(
            cursor, meter_id, billing_year_be, billing_month, reading_before, reading_after,
            user_id, contract_id=contract_id, contract_code=contract_code,
        )
        # คิดหน่วย/ยอดเงินจาก CT และราคาของมิเตอร์ ในทรานแซกชันเดียวกับ SP
        apply_reading_billing(cursor, reading_id)
        check_reading_overlap(cursor, billing_year_be, billing_month)
        conn.commit()
        return reading_id
    finally:
        conn.close()


def fetch_meter_by_id(meter_id):
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT m.Meter_id, m.Location_id, m.Area_id, m.SubArea_id, m.Meter_type_cd,
                   m.Meter_no, m.Meter_no_status, m.Phase_type, m.Meter_remark, m.UseOrNot,
                   m.Ct_flag, m.Ct_primary, m.Ct_secondary, m.Ct_multiplier, m.Unit_price, m.Owner_unit, m.Loss_pct,
                   s.SubArea_name
            FROM dbo.Contract_meter_ms m
            LEFT JOIN dbo.Contract_location_subarea_ms s ON s.SubArea_id = m.SubArea_id
            WHERE m.Meter_id = ?
            """,
            meter_id,
        )
        row = cursor.fetchone()
        if not row:
            return None
        columns = [c[0] for c in cursor.description]
        return dict(zip(columns, row))
    finally:
        conn.close()


# ความยาวสูงสุดของคอลัมน์ใน Contract_meter_ms -- ตรวจฝั่งแอปก่อนส่งเข้า DB
# ถ้าไม่ตรวจ SQL Server จะโยน "String or binary data would be truncated" ซึ่ง view
# แปลงเป็นข้อความ generic ("บันทึกไม่สำเร็จ -- เกิดข้อผิดพลาดจากระบบฐานข้อมูล")
# ผู้ใช้จึงไม่รู้ว่าพิมพ์ยาวเกินช่องไหน (แพตเทิร์นเดียวกับ MAX_PHASE_TYPE_LEN ใน phase.py)
MAX_METER_NO_LEN = 50       # Meter_no     varchar(50)
MAX_METER_REMARK_LEN = 200  # Meter_remark nvarchar(200)
MAX_PHASE_TYPE_LEN_METER = 10   # Phase_type   varchar(10)


def save_standalone_meter(subarea_id, meter_type_cd, meter_no, phase_type, user_id, meter_id=None,meter_remark=None, use_or_not=1,
                          billing=None, loss=None):
    """
    billing = ((ค่า CT, ตัวหาร, ตัวคูณ), unit_price) จาก parse_ct_settings -- None = ไม่แตะค่า CT/ราคาเดิม
    loss = (owner_unit, loss_pct) จาก parse_loss_settings -- None = ไม่แตะหน่วยงาน/ค่าสูญเสียเดิม
    เขียนหลัง sp_Contract_Meter_Save ในทรานแซกชันเดียวกัน (SP ไม่รู้จักคอลัมน์ใหม่)
    """
    for value, limit, label in (
        (meter_no, MAX_METER_NO_LEN, 'เลขประจำเครื่องวัด'),
        (meter_remark, MAX_METER_REMARK_LEN, 'หมายเหตุ'),
        (phase_type, MAX_PHASE_TYPE_LEN_METER, 'ระบบไฟฟ้า'),
    ):
        if value and len(str(value)) > limit:
            raise ValueError(
                f'{label}ยาวเกินกำหนด -- ใส่ได้ไม่เกิน {limit} อักขระ '
                f'(ที่กรอกมา {len(str(value))} อักขระ)'
            )

    conn = get_db_connection()
    try:
        cursor = conn.cursor()

        cursor.execute(
            "SELECT Location_id, Area_id FROM dbo.Contract_location_subarea_ms WHERE SubArea_id = ?",
            subarea_id,
        )
        row = cursor.fetchone()
        if not row:
            raise ValueError(f"ไม่พบ SubArea_id '{subarea_id}' ในระบบ")
        location_id, area_id = row[0], row[1]

        meter_no_status = 'รอ Gen เลข' if not meter_no else 'ปกติ'
        logs = []
        result_meter_id = sp_meter_save(
            cursor, location_id, area_id, subarea_id, meter_type_cd, meter_no or None,
            meter_no_status, user_id, logs, phase_type=phase_type, meter_id=meter_id,
            meter_remark=meter_remark, use_or_not=use_or_not,
        )
        if billing is not None and result_meter_id:
            save_meter_billing_settings(cursor, result_meter_id, *billing, user_id, loss=loss)
        conn.commit()
        return result_meter_id
    finally:
        conn.close()