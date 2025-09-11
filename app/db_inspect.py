# app/db_inspect.py
from .db import get_connection

def describe_table(table_name="wrf_arldata"):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT column_name, data_type
        FROM information_schema.columns
        WHERE table_name = %s;
    """, (table_name,))
    rows = cur.fetchall()
    cur.close()
    conn.close()

    print(f"Columns in {table_name}:")
    for r in rows:
        print(r)

if __name__ == "__main__":
    describe_table("wrf_arldata")
