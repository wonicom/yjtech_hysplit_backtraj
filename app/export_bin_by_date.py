import psycopg2

try:
    conn = psycopg2.connect(
        host="192.168.10.156",
        port=15432,
        dbname="ai",
        user="postgres",
        password="o31508004!"
    )
    print("✅ 연결 성공")

    cur = conn.cursor()
    cur.execute("SELECT NOW();")
    print("서버 시간:", cur.fetchone())

    cur.close()
    conn.close()
except psycopg2.OperationalError as e:
    print("❌ 연결 실패:", e)
