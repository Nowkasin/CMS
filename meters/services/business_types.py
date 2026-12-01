"""ตัวเลือกประเภทธุรกิจจาก Master BI เดิม อ่านอย่างเดียว"""
from .db import get_db_connection


def fetch_business_types():
    conn = get_db_connection()
    try:
        conn.timeout = 20
        cursor = conn.cursor()
        cursor.execute('''
            SELECT Type_contract_name_bi
            FROM dbo.Contract_type_contract_bi_ms
            WHERE UseOrNot = ?
        ''', '1')
        names = {str(row[0]).strip() for row in cursor.fetchall() if row[0] is not None}
        return sorted((name for name in names if name and len(name) <= 255), key=str.casefold)
    finally:
        conn.close()
