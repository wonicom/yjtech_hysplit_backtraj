import os
import psycopg2
import pandas as pd
from pathlib import Path

_sources = None

DATA_DIR = Path(os.getenv("DATA_DIR", "/data"))

def load_sources():
    global _sources
    if _sources is None:
        csv_path = DATA_DIR / "sources.csv"   # ✅ 절대경로
        _sources = pd.read_csv(csv_path).to_dict(orient="records")
    return _sources

def get_connection():
    conn = psycopg2.connect(
        host=os.getenv("DB_HOST", "192.168.10.156"),
        port=os.getenv("DB_PORT", "15432"),
        dbname=os.getenv("DB_NAME", "ai"),
        user=os.getenv("DB_USER", "postgres"),
        password=os.getenv("DB_PASS", "o31508004!")
    )
    return conn
