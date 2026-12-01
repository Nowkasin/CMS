"""อ่านตัวเลือกวัตถุประสงค์ BI โดยไม่เปลี่ยนข้อมูล Master"""
from .db import get_db_connection


def fetch_space_objectives():
    conn = get_db_connection()
    try:
        conn.timeout = 20
        cursor = conn.cursor()
        cursor.execute('''
            SELECT Objective_description_bi
            FROM dbo.Contract_objective_bi_ms
            WHERE UseOrNot = ?
        ''', '1')
        names = {str(row[0]).strip() for row in cursor.fetchall() if row[0] is not None}
        return sorted((name for name in names if name and len(name) <= 255), key=str.casefold)
    finally:
        conn.close()
