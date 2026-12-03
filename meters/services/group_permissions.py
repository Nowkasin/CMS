# meters/services/group_permissions.py
"""
สิทธิ์เมนู CMS ตามกลุ่ม K2 -- หน้าผู้ดูแลระบบ "สิทธิ์เมนูตามกลุ่ม" (ผู้ใช้สั่งทำ 2026-12-02)

ข้อยกเว้นของ AGENTS.md: ปกติ Django อ่านสิทธิ์จาก K2 อย่างเดียว หน้านี้เป็นจุดเดียวที่เขียน
dbo.SysMenuGroupAssociate (คู่กลุ่ม-เมนู PK = GroupId + MenuId) โดยจำกัดไว้ดังนี้
  - แก้ได้เฉพาะเมนูในต้นไม้ CMS (ใต้ water_electric_new ลึก 2 ชั้น เงื่อนไขเดียวกับ access.py)
    ห้ามแตะเมนูระบบอื่นของ K2
  - ถอนสิทธิ์ = IsActive 0 ไม่ลบแถว (ย้อนกลับได้) ให้สิทธิ์ = เปิดแถวเดิม หรือเพิ่มแถวใหม่
  - ให้สิทธิ์เมนูใดก็ตาม ระบบเปิดสิทธิ์เมนูหลัก water_electric_new ให้กลุ่มนั้นด้วย (K2 ต้องมีเพื่อแสดงลิงก์)
    ถอนจนไม่เหลือเมนู CMS ปิดเมนูหลักด้วย
  - ไม่แก้ SysGroup / SysUserGroupAssiciate -- การเพิ่มคนเข้ากลุ่มยังทำที่ K2
ทุกครั้งที่บันทึกอยู่ในทรานแซกชันเดียว ล็อกแถวของกลุ่มที่แก้ก่อนอ่านสถานะ (UPDLOCK, HOLDLOCK)
"""
import re

from .access import CMS_PARENT_MENU_KEY
from .db import get_db_connection

GUID_RE = re.compile(r'^[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}$')

# เมนูหลักกับลูก และลูกของลูก (กลุ่มเมนูย่อย เช่น dashboard_group) -- depth 0 คือเมนูหลัก
_TREE_CTE = """
    WITH cms_root AS (
        SELECT menuId FROM dbo.Sysmenu WHERE menu_name_eng = ? AND IsActive = 1
    ), cms_tree AS (
        SELECT menuId, 0 AS depth FROM cms_root
        UNION ALL
        SELECT menu.menuId, tree.depth + 1
        FROM dbo.Sysmenu AS menu
        INNER JOIN cms_tree AS tree ON menu.ParentMenu = tree.menuId
        WHERE menu.IsActive = 1 AND tree.depth < 2
    )
"""


def _norm_guid(value):
    return str(value or '').strip().upper()


def fetch_permission_matrix():
    """
    คืน {'root_id', 'menus': [...], 'groups': [...], 'grants': set((GROUP_ID, menu_id))}
      menus  -- เมนูในต้นไม้ CMS ยกเว้นเมนูหลัก: id, key, name, parent_id, order, depth
      groups -- กลุ่มที่เปิดใช้งานและมีสิทธิ์เมนู CMS ที่เปิดอยู่อย่างน้อย 1 เมนู (ไม่นับเมนูหลัก)
                id (ตัวใหญ่), name, members (สมาชิกที่เปิดใช้งาน)
      grants -- คู่กลุ่ม-เมนูที่ IsActive = 1 ของกลุ่มข้างบน
    """
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            _TREE_CTE + """
            SELECT menu.menuId, menu.menu_name_eng, menu.MenuNameThai, menu.ParentMenu, menu.OrderNo, tree.depth
            FROM cms_tree AS tree
            INNER JOIN dbo.Sysmenu AS menu ON menu.menuId = tree.menuId
            ORDER BY tree.depth, menu.OrderNo, menu.menuId
            """,
            CMS_PARENT_MENU_KEY,
        )
        rows = cursor.fetchall()
        root_id = next((int(r[0]) for r in rows if r[5] == 0), None)
        menus = [
            {'id': int(r[0]), 'key': str(r[1] or '').strip(), 'name': str(r[2] or '').strip(),
             'parent_id': int(r[3]) if r[3] is not None else None, 'order': r[4], 'depth': int(r[5])}
            for r in rows if r[5] != 0
        ]

        cursor.execute(
            _TREE_CTE + """
            SELECT CONVERT(nvarchar(36), g.GroupId), g.GroupName, a.MenuId,
                   (SELECT COUNT(*) FROM dbo.SysUserGroupAssiciate AS ug
                    WHERE ug.GroupId = g.GroupId AND ug.IsActive = 1) AS members
            FROM dbo.SysGroup AS g
            INNER JOIN dbo.SysMenuGroupAssociate AS a ON a.GroupId = g.GroupId AND a.IsActive = 1
            INNER JOIN cms_tree AS tree ON tree.menuId = a.MenuId AND tree.depth > 0
            WHERE g.IsActive = 1
            ORDER BY g.GroupName
            """,
            CMS_PARENT_MENU_KEY,
        )
        groups, grants = {}, set()
        for group_id, name, menu_id, members in cursor.fetchall():
            gid = _norm_guid(group_id)
            groups.setdefault(gid, {'id': gid, 'name': str(name or '').strip(), 'members': int(members or 0)})
            grants.add((gid, int(menu_id)))
        return {'root_id': root_id, 'menus': menus, 'groups': list(groups.values()), 'grants': grants}
    finally:
        conn.close()


def fetch_active_groups():
    """กลุ่ม K2 ที่เปิดใช้งานทั้งหมด [{'id', 'name', 'members'}] -- ใช้เลือก "เพิ่มกลุ่ม" """
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT CONVERT(nvarchar(36), g.GroupId), g.GroupName,
                   (SELECT COUNT(*) FROM dbo.SysUserGroupAssiciate AS ug
                    WHERE ug.GroupId = g.GroupId AND ug.IsActive = 1)
            FROM dbo.SysGroup AS g
            WHERE g.IsActive = 1
            ORDER BY g.GroupName
            """
        )
        return [{'id': _norm_guid(r[0]), 'name': str(r[1] or '').strip(), 'members': int(r[2] or 0)}
                for r in cursor.fetchall()]
    finally:
        conn.close()


def save_permission_changes(changes, user_id):
    """
    changes = [{'group_id', 'menu_id', 'grant': bool}] -- เฉพาะช่องที่ผู้ใช้เปลี่ยน
    ตรวจซ้ำในทรานแซกชัน: เมนูต้องอยู่ในต้นไม้ CMS (ไม่ใช่เมนูหลัก) และกลุ่มต้องเปิดใช้งาน
    คืน [{'group_id', 'menu_id', 'grant'}] ที่เปลี่ยนจริง (ข้ามช่องที่สถานะใน DB ตรงกับที่ขออยู่แล้ว)
    ValueError เมื่อข้อมูลไม่ถูกต้อง -- rollback ทั้งชุด
    """
    clean = []
    for change in changes:
        gid = _norm_guid(change.get('group_id'))
        if not GUID_RE.match(gid):
            raise ValueError('รหัสกลุ่มไม่ถูกต้อง')
        clean.append({'group_id': gid, 'menu_id': int(change['menu_id']), 'grant': bool(change['grant'])})
    if not clean:
        return []

    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(_TREE_CTE + 'SELECT menuId, depth FROM cms_tree', CMS_PARENT_MENU_KEY)
        tree = {int(r[0]): int(r[1]) for r in cursor.fetchall()}
        root_id = next((m for m, d in tree.items() if d == 0), None)
        if root_id is None:
            raise ValueError('ไม่พบเมนูหลักของ CMS ใน K2')
        for c in clean:
            if c['menu_id'] not in tree or c['menu_id'] == root_id:
                raise ValueError('เมนูที่ส่งมาไม่ใช่เมนูของ CMS')

        group_ids = sorted({c['group_id'] for c in clean})
        marks = ','.join('CONVERT(uniqueidentifier, ?)' for _ in group_ids)
        cursor.execute(f'SELECT CONVERT(nvarchar(36), GroupId) FROM dbo.SysGroup WHERE IsActive = 1 AND GroupId IN ({marks})',
                       *group_ids)
        active = {_norm_guid(r[0]) for r in cursor.fetchall()}
        missing = [g for g in group_ids if g not in active]
        if missing:
            raise ValueError('มีกลุ่มที่ไม่มีอยู่หรือปิดใช้งานแล้วใน K2')

        cursor.execute(
            f"""
            SELECT CONVERT(nvarchar(36), GroupId), MenuId, IsActive
            FROM dbo.SysMenuGroupAssociate WITH (UPDLOCK, HOLDLOCK)
            WHERE GroupId IN ({marks})
            """,
            *group_ids,
        )
        existing = {(_norm_guid(r[0]), int(r[1])): bool(r[2]) for r in cursor.fetchall()}

        def set_grant(gid, menu_id, on):
            key = (gid, menu_id)
            if key in existing:
                if existing[key] == on:
                    return False
                cursor.execute(
                    'UPDATE dbo.SysMenuGroupAssociate SET IsActive = ? '
                    'WHERE GroupId = CONVERT(uniqueidentifier, ?) AND MenuId = ?',
                    1 if on else 0, gid, menu_id,
                )
            elif on:
                cursor.execute(
                    'INSERT INTO dbo.SysMenuGroupAssociate (GroupId, MenuId, IsActive, CreateBy, CreateDate) '
                    'VALUES (CONVERT(uniqueidentifier, ?), ?, 1, ?, GETDATE())',
                    gid, menu_id, str(user_id)[:100],
                )
            else:
                return False   # ถอนสิทธิ์ที่ไม่เคยมี -- ไม่ต้องทำอะไร
            existing[key] = on
            return True

        applied = []
        for c in clean:
            if set_grant(c['group_id'], c['menu_id'], c['grant']):
                applied.append(c)
        # กลุ่มที่ได้สิทธิ์เมนูใดก็ตามต้องมีเมนูหลักด้วย (K2 แสดงลิงก์ CMS จากเมนูหลัก)
        for gid in {c['group_id'] for c in applied if c['grant']}:
            set_grant(gid, root_id, True)
        # ถอนจนไม่เหลือเมนู CMS -- ปิดเมนูหลักด้วย ไม่งั้นสมาชิกยังเห็นลิงก์ CMS ใน K2 แล้วเข้ามาเจอหน้าไม่มีสิทธิ์
        for gid in {c['group_id'] for c in applied if not c['grant']}:
            if not any(on for (g, m), on in existing.items() if g == gid and m in tree and m != root_id):
                set_grant(gid, root_id, False)
        conn.commit()
        return applied
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
